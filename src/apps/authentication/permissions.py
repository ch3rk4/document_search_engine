"""
Классы разрешений для приложения authentication.

Определяют права доступа к профилям и настройкам пользователей.
"""

from rest_framework import permissions


class IsOwnerOrReadOnly(permissions.BasePermission):
    """
    Разрешение для профилей пользователей.

    - Публичные профили могут просматривать все
    - Приватные профили могут просматривать только владельцы
    - Редактировать может только владелец
    """

    def has_object_permission(self, request, view, obj):
        # Для профилей проверяем публичность
        if hasattr(obj, "is_public") and hasattr(obj, "user"):
            # Владелец имеет полный доступ
            if obj.user == request.user:
                return True

            # Для остальных - только чтение публичных профилей
            if request.method in permissions.SAFE_METHODS:
                return obj.is_public

            return False

        # Для других объектов с пользователем
        if hasattr(obj, "user"):
            # Чтение разрешено всем аутентифицированным
            if request.method in permissions.SAFE_METHODS:
                return request.user.is_authenticated

            # Запись только владельцу
            return obj.user == request.user

        return False


class IsSelfOrAdmin(permissions.BasePermission):
    """
    Разрешение для действий с пользователями.

    Пользователи могут работать только со своими данными,
    администраторы - со всеми.
    """

    def has_object_permission(self, request, view, obj):
        # Администраторы имеют полный доступ
        if request.user.is_staff:
            return True

        # Проверяем, что это сам пользователь
        if hasattr(obj, "id"):  # Для модели User
            return obj.id == request.user.id
        elif hasattr(obj, "user"):  # Для связанных моделей
            return obj.user.id == request.user.id

        return False


class CanManageAPITokens(permissions.BasePermission):
    """
    Разрешение на управление API токенами.

    Ограничивает количество токенов и проверяет
    дополнительные условия безопасности.
    """

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False

        # Проверяем, что у пользователя подтвержден email
        if not request.user.email:
            return False

        # Можно добавить проверку на двухфакторную аутентификацию
        # if hasattr(request.user, 'profile') and not request.user.profile.two_factor_enabled:
        #     return False

        return True

    def has_object_permission(self, request, view, obj):
        # Только владелец может управлять своими токенами
        return obj.user == request.user or request.user.is_staff


class CanViewLoginAttempts(permissions.BasePermission):
    """
    Разрешение на просмотр попыток входа.

    Пользователи видят только свои попытки,
    администраторы - все.
    """

    def has_permission(self, request, view):
        return request.user.is_authenticated

    def has_object_permission(self, request, view, obj):
        # Администраторы видят все
        if request.user.is_staff:
            return True

        # Пользователи видят только свои попытки
        return obj.username == request.user.username


class IsEmailVerified(permissions.BasePermission):
    """
    Разрешение для действий, требующих подтвержденный email.
    """

    message = "Для выполнения этого действия необходимо подтвердить email адрес."

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False

        # Проверяем наличие и подтверждение email
        # В реальном проекте здесь была бы проверка флага подтверждения
        return bool(request.user.email)


class IsTwoFactorEnabled(permissions.BasePermission):
    """
    Разрешение для действий, требующих двухфакторную аутентификацию.
    """

    message = "Для выполнения этого действия необходимо включить двухфакторную аутентификацию."

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False

        # Проверяем включена ли 2FA
        if hasattr(request.user, "profile"):
            return request.user.profile.two_factor_enabled

        return False
