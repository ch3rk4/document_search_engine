"""
Модели для приложения authentication.

Этот модуль расширяет стандартную систему аутентификации Django,
добавляя профили пользователей, управление токенами и аудит безопасности.
"""
import secrets
import string
import pyotp
from datetime import timedelta
from typing import Optional

from django.contrib.auth.models import User
from django.core.validators import MinLengthValidator
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class UserProfile(models.Model):
    """
    Расширенный профиль пользователя.

    Добавляет дополнительную информацию к стандартной модели User,
    включая настройки безопасности и предпочтения.
    """

    # Связь с основной моделью пользователя
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='profile',
        verbose_name=_('Пользователь')
    )

    # Дополнительная информация
    bio = models.TextField(
        blank=True,
        max_length=500,
        verbose_name=_('О себе'),
        help_text=_('Краткая информация о пользователе')
    )
    avatar = models.ImageField(
        upload_to='avatars/%Y/%m/',
        null=True,
        blank=True,
        verbose_name=_('Аватар')
    )
    phone_number = models.CharField(
        max_length=20,
        blank=True,
        verbose_name=_('Номер телефона'),
        validators=[MinLengthValidator(10)]
    )

    # Настройки безопасности
    two_factor_enabled = models.BooleanField(
        default=False,
        verbose_name=_('Двухфакторная аутентификация'),
        help_text=_('Включить дополнительную защиту аккаунта')
    )
    two_factor_secret = models.CharField(
        max_length=32,
        blank=True,
        verbose_name=_('Секрет 2FA'),
        help_text=_('Секретный ключ для генерации OTP')
    )

    # Настройки уведомлений
    email_notifications = models.BooleanField(
        default=True,
        verbose_name=_('Email уведомления')
    )
    telegram_chat_id = models.CharField(
        max_length=50,
        blank=True,
        verbose_name=_('Telegram Chat ID'),
        help_text=_('ID чата для отправки уведомлений')
    )

    # Настройки приватности
    is_public = models.BooleanField(
        default=True,
        verbose_name=_('Публичный профиль'),
        help_text=_('Могут ли другие пользователи видеть профиль')
    )
    show_email = models.BooleanField(
        default=False,
        verbose_name=_('Показывать email')
    )

    # Статистика активности
    last_activity = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_('Последняя активность')
    )
    search_count = models.PositiveIntegerField(
        default=0,
        verbose_name=_('Количество поисков')
    )
    document_count = models.PositiveIntegerField(
        default=0,
        verbose_name=_('Количество документов')
    )

    # Метаданные
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_('Дата регистрации')
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name=_('Дата обновления')
    )

    class Meta:
        verbose_name = _('Профиль пользователя')
        verbose_name_plural = _('Профили пользователей')
        ordering = ['-created_at']

    def __str__(self) -> str:
        return f"Профиль {self.user.username}"

    def generate_two_factor_secret(self) -> str:
        """Генерирует новый секретный ключ для 2FA."""
        secret = pyotp.random_base32()
        self.two_factor_secret = secret
        self.save(update_fields=['two_factor_secret'])
        return secret

    def verify_two_factor_token(self, token: str) -> bool:
        """Проверяет OTP токен для двухфакторной аутентификации."""
        if not self.two_factor_enabled or not self.two_factor_secret:
            return False

        totp = pyotp.TOTP(self.two_factor_secret)
        return totp.verify(token, valid_window=1)

    def update_last_activity(self) -> None:
        """Обновляет время последней активности."""
        self.last_activity = timezone.now()
        self.save(update_fields=['last_activity'])


class APIToken(models.Model):
    """
    Модель для управления API токенами.

    Позволяет пользователям создавать долгоживущие токены
    для программного доступа к API.
    """

    # Основные поля
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='api_tokens',
        verbose_name=_('Пользователь')
    )
    name = models.CharField(
        max_length=100,
        verbose_name=_('Название'),
        help_text=_('Описательное название токена')
    )
    key = models.CharField(
        max_length=40,
        unique=True,
        verbose_name=_('Ключ токена')
    )

    # Разрешения токена
    # Позволяет ограничить права доступа для конкретного токена
    scopes = models.JSONField(
        default=list,
        verbose_name=_('Области доступа'),
        help_text=_('Список разрешенных действий для токена')
    )

    # Ограничения использования
    is_active = models.BooleanField(
        default=True,
        verbose_name=_('Активен')
    )
    expires_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_('Дата истечения')
    )
    last_used = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_('Последнее использование')
    )

    # IP ограничения для дополнительной безопасности
    allowed_ips = models.JSONField(
        default=list,
        blank=True,
        verbose_name=_('Разрешенные IP'),
        help_text=_('Список IP адресов, с которых можно использовать токен')
    )

    # Метаданные
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_('Дата создания')
    )

    class Meta:
        verbose_name = _('API токен')
        verbose_name_plural = _('API токены')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['key']),
            models.Index(fields=['user', 'is_active']),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.user.username})"

    def save(self, *args, **kwargs) -> None:
        """Генерирует ключ токена при создании."""
        if not self.key:
            self.key = self.generate_key()
        super().save(*args, **kwargs)

    @staticmethod
    def generate_key() -> str:
        """Генерирует безопасный случайный ключ."""
        # Используем secrets для криптографически стойкой генерации
        alphabet = string.ascii_letters + string.digits
        return ''.join(secrets.choice(alphabet) for _ in range(40))

    def is_valid(self, ip_address: Optional[str] = None) -> bool:
        """
        Проверяет валидность токена.

        Учитывает активность, срок действия и IP ограничения.
        """
        if not self.is_active:
            return False

        if self.expires_at and timezone.now() > self.expires_at:
            return False

        if self.allowed_ips and ip_address:
            if ip_address not in self.allowed_ips:
                return False

        return True

    def has_scope(self, scope: str) -> bool:
        """Проверяет, есть ли у токена указанная область доступа."""
        return scope in self.scopes or '*' in self.scopes

    def update_last_used(self) -> None:
        """Обновляет время последнего использования."""
        self.last_used = timezone.now()
        self.save(update_fields=['last_used'])


class LoginAttempt(models.Model):
    """
    Модель для отслеживания попыток входа.

    Используется для обнаружения подозрительной активности
    и защиты от атак перебора паролей.
    """

    class AttemptType(models.TextChoices):
        SUCCESS = 'success', _('Успешно')
        FAILED = 'failed', _('Неудачно')
        BLOCKED = 'blocked', _('Заблокировано')

    # Информация о попытке
    username = models.CharField(
        max_length=150,
        verbose_name=_('Имя пользователя'),
        db_index=True
    )
    ip_address = models.GenericIPAddressField(
        verbose_name=_('IP адрес'),
        db_index=True
    )
    user_agent = models.TextField(
        verbose_name=_('User Agent')
    )

    # Результат попытки
    attempt_type = models.CharField(
        max_length=10,
        choices=AttemptType.choices,
        verbose_name=_('Тип попытки')
    )
    failure_reason = models.CharField(
        max_length=100,
        blank=True,
        verbose_name=_('Причина неудачи'),
        help_text=_('Например: неверный пароль, пользователь не существует')
    )

    # Дополнительная информация
    location = models.CharField(
        max_length=200,
        blank=True,
        verbose_name=_('Местоположение'),
        help_text=_('Приблизительное местоположение по IP')
    )
    is_suspicious = models.BooleanField(
        default=False,
        verbose_name=_('Подозрительная'),
        help_text=_('Отмечается при обнаружении аномалий')
    )

    # Временная метка
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_('Время попытки'),
        db_index=True
    )

    class Meta:
        verbose_name = _('Попытка входа')
        verbose_name_plural = _('Попытки входа')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['username', '-created_at']),
            models.Index(fields=['ip_address', '-created_at']),
            models.Index(fields=['attempt_type', '-created_at']),
        ]

    def __str__(self) -> str:
        return f"{self.username} - {self.get_attempt_type_display()} ({self.created_at})"

    @classmethod
    def check_rate_limit(cls, username: str, ip_address: str,
                         window_minutes: int = 5, max_attempts: int = 5) -> bool:
        """
        Проверяет, не превышен ли лимит попыток входа.

        Возвращает True, если можно продолжить попытку входа,
        False - если лимит превышен.
        """
        since = timezone.now() - timedelta(minutes=window_minutes)

        # Считаем неудачные попытки для username или IP
        failed_attempts = cls.objects.filter(
            models.Q(username=username) | models.Q(ip_address=ip_address),
            attempt_type=cls.AttemptType.FAILED,
            created_at__gte=since
        ).count()

        return failed_attempts < max_attempts

    @classmethod
    def create_attempt(cls, username: str, ip_address: str, user_agent: str,
                       success: bool, failure_reason: str = '') -> 'LoginAttempt':
        """Создает запись о попытке входа."""
        attempt_type = cls.AttemptType.SUCCESS if success else cls.AttemptType.FAILED

        # Проверяем на подозрительную активность
        is_suspicious = cls._check_suspicious_activity(username, ip_address)

        return cls.objects.create(
            username=username,
            ip_address=ip_address,
            user_agent=user_agent,
            attempt_type=attempt_type,
            failure_reason=failure_reason,
            is_suspicious=is_suspicious
        )

    @staticmethod
    def _check_suspicious_activity(username: str, ip_address: str) -> bool:
        """
        Проверяет на признаки подозрительной активности.

        Например: множественные попытки с разных IP,
        необычное время входа, и т.д.
        """
        # Это упрощенная версия. В реальном проекте здесь
        # был бы более сложный анализ паттернов
        return False


class PasswordResetToken(models.Model):
    """
    Токены для сброса пароля.

    Обеспечивает безопасный механизм восстановления доступа
    с ограниченным сроком действия.
    """

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='password_reset_tokens',
        verbose_name=_('Пользователь')
    )
    token = models.CharField(
        max_length=64,
        unique=True,
        verbose_name=_('Токен')
    )

    # Безопасность
    is_used = models.BooleanField(
        default=False,
        verbose_name=_('Использован')
    )
    ip_address = models.GenericIPAddressField(
        verbose_name=_('IP адрес'),
        help_text=_('IP с которого был запрошен сброс')
    )

    # Временные ограничения
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_('Дата создания')
    )
    expires_at = models.DateTimeField(
        verbose_name=_('Дата истечения')
    )
    used_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_('Дата использования')
    )

    class Meta:
        verbose_name = _('Токен сброса пароля')
        verbose_name_plural = _('Токены сброса пароля')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['token']),
            models.Index(fields=['user', 'is_used']),
        ]

    def __str__(self) -> str:
        return f"Reset token for {self.user.username}"

    def save(self, *args, **kwargs) -> None:
        """Генерирует токен и устанавливает срок действия."""
        if not self.token:
            self.token = secrets.token_urlsafe(48)

        if not self.expires_at:
            # Токен действителен 1 час
            self.expires_at = timezone.now() + timedelta(hours=1)

        super().save(*args, **kwargs)

    def is_valid(self) -> bool:
        """Проверяет валидность токена."""
        return not self.is_used and timezone.now() < self.expires_at

    def mark_as_used(self) -> None:
        """Отмечает токен как использованный."""
        self.is_used = True
        self.used_at = timezone.now()
        self.save(update_fields=['is_used', 'used_at'])


# Сигналы для автоматического создания профиля
@receiver(post_save, sender=User)
def create_user_profile(sender, instance: User, created: bool, **kwargs) -> None:
    """Создает профиль пользователя при создании нового пользователя."""
    if created:
        UserProfile.objects.create(user=instance)


@receiver(post_save, sender=User)
def save_user_profile(sender, instance: User, **kwargs) -> None:
    """Сохраняет профиль пользователя при сохранении пользователя."""
    if hasattr(instance, 'profile'):
        instance.profile.save()