"""
URL конфигурация для приложения search.
"""

from django.urls import include, path

from rest_framework.routers import DefaultRouter

from .views import (
    BulkSearchView,
    SearchAnalyticsView,
    SearchCacheViewSet,
    SearchExportView,
    SearchIndexViewSet,
    SearchQueryViewSet,
    SearchStatisticsView,
    SearchSuggestionViewSet,
)

app_name = "search"

# Создаем роутер для ViewSet'ов
router = DefaultRouter()
router.register(r"queries", SearchQueryViewSet, basename="searchquery")
router.register(r"indexes", SearchIndexViewSet, basename="searchindex")
router.register(r"suggestions", SearchSuggestionViewSet, basename="suggestion")
router.register(r"cache", SearchCacheViewSet, basename="searchcache")

# URL паттерны
urlpatterns = [
    # Включаем URL'ы роутера
    path("", include(router.urls)),
    # Дополнительные эндпоинты
    path("analytics/", SearchAnalyticsView.as_view(), name="analytics"),
    path("export/", SearchExportView.as_view(), name="export"),
    path("bulk/", BulkSearchView.as_view(), name="bulk-search"),
    path("statistics/", SearchStatisticsView.as_view(), name="statistics"),
]
