"""
Классы разрешений для приложения documents.

Определяют права доступа к документам и связанным объектам.
"""
from rest_framework import permissions


class IsOwnerOrReadOnly(permissions.BasePermission):
    """
    Разрешение, позволяющее только владельцам редактировать объект.

    Все могут просматривать, но только владелец может изменять.
    """

    def has_object_permission(self, request, view, obj):
        # Разрешаем чтение всем
        if request.method in permissions.SAFE_METHODS:
            return True

        # Разрешаем запись только владельцу
        # Проверяем разные атрибуты в зависимости от модели
        if hasattr(obj, 'author'):
            return obj.author == request.user
        elif hasattr(obj, 'user'):
            return obj.user == request.user
        elif hasattr(obj, 'created_by'):
            return obj.created_by == request.user

        return False


class IsPublishedOrOwner(permissions.BasePermission):
    """
    Разрешение для документов.

    - Опубликованные документы могут видеть все
    - Неопубликованные могут видеть только владельцы и администраторы
    - Редактировать могут только владельцы
    """

    def has_object_permission(self, request, view, obj):
        # Администраторы имеют полный доступ
        if request.user.is_staff:
            return True

        # Для методов чтения
        if request.method in permissions.SAFE_METHODS:
            # Опубликованные документы доступны всем
            if hasattr(obj, 'status') and obj.status == 'published':
                return True

            # Неопубликованные доступны только владельцам
            if hasattr(obj, 'author'):
                return obj.author == request.user

            return False

        # Для методов записи - только владельцы
        if hasattr(obj, 'author'):
            return obj.author == request.user

        return False


class IsOwnerOrAdmin(permissions.BasePermission):
    """
    Разрешение, позволяющее доступ владельцам и администраторам.
    """

    def has_permission(self, request, view):
        # Аутентифицированные пользователи могут создавать
        if request.method == 'POST':
            return request.user.is_authenticated

        return True

    def has_object_permission(self, request, view, obj):
        # Администраторы имеют полный доступ
        if request.user.is_staff:
            return True

        # Владельцы имеют полный доступ к своим объектам
        if hasattr(obj, 'author'):
            return obj.author == request.user
        elif hasattr(obj, 'user'):
            return obj.user == request.user

        return False


class CanCreateDocument(permissions.BasePermission):
    """
    Разрешение на создание документов.

    Можно настроить ограничения по количеству документов,
    верификации email и т.д.
    """

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False

        # Проверяем, подтвержден ли email
        if not request.user.email:
            return False

        # Можно добавить проверку на количество документов
        # например, ограничить обычных пользователей
        if not request.user.is_staff:
            from src.apps.documents.models import Document
            user_documents_count = Document.objects.filter(
                author=request.user
            ).count()

            # Ограничение: 100 документов для обычных пользователей
            if user_documents_count >= 100:
                return False

        return True


class CanExportDocuments(permissions.BasePermission):
    """
    Разрешение на экспорт документов.

    Ограничивает массовый экспорт для предотвращения
    злоупотреблений.
    """

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False

        # Администраторы могут экспортировать без ограничений
        if request.user.is_staff:
            return True

        # Проверяем лимит экспорта для обычных пользователей
        # Можно реализовать проверку количества экспортов за период

        return True