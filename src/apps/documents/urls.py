"""
URL конфигурация для приложения documents.
"""
from django.urls import path, include
from rest_framework.routers import DefaultRouter

from .views import (
    DocumentViewSet, DocumentCategoryViewSet,
    DocumentTagViewSet, DocumentVersionDetailView
)

app_name = 'documents'

# Создаем роутер для ViewSet'ов
router = DefaultRouter()
router.register(r'documents', DocumentViewSet, basename='document')
router.register(r'categories', DocumentCategoryViewSet, basename='category')
router.register(r'tags', DocumentTagViewSet, basename='tag')

# URL паттерны
urlpatterns = [
    # Включаем URL'ы роутера
    path('', include(router.urls)),

    # Дополнительные URL'ы для версий документов
    path(
        'documents/<slug:document_slug>/versions/<int:version_number>/',
        DocumentVersionDetailView.as_view(),
        name='document-version-detail'
    ),
]