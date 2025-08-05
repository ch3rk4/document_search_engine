"""
URL конфигурация для приложения authentication.
"""

from django.urls import include, path

from rest_framework.routers import DefaultRouter

from .views import (
    APITokenViewSet,
    CustomTokenObtainPairView,
    LoginAttemptViewSet,
    LogoutView,
    PasswordResetConfirmView,
    PasswordResetRequestView,
    UserProfileViewSet,
    UserRegistrationView,
    UserViewSet,
)

app_name = "authentication"

# Создаем роутер для ViewSet'ов
router = DefaultRouter()
router.register(r"users", UserViewSet, basename="user")
router.register(r"profiles", UserProfileViewSet, basename="profile")
router.register(r"api-tokens", APITokenViewSet, basename="apitoken")
router.register(r"login-attempts", LoginAttemptViewSet, basename="loginattempt")

# URL паттерны
urlpatterns = [
    # Включаем URL'ы роутера
    path("", include(router.urls)),
    # Регистрация и аутентификация
    path("register/", UserRegistrationView.as_view(), name="register"),
    path("login/", CustomTokenObtainPairView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    # Сброс пароля
    path("password-reset/", PasswordResetRequestView.as_view(), name="password-reset"),
    path("password-reset/confirm/", PasswordResetConfirmView.as_view(), name="password-reset-confirm"),
]
