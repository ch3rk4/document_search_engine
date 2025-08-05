"""
Главная конфигурация URL для проекта поисковика документов.

Здесь определяются основные маршруты приложения, включая административную панель,
API эндпоинты и документацию.
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView
)
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
    TokenVerifyView
)

# Определяем паттерны URL для API версии 1
api_v1_patterns = [
    # Маршруты для JWT аутентификации
    path('auth/token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('auth/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('auth/token/verify/', TokenVerifyView.as_view(), name='token_verify'),

    # Подключаем URL наших приложений
    path('auth/', include('apps.authentication.urls')),
    path('documents/', include('apps.documents.urls')),
    path('search/', include('apps.search.urls')),
]

# Основные паттерны URL
urlpatterns = [
    # Административная панель Django
    path('admin/', admin.site.urls),

    # API версии 1
    path('api/v1/', include(api_v1_patterns)),

    # OpenAPI документация
    # schema endpoint - возвращает OpenAPI схему в формате JSON/YAML
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    # Swagger UI - интерактивная документация
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
    # ReDoc - альтернативная документация с другим интерфейсом
    path('api/redoc/', SpectacularRedocView.as_view(url_name='schema'), name='redoc'),
]

# В режиме отладки добавляем обслуживание медиа файлов
# В production это должен делать веб-сервер (nginx)
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)

# Настраиваем заголовки для административной панели
admin.site.site_header = "Поисковик документов - Администрирование"
admin.site.site_title = "Поисковик документов"
admin.site.index_title = "Панель управления"