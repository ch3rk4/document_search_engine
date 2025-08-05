"""
Настройки Django для проекта поисковика документов.

Этот файл содержит все основные настройки проекта, включая конфигурацию
базы данных, настройки безопасности, интернационализации и статических файлов.
"""

import os
from datetime import timedelta
from pathlib import Path

from decouple import config

# Определяем базовую директорию проекта
# Path(__file__) указывает на текущий файл settings.py
# .resolve() превращает относительный путь в абсолютный
# .parent.parent.parent поднимается на три уровня вверх к корню проекта
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# Директория с исходным кодом
SRC_DIR = BASE_DIR / "src"

# Настройки безопасности
# SECRET_KEY используется для криптографических подписей
SECRET_KEY = config("SECRET_KEY")

# DEBUG определяет режим отладки - должен быть False в production
DEBUG = config("DEBUG", default=False, cast=bool)

# ALLOWED_HOSTS определяет, какие хосты могут обращаться к приложению
ALLOWED_HOSTS = config("ALLOWED_HOSTS", default="").split(",")

# Определение установленных приложений
# Django приложения загружаются в порядке, указанном в этом списке
INSTALLED_APPS = [
    # Встроенные Django приложения
    "django.contrib.admin",  # Административная панель
    "django.contrib.auth",  # Система аутентификации
    "django.contrib.contenttypes",  # Фреймворк типов контента
    "django.contrib.sessions",  # Фреймворк сессий
    "django.contrib.messages",  # Фреймворк сообщений
    "django.contrib.staticfiles",  # Управление статическими файлами
    # Сторонние приложения
    "rest_framework",  # Django REST Framework для создания API
    "corsheaders",  # Поддержка CORS для кросс-доменных запросов
    "django_filters",  # Расширенная фильтрация для DRF
    "rest_framework_simplejwt",  # JWT аутентификация
    "drf_spectacular",  # Автоматическая генерация OpenAPI документации
    "channels",  # Поддержка WebSocket и асинхронности
    # Наши приложения
    "apps.documents",  # Управление документами
    "apps.search",  # Поисковый функционал
    "apps.authentication",  # Пользовательская аутентификация
]

# Middleware - это компоненты, которые обрабатывают запросы и ответы
# Порядок middleware важен - они выполняются сверху вниз при запросе
# и снизу вверх при ответе
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",  # Добавляет заголовки безопасности
    "corsheaders.middleware.CorsMiddleware",  # Обработка CORS должна быть до CommonMiddleware
    "django.middleware.common.CommonMiddleware",  # Общие задачи (нормализация URL и т.д.)
    "django.middleware.csrf.CsrfViewMiddleware",  # Защита от CSRF атак
    "django.contrib.auth.middleware.AuthenticationMiddleware",  # Связывает пользователей с запросами
    "django.contrib.messages.middleware.MessageMiddleware",  # Поддержка сообщений
    "django.middleware.clickjacking.XFrameOptionsMiddleware",  # Защита от clickjacking
]

# Корневая конфигурация URL
ROOT_URLCONF = "config.urls"

# Настройки шаблонов Django
# Мы не используем шаблоны для API, но настройка необходима для admin панели
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [SRC_DIR / "templates"],  # Директория для пользовательских шаблонов
        "APP_DIRS": True,  # Искать шаблоны в директориях приложений
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# Настройка WSGI приложения для синхронных запросов
WSGI_APPLICATION = "config.wsgi.application"

# Настройка ASGI приложения для асинхронных запросов и WebSocket
ASGI_APPLICATION = "config.asgi.application"

# Конфигурация базы данных PostgreSQL
# Мы используем PostgreSQL для его мощных возможностей полнотекстового поиска
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": config("DB_NAME"),
        "USER": config("DB_USER"),
        "PASSWORD": config("DB_PASSWORD"),
        "HOST": config("DB_HOST"),
        "PORT": config("DB_PORT"),
        # Дополнительные опции для оптимизации
        "OPTIONS": {
            "connect_timeout": 10,
        },
        # Настройки для полнотекстового поиска
        "TEST": {
            "NAME": "test_document_search_db",
        },
    }
}

# Валидаторы паролей помогают обеспечить безопасность паролей пользователей
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {
            "min_length": 8,  # Минимальная длина пароля
        },
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

# Настройки интернационализации
# Мы используем русский язык по умолчанию для комментариев и сообщений
LANGUAGE_CODE = "ru-ru"

TIME_ZONE = "Europe/Moscow"

USE_I18N = True  # Включить систему интернационализации

USE_TZ = True  # Использовать временные зоны

# Настройки статических файлов (CSS, JavaScript, Images)
STATIC_URL = "/static/"
STATIC_ROOT = config("STATIC_ROOT", default=BASE_DIR / "staticfiles")

# Настройки медиа файлов (загруженные пользователями файлы)
MEDIA_URL = "/media/"
MEDIA_ROOT = config("MEDIA_ROOT", default=BASE_DIR / "media")

# Тип поля первичного ключа по умолчанию
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Настройки Django REST Framework
REST_FRAMEWORK = {
    # Классы аутентификации по умолчанию
    "DEFAULT_AUTHENTICATION_CLASSES": ("rest_framework_simplejwt.authentication.JWTAuthentication",),
    # Классы разрешений по умолчанию
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    # Классы фильтрации
    "DEFAULT_FILTER_BACKENDS": (
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ),
    # Пагинация по умолчанию
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
    # Схема API для документации
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    # Форматы даты и времени
    "DATETIME_FORMAT": "%Y-%m-%d %H:%M:%S",
    "DATE_FORMAT": "%Y-%m-%d",
    # Обработка исключений
    "EXCEPTION_HANDLER": "utils.exceptions.custom_exception_handler",
}

# Настройки JWT токенов
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=config("JWT_ACCESS_TOKEN_LIFETIME", default=60, cast=int)),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=config("JWT_REFRESH_TOKEN_LIFETIME", default=7, cast=int)),
    "ROTATE_REFRESH_TOKENS": True,  # Создавать новый refresh токен при обновлении
    "BLACKLIST_AFTER_ROTATION": True,  # Добавлять старые токены в черный список
    "UPDATE_LAST_LOGIN": True,  # Обновлять последний вход пользователя
    "ALGORITHM": config("JWT_ALGORITHM", default="HS256"),
    "SIGNING_KEY": config("JWT_SECRET_KEY", default=SECRET_KEY),
    "AUTH_HEADER_TYPES": ("Bearer",),
    "AUTH_HEADER_NAME": "HTTP_AUTHORIZATION",
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
}

# Настройки CORS - разрешаем запросы с определенных доменов
CORS_ALLOWED_ORIGINS = config("CORS_ALLOWED_ORIGINS", default="").split(",")
CORS_ALLOW_CREDENTIALS = True  # Разрешить отправку cookies

# Настройки для drf-spectacular (OpenAPI документация)
SPECTACULAR_SETTINGS = {
    "TITLE": "Document Search API",
    "DESCRIPTION": "API для полнотекстового поиска по документам",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "SCHEMA_PATH_PREFIX": "/api/v1",
}

# Настройки логирования
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "{levelname} {asctime} {module} {process:d} {thread:d} {message}",
            "style": "{",
        },
        "simple": {
            "format": "{levelname} {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        },
        "file": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": BASE_DIR / "logs" / "django.log",
            "maxBytes": 1024 * 1024 * 15,  # 15MB
            "backupCount": 10,
            "formatter": "verbose",
        },
    },
    "root": {
        "handlers": ["console", "file"],
        "level": "INFO",
    },
    "loggers": {
        "django": {
            "handlers": ["console", "file"],
            "level": os.getenv("DJANGO_LOG_LEVEL", "INFO"),
            "propagate": False,
        },
        "apps": {  # Логирование для наших приложений
            "handlers": ["console", "file"],
            "level": "DEBUG" if DEBUG else "INFO",
            "propagate": False,
        },
    },
}

# Создаем директорию для логов если её нет
LOGS_DIR = BASE_DIR / "logs"
LOGS_DIR.mkdir(exist_ok=True)

# Настройки Channels для WebSocket
CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels.layers.InMemoryChannelLayer" if DEBUG else "channels_redis.core.RedisChannelLayer",
        "CONFIG": (
            {
                "hosts": [("127.0.0.1", 6379)],
            }
            if not DEBUG
            else {}
        ),
    },
}

# Настройки кеширования
CACHES = {
    "default": {
        "BACKEND": (
            "django.core.cache.backends.locmem.LocMemCache" if DEBUG else "django.core.cache.backends.redis.RedisCache"
        ),
        "LOCATION": "127.0.0.1:6379" if not DEBUG else "",
        "OPTIONS": (
            {
                "CLIENT_CLASS": "django_redis.client.DefaultClient",
            }
            if not DEBUG
            else {}
        ),
        "KEY_PREFIX": "document_search",
        "TIMEOUT": 60 * 15,  # 15 минут по умолчанию
    }
}

# Настройки для загрузки файлов
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024  # 10 MB
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024  # 10 MB

# Дополнительные настройки безопасности для production
if not DEBUG:
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_BROWSER_XSS_FILTER = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = "DENY"
