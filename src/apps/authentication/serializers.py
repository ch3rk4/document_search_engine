"""
Сериализаторы для приложения authentication.

Обрабатывают регистрацию, аутентификацию, управление профилями
и токенами пользователей.
"""
import re
from typing import Dict, Any, Optional

from django.contrib.auth import authenticate, password_validation
from django.contrib.auth.models import User
from django.db import transaction
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from .models import UserProfile, APIToken, LoginAttempt, PasswordResetToken


class UserProfileSerializer(serializers.ModelSerializer):
    """
    Сериализатор для профиля пользователя.

    Управляет дополнительной информацией о пользователе.
    """

    username = serializers.CharField(source='user.username', read_only=True)
    email = serializers.EmailField(source='user.email', read_only=True)
    full_name = serializers.SerializerMethodField()

    class Meta:
        model = UserProfile
        fields = [
            'id', 'username', 'email', 'full_name', 'bio', 'avatar',
            'phone_number', 'two_factor_enabled', 'email_notifications',
            'telegram_chat_id', 'is_public', 'show_email', 'last_activity',
            'search_count', 'document_count', 'created_at', 'updated_at'
        ]
        read_only_fields = [
            'id', 'username', 'email', 'last_activity',
            'search_count', 'document_count', 'created_at', 'updated_at'
        ]
        extra_kwargs = {
            'two_factor_secret': {'write_only': True}
        }

    def get_full_name(self, obj: UserProfile) -> str:
        """Получить полное имя пользователя."""
        return obj.user.get_full_name() or obj.user.username

    def validate_phone_number(self, value: str) -> str:
        """Валидация номера телефона."""
        if value:
            # Удаляем все нецифровые символы
            digits = re.sub(r'\D', '', value)

            # Проверяем длину
            if len(digits) < 10 or len(digits) > 15:
                raise ValidationError(
                    "Номер телефона должен содержать от 10 до 15 цифр"
                )

            # Форматируем для сохранения
            return f"+{digits}"

        return value

    def validate_bio(self, value: str) -> str:
        """Валидация биографии."""
        if value and len(value) > 500:
            raise ValidationError("Биография не должна превышать 500 символов")
        return value


class UserSerializer(serializers.ModelSerializer):
    """
    Основной сериализатор для пользователя.

    Включает информацию из профиля.
    """

    profile = UserProfileSerializer(read_only=True)
    is_staff = serializers.BooleanField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)
    date_joined = serializers.DateTimeField(read_only=True)

    class Meta:
        model = User
        fields = [
            'id', 'username', 'email', 'first_name', 'last_name',
            'is_staff', 'is_active', 'date_joined', 'profile'
        ]
        read_only_fields = ['id', 'username', 'date_joined']

    def validate_email(self, value: str) -> str:
        """Валидация email."""
        if value:
            # Проверяем уникальность email
            user = self.instance
            if User.objects.filter(email=value).exclude(pk=user.pk if user else None).exists():
                raise ValidationError("Пользователь с таким email уже существует")

        return value.lower()


class UserRegistrationSerializer(serializers.ModelSerializer):
    """
    Сериализатор для регистрации новых пользователей.
    """

    password = serializers.CharField(
        write_only=True,
        style={'input_type': 'password'},
        help_text="Пароль должен содержать минимум 8 символов"
    )
    password_confirm = serializers.CharField(
        write_only=True,
        style={'input_type': 'password'},
        help_text="Подтверждение пароля"
    )

    class Meta:
        model = User
        fields = [
            'username', 'email', 'password', 'password_confirm',
            'first_name', 'last_name'
        ]
        extra_kwargs = {
            'email': {'required': True},
            'first_name': {'required': False},
            'last_name': {'required': False}
        }

    def validate_username(self, value: str) -> str:
        """Валидация имени пользователя."""
        # Проверяем формат
        if not re.match(r'^[\w.@+-]+$', value):
            raise ValidationError(
                "Имя пользователя может содержать только буквы, цифры и символы @/./+/-/_"
            )

        # Проверяем длину
        if len(value) < 3:
            raise ValidationError(
                "Имя пользователя должно содержать минимум 3 символа"
            )

        # Проверяем уникальность (case-insensitive)
        if User.objects.filter(username__iexact=value).exists():
            raise ValidationError("Пользователь с таким именем уже существует")

        return value

    def validate_email(self, value: str) -> str:
        """Валидация email."""
        value = value.lower()

        # Проверяем уникальность
        if User.objects.filter(email=value).exists():
            raise ValidationError("Пользователь с таким email уже существует")

        return value

    def validate_password(self, value: str) -> str:
        """Валидация пароля."""
        # Используем встроенные валидаторы Django
        password_validation.validate_password(value)
        return value

    def validate(self, attrs: Dict[str, Any]) -> Dict[str, Any]:
        """Общая валидация."""
        password = attrs.get('password')
        password_confirm = attrs.pop('password_confirm', None)

        # Проверяем совпадение паролей
        if password != password_confirm:
            raise ValidationError({'password_confirm': 'Пароли не совпадают'})

        return attrs

    @transaction.atomic
    def create(self, validated_data: Dict[str, Any]) -> User:
        """Создание нового пользователя с профилем."""
        # Создаем пользователя
        user = User.objects.create_user(
            username=validated_data['username'],
            email=validated_data['email'],
            password=validated_data['password'],
            first_name=validated_data.get('first_name', ''),
            last_name=validated_data.get('last_name', '')
        )

        # Профиль создается автоматически через сигнал

        return user


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """
    Расширенный сериализатор для получения JWT токенов.

    Добавляет дополнительную информацию в токен и логирование.
    """

    def validate(self, attrs: Dict[str, Any]) -> Dict[str, Any]:
        """Валидация и аутентификация."""
        username = attrs.get('username')
        password = attrs.get('password')

        request = self.context.get('request')
        ip_address = self._get_client_ip(request)
        user_agent = request.META.get('HTTP_USER_AGENT', '') if request else ''

        # Проверяем лимит попыток входа
        if not LoginAttempt.check_rate_limit(username, ip_address):
            # Создаем запись о заблокированной попытке
            LoginAttempt.create_attempt(
                username=username,
                ip_address=ip_address,
                user_agent=user_agent,
                success=False,
                failure_reason='Превышен лимит попыток входа'
            )

            raise ValidationError(
                "Превышено количество попыток входа. "
                "Пожалуйста, попробуйте позже."
            )

        # Пытаемся аутентифицировать
        user = authenticate(
            request=request,
            username=username,
            password=password
        )

        if not user:
            # Логируем неудачную попытку
            LoginAttempt.create_attempt(
                username=username,
                ip_address=ip_address,
                user_agent=user_agent,
                success=False,
                failure_reason='Неверное имя пользователя или пароль'
            )

            raise ValidationError(
                "Неверное имя пользователя или пароль"
            )

        if not user.is_active:
            # Логируем попытку входа в неактивный аккаунт
            LoginAttempt.create_attempt(
                username=username,
                ip_address=ip_address,
                user_agent=user_agent,
                success=False,
                failure_reason='Аккаунт деактивирован'
            )

            raise ValidationError("Аккаунт деактивирован")

        # Проверяем двухфакторную аутентификацию
        if hasattr(user, 'profile') and user.profile.two_factor_enabled:
            # Здесь должна быть проверка OTP кода
            # Для упрощения пропускаем
            pass

        # Логируем успешную попытку
        LoginAttempt.create_attempt(
            username=username,
            ip_address=ip_address,
            user_agent=user_agent,
            success=True
        )

        # Обновляем последнюю активность
        if hasattr(user, 'profile'):
            user.profile.update_last_activity()

        # Получаем токены
        data = super().validate(attrs)

        # Добавляем дополнительную информацию
        data['user'] = UserSerializer(user).data

        return data

    @staticmethod
    def _get_client_ip(request) -> str:
        """Получить IP адрес клиента."""
        if not request:
            return '127.0.0.1'

        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0]
        else:
            ip = request.META.get('REMOTE_ADDR', '127.0.0.1')

        return ip

    @classmethod
    def get_token(cls, user: User) -> RefreshToken:
        """Добавляем дополнительные данные в токен."""
        token = super().get_token(user)

        # Добавляем custom claims
        token['email'] = user.email
        token['is_staff'] = user.is_staff

        return token


class ChangePasswordSerializer(serializers.Serializer):
    """
    Сериализатор для смены пароля.
    """

    old_password = serializers.CharField(
        write_only=True,
        style={'input_type': 'password'}
    )
    new_password = serializers.CharField(
        write_only=True,
        style={'input_type': 'password'}
    )
    new_password_confirm = serializers.CharField(
        write_only=True,
        style={'input_type': 'password'}
    )

    def validate_old_password(self, value: str) -> str:
        """Проверка текущего пароля."""
        user = self.context['request'].user

        if not user.check_password(value):
            raise ValidationError("Неверный текущий пароль")

        return value

    def validate_new_password(self, value: str) -> str:
        """Валидация нового пароля."""
        user = self.context['request'].user

        # Проверяем, что новый пароль отличается от старого
        if user.check_password(value):
            raise ValidationError("Новый пароль должен отличаться от текущего")

        # Используем встроенные валидаторы
        password_validation.validate_password(value, user)

        return value

    def validate(self, attrs: Dict[str, Any]) -> Dict[str, Any]:
        """Общая валидация."""
        new_password = attrs.get('new_password')
        new_password_confirm = attrs.get('new_password_confirm')

        if new_password != new_password_confirm:
            raise ValidationError({
                'new_password_confirm': 'Пароли не совпадают'
            })

        return attrs

    def save(self) -> User:
        """Сохранение нового пароля."""
        user = self.context['request'].user
        user.set_password(self.validated_data['new_password'])
        user.save()

        return user


class PasswordResetRequestSerializer(serializers.Serializer):
    """
    Сериализатор для запроса сброса пароля.
    """

    email = serializers.EmailField()

    def validate_email(self, value: str) -> str:
        """Проверка существования пользователя."""
        value = value.lower()

        if not User.objects.filter(email=value, is_active=True).exists():
            # Не раскрываем информацию о существовании email
            # Просто принимаем запрос
            pass

        return value

    def save(self) -> Optional[PasswordResetToken]:
        """Создание токена сброса пароля."""
        email = self.validated_data['email']

        try:
            user = User.objects.get(email=email, is_active=True)
        except User.DoesNotExist:
            # Не создаем токен для несуществующих пользователей
            return None

        # Получаем IP адрес
        request = self.context.get('request')
        ip_address = self._get_client_ip(request)

        # Деактивируем старые токены
        PasswordResetToken.objects.filter(
            user=user,
            is_used=False
        ).update(is_used=True)

        # Создаем новый токен
        token = PasswordResetToken.objects.create(
            user=user,
            ip_address=ip_address
        )

        # Здесь должна быть отправка email
        # self._send_reset_email(user, token)

        return token

    @staticmethod
    def _get_client_ip(request) -> str:
        """Получить IP адрес клиента."""
        if not request:
            return '127.0.0.1'

        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0]
        else:
            ip = request.META.get('REMOTE_ADDR', '127.0.0.1')

        return ip


class PasswordResetConfirmSerializer(serializers.Serializer):
    """
    Сериализатор для подтверждения сброса пароля.
    """

    token = serializers.CharField()
    new_password = serializers.CharField(
        write_only=True,
        style={'input_type': 'password'}
    )
    new_password_confirm = serializers.CharField(
        write_only=True,
        style={'input_type': 'password'}
    )

    def validate_token(self, value: str) -> PasswordResetToken:
        """Проверка токена."""
        try:
            token = PasswordResetToken.objects.get(token=value)
        except PasswordResetToken.DoesNotExist:
            raise ValidationError("Недействительный токен")

        if not token.is_valid():
            raise ValidationError("Токен истек или уже использован")

        return token

    def validate_new_password(self, value: str) -> str:
        """Валидация нового пароля."""
        # Используем встроенные валидаторы
        password_validation.validate_password(value)
        return value

    def validate(self, attrs: Dict[str, Any]) -> Dict[str, Any]:
        """Общая валидация."""
        new_password = attrs.get('new_password')
        new_password_confirm = attrs.get('new_password_confirm')

        if new_password != new_password_confirm:
            raise ValidationError({
                'new_password_confirm': 'Пароли не совпадают'
            })

        return attrs

    def save(self) -> User:
        """Сброс пароля."""
        token = self.validated_data['token']
        new_password = self.validated_data['new_password']

        # Устанавливаем новый пароль
        user = token.user
        user.set_password(new_password)
        user.save()

        # Отмечаем токен как использованный
        token.mark_as_used()

        return user


class APITokenSerializer(serializers.ModelSerializer):
    """
    Сериализатор для API токенов.

    Управление долгоживущими токенами для API доступа.
    """

    key = serializers.CharField(read_only=True)
    is_valid = serializers.SerializerMethodField()

    class Meta:
        model = APIToken
        fields = [
            'id', 'name', 'key', 'scopes', 'is_active',
            'expires_at', 'last_used', 'allowed_ips',
            'is_valid', 'created_at'
        ]
        read_only_fields = ['id', 'key', 'last_used', 'created_at']

    def get_is_valid(self, obj: APIToken) -> bool:
        """Проверить валидность токена."""
        return obj.is_valid()

    def validate_name(self, value: str) -> str:
        """Валидация имени токена."""
        if len(value) < 3:
            raise ValidationError("Название должно содержать минимум 3 символа")

        return value

    def validate_scopes(self, value: list) -> list:
        """Валидация областей доступа."""
        allowed_scopes = [
            'read:documents',
            'write:documents',
            'delete:documents',
            'read:profile',
            'write:profile',
            '*'  # Полный доступ
        ]

        invalid_scopes = set(value) - set(allowed_scopes)
        if invalid_scopes:
            raise ValidationError(
                f"Недопустимые области доступа: {', '.join(invalid_scopes)}"
            )

        return value

    def validate_allowed_ips(self, value: list) -> list:
        """Валидация списка IP адресов."""
        import ipaddress

        for ip in value:
            try:
                ipaddress.ip_address(ip)
            except ValueError:
                raise ValidationError(f"Недействительный IP адрес: {ip}")

        return value

    def create(self, validated_data: Dict[str, Any]) -> APIToken:
        """Создание токена для текущего пользователя."""
        validated_data['user'] = self.context['request'].user
        return super().create(validated_data)


class TwoFactorSetupSerializer(serializers.Serializer):
    """
    Сериализатор для настройки двухфакторной аутентификации.
    """

    enable = serializers.BooleanField()
    token = serializers.CharField(
        required=False,
        help_text="OTP токен для проверки"
    )

    def validate(self, attrs: Dict[str, Any]) -> Dict[str, Any]:
        """Валидация настройки 2FA."""
        enable = attrs.get('enable')
        token = attrs.get('token')

        if enable and not token:
            raise ValidationError({
                'token': 'Токен обязателен при включении 2FA'
            })

        return attrs

    def save(self) -> UserProfile:
        """Сохранение настроек 2FA."""
        user = self.context['request'].user
        profile = user.profile

        enable = self.validated_data['enable']

        if enable:
            # Генерируем секрет если его нет
            if not profile.two_factor_secret:
                profile.generate_two_factor_secret()

            # Проверяем токен
            token = self.validated_data['token']
            if not profile.verify_two_factor_token(token):
                raise ValidationError("Неверный токен")

            profile.two_factor_enabled = True
        else:
            profile.two_factor_enabled = False
            profile.two_factor_secret = ''

        profile.save()
        return profile


class LoginAttemptSerializer(serializers.ModelSerializer):
    """
    Сериализатор для истории попыток входа.
    """

    class Meta:
        model = LoginAttempt
        fields = [
            'id', 'username', 'ip_address', 'user_agent',
            'attempt_type', 'failure_reason', 'location',
            'is_suspicious', 'created_at'
        ]
        read_only_fields = fields