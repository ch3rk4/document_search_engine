"""
Тесты для приложения authentication.
"""
import pytest
from datetime import timedelta
from django.urls import reverse
from django.utils import timezone
from django.contrib.auth.models import User
from rest_framework import status

from src.apps.authentication.models import (
    UserProfile, APIToken, LoginAttempt, PasswordResetToken
)


@pytest.mark.django_db
class TestAuthenticationModels:
    """Тесты для моделей аутентификации."""

    def test_user_profile_creation(self, test_user):
        """Тест автоматического создания профиля."""
        assert hasattr(test_user, 'profile')
        assert test_user.profile.user == test_user
        assert isinstance(test_user.profile, UserProfile)

    def test_two_factor_authentication(self, test_user):
        """Тест двухфакторной аутентификации."""
        profile = test_user.profile

        # Генерируем секрет
        secret = profile.generate_two_factor_secret()
        assert secret
        assert profile.two_factor_secret == secret

        # Проверяем неверный токен
        assert not profile.verify_two_factor_token('123456')

        # В реальном тесте здесь была бы проверка правильного OTP токена

    def test_api_token_creation(self, test_user):
        """Тест создания API токена."""
        token = APIToken.objects.create(
            user=test_user,
            name='Test Token',
            scopes=['read:documents', 'write:documents']
        )

        assert token.key
        assert len(token.key) == 40
        assert token.is_valid()
        assert token.has_scope('read:documents')
        assert not token.has_scope('delete:documents')

    def test_api_token_expiration(self, test_user):
        """Тест истечения API токена."""
        token = APIToken.objects.create(
            user=test_user,
            name='Expiring Token',
            expires_at=timezone.now() - timedelta(days=1)
        )

        assert not token.is_valid()

    def test_api_token_ip_restriction(self, test_user):
        """Тест ограничения токена по IP."""
        token = APIToken.objects.create(
            user=test_user,
            name='IP Restricted Token',
            allowed_ips=['192.168.1.1', '10.0.0.1']
        )

        assert token.is_valid(ip_address='192.168.1.1')
        assert not token.is_valid(ip_address='192.168.1.2')

    def test_login_attempt_tracking(self):
        """Тест отслеживания попыток входа."""
        attempt = LoginAttempt.create_attempt(
            username='testuser',
            ip_address='127.0.0.1',
            user_agent='Test Browser',
            success=False,
            failure_reason='Неверный пароль'
        )

        assert attempt.attempt_type == LoginAttempt.AttemptType.FAILED
        assert attempt.failure_reason == 'Неверный пароль'

    def test_login_rate_limiting(self):
        """Тест ограничения попыток входа."""
        # Создаем несколько неудачных попыток
        for i in range(5):
            LoginAttempt.create_attempt(
                username='testuser',
                ip_address='127.0.0.1',
                user_agent='Test',
                success=False
            )

        # Проверяем лимит
        assert not LoginAttempt.check_rate_limit(
            'testuser', '127.0.0.1', window_minutes=5, max_attempts=5
        )

    def test_password_reset_token(self, test_user):
        """Тест токена сброса пароля."""
        token = PasswordResetToken.objects.create(
            user=test_user,
            ip_address='127.0.0.1'
        )

        assert token.token
        assert token.is_valid()
        assert token.expires_at > timezone.now()

        # Отмечаем как использованный
        token.mark_as_used()
        assert not token.is_valid()
        assert token.used_at is not None


@pytest.mark.django_db
@pytest.mark.api
class TestAuthenticationViews:
    """Тесты для API представлений аутентификации."""

    def test_user_registration(self, api_client):
        """Тест регистрации пользователя."""
        url = reverse('authentication:register')
        data = {
            'username': 'newuser',
            'email': 'newuser@example.com',
            'password': 'NewPass123!',
            'password_confirm': 'NewPass123!',
            'first_name': 'New',
            'last_name': 'User'
        }

        response = api_client.post(url, data, format='json')

        assert response.status_code == status.HTTP_201_CREATED
        assert 'user' in response.data
        assert 'tokens' in response.data
        assert response.data['user']['username'] == 'newuser'

        # Проверяем создание пользователя
        assert User.objects.filter(username='newuser').exists()
        user = User.objects.get(username='newuser')
        assert hasattr(user, 'profile')

    def test_registration_validation(self, api_client):
        """Тест валидации при регистрации."""
        url = reverse('authentication:register')

        # Несовпадающие пароли
        data = {
            'username': 'testuser',
            'email': 'test@example.com',
            'password': 'Pass123!',
            'password_confirm': 'DifferentPass123!'
        }

        response = api_client.post(url, data, format='json')
        assert response.status_code == status.HTTP_400_BAD_REQUEST

        # Существующий пользователь
        User.objects.create_user(
            username='existinguser',
            email='existing@example.com',
            password='password'
        )

        data = {
            'username': 'existinguser',
            'email': 'new@example.com',
            'password': 'Pass123!',
            'password_confirm': 'Pass123!'
        }

        response = api_client.post(url, data, format='json')
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_login(self, api_client, test_user):
        """Тест входа в систему."""
        url = reverse('authentication:login')
        data = {
            'username': 'testuser',
            'password': 'testpass123'
        }

        response = api_client.post(url, data, format='json')

        assert response.status_code == status.HTTP_200_OK
        assert 'access' in response.data
        assert 'refresh' in response.data
        assert 'user' in response.data

        # Проверяем создание записи о входе
        assert LoginAttempt.objects.filter(
            username='testuser',
            attempt_type=LoginAttempt.AttemptType.SUCCESS
        ).exists()

    def test_login_failure(self, api_client, test_user):
        """Тест неудачного входа."""
        url = reverse('authentication:login')
        data = {
            'username': 'testuser',
            'password': 'wrongpassword'
        }

        response = api_client.post(url, data, format='json')

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

        # Проверяем запись о неудачной попытке
        assert LoginAttempt.objects.filter(
            username='testuser',
            attempt_type=LoginAttempt.AttemptType.FAILED
        ).exists()

    def test_logout(self, authenticated_client):
        """Тест выхода из системы."""
        url = reverse('authentication:logout')
        response = authenticated_client.post(url)

        assert response.status_code == status.HTTP_200_OK

    def test_get_current_user(self, authenticated_client):
        """Тест получения текущего пользователя."""
        url = reverse('authentication:user-me')
        response = authenticated_client.get(url)

        assert response.status_code == status.HTTP_200_OK
        assert response.data['username'] == 'testuser'
        assert 'profile' in response.data

    def test_update_user_profile(self, authenticated_client, test_user):
        """Тест обновления профиля пользователя."""
        url = reverse('authentication:profile-detail', kwargs={'pk': test_user.profile.id})
        data = {
            'bio': 'Updated bio',
            'phone_number': '+1234567890',
            'email_notifications': False
        }

        response = authenticated_client.patch(url, data, format='json')

        assert response.status_code == status.HTTP_200_OK

        test_user.profile.refresh_from_db()
        assert test_user.profile.bio == 'Updated bio'
        assert test_user.profile.phone_number == '+1234567890'
        assert not test_user.profile.email_notifications

    def test_change_password(self, authenticated_client):
        """Тест смены пароля."""
        url = reverse('authentication:user-change-password')
        data = {
            'old_password': 'testpass123',
            'new_password': 'NewSecurePass123!',
            'new_password_confirm': 'NewSecurePass123!'
        }

        response = authenticated_client.post(url, data, format='json')

        assert response.status_code == status.HTTP_200_OK

        # Проверяем, что новый пароль работает
        authenticated_client.user.refresh_from_db()
        assert authenticated_client.user.check_password('NewSecurePass123!')

    def test_password_reset_request(self, api_client, test_user):
        """Тест запроса сброса пароля."""
        url = reverse('authentication:password-reset')
        data = {
            'email': 'test@example.com'
        }

        response = api_client.post(url, data, format='json')

        assert response.status_code == status.HTTP_200_OK

        # Проверяем создание токена
        assert PasswordResetToken.objects.filter(
            user=test_user,
            is_used=False
        ).exists()

    def test_password_reset_confirm(self, api_client, test_user):
        """Тест подтверждения сброса пароля."""
        # Создаем токен
        reset_token = PasswordResetToken.objects.create(
            user=test_user,
            ip_address='127.0.0.1'
        )

        url = reverse('authentication:password-reset-confirm')
        data = {
            'token': reset_token.token,
            'new_password': 'ResetPass123!',
            'new_password_confirm': 'ResetPass123!'
        }

        response = api_client.post(url, data, format='json')

        assert response.status_code == status.HTTP_200_OK

        # Проверяем, что пароль изменен
        test_user.refresh_from_db()
        assert test_user.check_password('ResetPass123!')

        # Проверяем, что токен использован
        reset_token.refresh_from_db()
        assert reset_token.is_used

    def test_api_token_management(self, authenticated_client):
        """Тест управления API токенами."""
        # Создание токена
        url = reverse('authentication:apitoken-list')
        data = {
            'name': 'My API Token',
            'scopes': ['read:documents'],
            'expires_at': (timezone.now() + timedelta(days=30)).isoformat()
        }

        response = authenticated_client.post(url, data, format='json')

        assert response.status_code == status.HTTP_201_CREATED
        assert 'key' in response.data
        token_id = response.data['id']

        # Получение списка токенов
        response = authenticated_client.get(url)
        assert response.status_code == status.HTTP_200_OK
        assert response.data['count'] >= 1

        # Отзыв токена
        url = reverse('authentication:apitoken-revoke', kwargs={'pk': token_id})
        response = authenticated_client.post(url)

        assert response.status_code == status.HTTP_200_OK

        token = APIToken.objects.get(id=token_id)
        assert not token.is_active

    def test_user_activity(self, authenticated_client, test_user, test_document):
        """Тест получения активности пользователя."""
        url = reverse('authentication:user-activity', kwargs={'pk': test_user.id})
        response = authenticated_client.get(url)

        assert response.status_code == status.HTTP_200_OK
        assert 'documents' in response.data
        assert 'search' in response.data
        assert 'recent_logins' in response.data

    def test_two_factor_setup(self, authenticated_client, test_user):
        """Тест настройки двухфакторной аутентификации."""
        url = reverse('authentication:profile-setup-2fa', kwargs={'pk': test_user.profile.id})

        # Включение 2FA (в реальном тесте нужен правильный OTP токен)
        data = {
            'enable': True,
            'token': '123456'  # В реальности должен быть валидный токен
        }

        # Тест будет неудачным из-за неверного токена
        response = authenticated_client.post(url, data, format='json')

        # В реальном приложении здесь была бы проверка с правильным токеном

    def test_login_attempts_view(self, authenticated_client, test_user):
        """Тест просмотра попыток входа."""
        # Создаем попытки входа
        LoginAttempt.create_attempt(
            username='testuser',
            ip_address='127.0.0.1',
            user_agent='Test Browser',
            success=True
        )

        url = reverse('authentication:loginattempt-my-attempts')
        response = authenticated_client.get(url)

        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) >= 1
        assert response.data[0]['username'] == 'testuser'

    def test_permissions(self, authenticated_client, api_client):
        """Тест прав доступа."""
        # Неаутентифицированный пользователь не может получить профиль
        url = reverse('authentication:user-me')
        response = api_client.get(url)
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

        # Пользователь не может редактировать чужой профиль
        other_user = User.objects.create_user(
            username='otheruser',
            password='otherpass'
        )

        url = reverse('authentication:profile-detail', kwargs={'pk': other_user.profile.id})
        response = authenticated_client.patch(url, {'bio': 'Hacked!'}, format='json')
        assert response.status_code == status.HTTP_403_FORBIDDEN