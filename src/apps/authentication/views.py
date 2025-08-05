"""
Представления для приложения authentication.

Реализует регистрацию, аутентификацию, управление профилями
и безопасность.
"""
from datetime import timedelta

from django.contrib.auth.models import User
from django.db.models import Count, Q
from django.utils import timezone
from rest_framework import viewsets, permissions, status, views, generics
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError, PermissionDenied
from rest_framework_simplejwt.views import TokenObtainPairView
from rest_framework_simplejwt.tokens import RefreshToken

from .models import UserProfile, APIToken, LoginAttempt, PasswordResetToken
from .serializers import (
    UserSerializer, UserProfileSerializer, UserRegistrationSerializer,
    CustomTokenObtainPairSerializer, ChangePasswordSerializer,
    PasswordResetRequestSerializer, PasswordResetConfirmSerializer,
    APITokenSerializer, TwoFactorSetupSerializer, LoginAttemptSerializer
)
from .permissions import IsOwnerOrReadOnly


class UserRegistrationView(generics.CreateAPIView):
    """
    Представление для регистрации новых пользователей.
    """

    serializer_class = UserRegistrationSerializer
    permission_classes = [permissions.AllowAny]

    def create(self, request, *args, **kwargs):
        """Создание нового пользователя."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        # Создаем пользователя
        user = serializer.save()

        # Генерируем токены для автоматического входа
        refresh = RefreshToken.for_user(user)

        # Подготавливаем ответ
        response_data = {
            'user': UserSerializer(user).data,
            'tokens': {
                'refresh': str(refresh),
                'access': str(refresh.access_token),
            }
        }

        return Response(response_data, status=status.HTTP_201_CREATED)


class CustomTokenObtainPairView(TokenObtainPairView):
    """
    Расширенное представление для получения JWT токенов.
    """

    serializer_class = CustomTokenObtainPairSerializer


class UserViewSet(viewsets.ModelViewSet):
    """
    ViewSet для управления пользователями.
    """

    queryset = User.objects.all()
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_permissions(self):
        """Настройка прав доступа для разных действий."""
        if self.action in ['list', 'create']:
            # Только администраторы могут просматривать список и создавать
            permission_classes = [permissions.IsAdminUser]
        elif self.action in ['retrieve', 'update', 'partial_update']:
            # Пользователи могут просматривать и редактировать только себя
            permission_classes = [permissions.IsAuthenticated]
        elif self.action == 'destroy':
            # Только администраторы могут удалять
            permission_classes = [permissions.IsAdminUser]
        else:
            permission_classes = [permissions.IsAuthenticated]

        return [permission() for permission in permission_classes]

    def get_queryset(self):
        """Фильтрация пользователей."""
        queryset = super().get_queryset()

        # Обычные пользователи видят только себя
        if not self.request.user.is_staff:
            queryset = queryset.filter(id=self.request.user.id)

        # Оптимизация запросов
        queryset = queryset.select_related('profile')

        # Фильтры для администраторов
        if self.request.user.is_staff:
            # Фильтр по активности
            is_active = self.request.query_params.get('is_active')
            if is_active is not None:
                queryset = queryset.filter(is_active=is_active.lower() == 'true')

            # Фильтр по наличию документов
            has_documents = self.request.query_params.get('has_documents')
            if has_documents is not None:
                if has_documents.lower() == 'true':
                    queryset = queryset.annotate(
                        doc_count=Count('documents')
                    ).filter(doc_count__gt=0)
                else:
                    queryset = queryset.annotate(
                        doc_count=Count('documents')
                    ).filter(doc_count=0)

            # Поиск по имени/email
            search = self.request.query_params.get('search')
            if search:
                queryset = queryset.filter(
                    Q(username__icontains=search) |
                    Q(email__icontains=search) |
                    Q(first_name__icontains=search) |
                    Q(last_name__icontains=search)
                )

        return queryset.order_by('-date_joined')

    def retrieve(self, request, *args, **kwargs):
        """Получение пользователя."""
        instance = self.get_object()

        # Проверяем права доступа
        if not request.user.is_staff and instance.id != request.user.id:
            raise PermissionDenied("У вас нет доступа к этому профилю")

        serializer = self.get_serializer(instance)
        return Response(serializer.data)

    def update(self, request, *args, **kwargs):
        """Обновление пользователя."""
        instance = self.get_object()

        # Проверяем права доступа
        if not request.user.is_staff and instance.id != request.user.id:
            raise PermissionDenied("У вас нет прав для редактирования этого профиля")

        # Запрещаем изменение некоторых полей обычным пользователям
        if not request.user.is_staff:
            restricted_fields = ['is_staff', 'is_superuser', 'is_active', 'groups', 'user_permissions']
            for field in restricted_fields:
                if field in request.data:
                    raise ValidationError(f"У вас нет прав для изменения поля {field}")

        return super().update(request, *args, **kwargs)

    @action(detail=False, methods=['get'])
    def me(self, request):
        """Получить текущего пользователя."""
        serializer = self.get_serializer(request.user)
        return Response(serializer.data)

    @action(detail=False, methods=['post'])
    def change_password(self, request):
        """Изменить пароль текущего пользователя."""
        serializer = ChangePasswordSerializer(
            data=request.data,
            context={'request': request}
        )
        serializer.is_valid(raise_exception=True)

        # Меняем пароль
        user = serializer.save()

        # Инвалидируем все существующие токены
        # В production здесь должна быть более сложная логика

        return Response({'status': 'Пароль успешно изменен'})

    @action(detail=True, methods=['get'])
    def activity(self, request, pk=None):
        """Получить активность пользователя."""
        user = self.get_object()

        # Проверяем права доступа
        if not request.user.is_staff and user.id != request.user.id:
            raise PermissionDenied("У вас нет доступа к активности этого пользователя")

        # Статистика документов
        from src.apps.documents.models import Document
        documents_stats = {
            'total': user.documents.count(),
            'published': user.documents.filter(status=Document.Status.PUBLISHED).count(),
            'drafts': user.documents.filter(status=Document.Status.DRAFT).count(),
            'total_views': user.documents.aggregate(
                total=Count('view_count')
            )['total'] or 0
        }

        # Статистика поисков
        from src.apps.search.models import SearchQuery
        search_stats = {
            'total_searches': user.search_queries.count(),
            'searches_today': user.search_queries.filter(
                created_at__date=timezone.now().date()
            ).count(),
            'searches_this_month': user.search_queries.filter(
                created_at__gte=timezone.now() - timedelta(days=30)
            ).count()
        }

        # Последние входы
        recent_logins = LoginAttempt.objects.filter(
            username=user.username,
            attempt_type=LoginAttempt.AttemptType.SUCCESS
        ).order_by('-created_at')[:5].values(
            'ip_address', 'created_at', 'location'
        )

        return Response({
            'documents': documents_stats,
            'search': search_stats,
            'recent_logins': list(recent_logins),
            'profile': UserProfileSerializer(user.profile).data
        })


class UserProfileViewSet(viewsets.ModelViewSet):
    """
    ViewSet для управления профилями пользователей.
    """

    queryset = UserProfile.objects.all()
    serializer_class = UserProfileSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrReadOnly]

    def get_queryset(self):
        """Фильтрация профилей."""
        queryset = super().get_queryset()

        # Фильтр по публичности
        if not self.request.user.is_staff:
            # Показываем только публичные профили и свой
            queryset = queryset.filter(
                Q(is_public=True) | Q(user=self.request.user)
            )

        # Поиск
        search = self.request.query_params.get('search')
        if search:
            queryset = queryset.filter(
                Q(user__username__icontains=search) |
                Q(user__email__icontains=search) |
                Q(bio__icontains=search)
            )

        return queryset.select_related('user')

    @action(detail=False, methods=['get'])
    def my_profile(self, request):
        """Получить профиль текущего пользователя."""
        profile = request.user.profile
        serializer = self.get_serializer(profile)
        return Response(serializer.data)

    @action(detail=True, methods=['post'])
    def setup_2fa(self, request, pk=None):
        """Настроить двухфакторную аутентификацию."""
        profile = self.get_object()

        # Проверяем, что это профиль текущего пользователя
        if profile.user != request.user:
            raise PermissionDenied("Вы можете настраивать 2FA только для своего профиля")

        serializer = TwoFactorSetupSerializer(
            data=request.data,
            context={'request': request}
        )
        serializer.is_valid(raise_exception=True)

        # Сохраняем настройки
        updated_profile = serializer.save()

        # Возвращаем QR код для настройки если включаем 2FA
        if serializer.validated_data['enable']:
            import pyotp
            import qrcode
            from io import BytesIO
            import base64

            # Генерируем URL для QR кода
            totp_uri = pyotp.totp.TOTP(updated_profile.two_factor_secret).provisioning_uri(
                name=updated_profile.user.email,
                issuer_name='Document Search Engine'
            )

            # Создаем QR код
            qr = qrcode.QRCode(version=1, box_size=10, border=5)
            qr.add_data(totp_uri)
            qr.make(fit=True)

            img = qr.make_image(fill_color="black", back_color="white")
            buffer = BytesIO()
            img.save(buffer, format='PNG')

            # Конвертируем в base64
            qr_code_base64 = base64.b64encode(buffer.getvalue()).decode()

            return Response({
                'status': '2FA включена',
                'qr_code': f'data:image/png;base64,{qr_code_base64}',
                'secret': updated_profile.two_factor_secret
            })
        else:
            return Response({'status': '2FA отключена'})

    @action(detail=True, methods=['post'])
    def upload_avatar(self, request, pk=None):
        """Загрузить аватар."""
        profile = self.get_object()

        # Проверяем права
        if profile.user != request.user:
            raise PermissionDenied("Вы можете загружать аватар только для своего профиля")

        file = request.FILES.get('avatar')
        if not file:
            raise ValidationError("Файл не предоставлен")

        # Проверяем размер (максимум 5MB)
        if file.size > 5 * 1024 * 1024:
            raise ValidationError("Размер файла не должен превышать 5MB")

        # Проверяем тип файла
        allowed_types = ['image/jpeg', 'image/png', 'image/gif']
        if file.content_type not in allowed_types:
            raise ValidationError(f"Неподдерживаемый тип файла. Разрешены: {', '.join(allowed_types)}")

        # Удаляем старый аватар
        if profile.avatar:
            profile.avatar.delete(save=False)

        # Сохраняем новый
        profile.avatar = file
        profile.save()

        serializer = self.get_serializer(profile)
        return Response(serializer.data)


class APITokenViewSet(viewsets.ModelViewSet):
    """
    ViewSet для управления API токенами.
    """

    queryset = APIToken.objects.all()
    serializer_class = APITokenSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        """Фильтрация токенов по пользователю."""
        queryset = super().get_queryset()

        # Пользователи видят только свои токены
        if not self.request.user.is_staff:
            queryset = queryset.filter(user=self.request.user)

        # Фильтр по активности
        is_active = self.request.query_params.get('is_active')
        if is_active is not None:
            queryset = queryset.filter(is_active=is_active.lower() == 'true')

        # Фильтр по истечению
        show_expired = self.request.query_params.get('show_expired', 'false')
        if show_expired.lower() != 'true':
            queryset = queryset.filter(
                Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now())
            )

        return queryset.select_related('user').order_by('-created_at')

    def perform_create(self, serializer):
        """Создание токена для текущего пользователя."""
        # Ограничиваем количество активных токенов
        active_tokens = APIToken.objects.filter(
            user=self.request.user,
            is_active=True
        ).count()

        if active_tokens >= 10:
            raise ValidationError("Максимальное количество активных токенов: 10")

        serializer.save(user=self.request.user)

    @action(detail=True, methods=['post'])
    def revoke(self, request, pk=None):
        """Отозвать токен."""
        token = self.get_object()

        # Проверяем права
        if token.user != request.user and not request.user.is_staff:
            raise PermissionDenied("У вас нет прав для отзыва этого токена")

        token.is_active = False
        token.save()

        return Response({'status': 'Токен отозван'})

    @action(detail=True, methods=['post'])
    def regenerate(self, request, pk=None):
        """Перегенерировать ключ токена."""
        token = self.get_object()

        # Проверяем права
        if token.user != request.user:
            raise PermissionDenied("У вас нет прав для перегенерации этого токена")

        # Генерируем новый ключ
        token.key = APIToken.generate_key()
        token.save()

        serializer = self.get_serializer(token)
        return Response(serializer.data)


class PasswordResetRequestView(generics.GenericAPIView):
    """
    Представление для запроса сброса пароля.
    """

    serializer_class = PasswordResetRequestSerializer
    permission_classes = [permissions.AllowAny]

    def post(self, request, *args, **kwargs):
        """Запросить сброс пароля."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        # Создаем токен (если пользователь существует)
        token = serializer.save()

        # Всегда возвращаем успешный ответ для безопасности
        return Response({
            'status': 'Если указанный email существует в системе, '
                      'на него отправлена инструкция по сбросу пароля.'
        })


class PasswordResetConfirmView(generics.GenericAPIView):
    """
    Представление для подтверждения сброса пароля.
    """

    serializer_class = PasswordResetConfirmSerializer
    permission_classes = [permissions.AllowAny]

    def post(self, request, *args, **kwargs):
        """Подтвердить сброс пароля."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        # Сбрасываем пароль
        user = serializer.save()

        return Response({'status': 'Пароль успешно изменен'})


class LoginAttemptViewSet(viewsets.ReadOnlyModelViewSet):
    """
    ViewSet для просмотра истории попыток входа.
    """

    queryset = LoginAttempt.objects.all()
    serializer_class = LoginAttemptSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        """Фильтрация попыток входа."""
        queryset = super().get_queryset()

        # Обычные пользователи видят только свои попытки
        if not self.request.user.is_staff:
            queryset = queryset.filter(username=self.request.user.username)

        # Фильтры
        attempt_type = self.request.query_params.get('type')
        if attempt_type:
            queryset = queryset.filter(attempt_type=attempt_type)

        # Фильтр по дате
        date_from = self.request.query_params.get('date_from')
        if date_from:
            queryset = queryset.filter(created_at__gte=date_from)

        date_to = self.request.query_params.get('date_to')
        if date_to:
            queryset = queryset.filter(created_at__lte=date_to)

        # Только подозрительные
        suspicious_only = self.request.query_params.get('suspicious_only', 'false')
        if suspicious_only.lower() == 'true':
            queryset = queryset.filter(is_suspicious=True)

        return queryset.order_by('-created_at')

    @action(detail=False, methods=['get'])
    def my_attempts(self, request):
        """Получить попытки входа текущего пользователя."""
        attempts = self.get_queryset().filter(
            username=request.user.username
        )[:20]

        serializer = self.get_serializer(attempts, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=['get'])
    def suspicious(self, request):
        """Получить подозрительные попытки входа."""
        if not request.user.is_staff:
            raise PermissionDenied("Только администраторы могут просматривать подозрительные попытки")

        # Группируем подозрительную активность
        suspicious_ips = LoginAttempt.objects.filter(
            attempt_type=LoginAttempt.AttemptType.FAILED,
            created_at__gte=timezone.now() - timedelta(hours=24)
        ).values('ip_address').annotate(
            failed_count=Count('id')
        ).filter(failed_count__gte=10).order_by('-failed_count')

        suspicious_users = LoginAttempt.objects.filter(
            attempt_type=LoginAttempt.AttemptType.FAILED,
            created_at__gte=timezone.now() - timedelta(hours=24)
        ).values('username').annotate(
            failed_count=Count('id')
        ).filter(failed_count__gte=5).order_by('-failed_count')

        return Response({
            'suspicious_ips': list(suspicious_ips),
            'suspicious_users': list(suspicious_users)
        })


class LogoutView(views.APIView):
    """
    Представление для выхода из системы.
    """

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        """Выход из системы."""
        # В случае с JWT токенами, выход обычно происходит на клиенте
        # Здесь мы можем добавить токен в черный список

        # Логируем выход
        LoginAttempt.create_attempt(
            username=request.user.username,
            ip_address=self._get_client_ip(request),
            user_agent=request.META.get('HTTP_USER_AGENT', ''),
            success=True,
            failure_reason='Logout'
        )

        return Response({'status': 'Вы успешно вышли из системы'})

    def _get_client_ip(self, request):
        """Получить IP адрес клиента."""
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0]
        else:
            ip = request.META.get('REMOTE_ADDR', '127.0.0.1')
        return ip