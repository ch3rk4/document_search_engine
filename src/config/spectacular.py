"""
Конфигурация для drf-spectacular (OpenAPI документация).

Настройки схемы API и расширения документации.
"""
from drf_spectacular.extensions import OpenApiAuthenticationExtension
from drf_spectacular.plumbing import build_bearer_security_scheme_object


class JWTAuthenticationExtension(OpenApiAuthenticationExtension):
    """
    Расширение для JWT аутентификации в OpenAPI схеме.
    """

    target_class = 'rest_framework_simplejwt.authentication.JWTAuthentication'
    name = 'JWT'

    def get_security_definition(self, auto_schema):
        """Определение схемы безопасности для JWT."""
        return build_bearer_security_scheme_object(
            header_name='Authorization',
            token_prefix='Bearer',
        )


# Дополнительные настройки для spectacular
SPECTACULAR_DEFAULTS = {
    'TITLE': 'Document Search Engine API',
    'DESCRIPTION': '''
    # Document Search Engine API

    Полнофункциональная поисковая система для документов с расширенными возможностями.

    ## Основные возможности:

    - 🔍 **Полнотекстовый поиск** с поддержкой русского и английского языков
    - 📄 **Управление документами** с версионированием
    - 🏷️ **Категоризация и теги** для организации контента
    - 🔐 **JWT аутентификация** и API ключи
    - 📊 **Аналитика и статистика** поисковых запросов
    - 🚀 **Оптимизированные алгоритмы** поиска

    ## Аутентификация

    API поддерживает два типа аутентификации:

    1. **JWT токены** - для обычных пользователей
    2. **API ключи** - для программного доступа

    ### Получение JWT токена:

    ```bash
    POST /api/v1/auth/login/
    {
        "username": "your_username",
        "password": "your_password"
    }
    ```

    ### Использование токена:

    ```bash
    Authorization: Bearer your_jwt_token
    ```

    ## Пагинация

    Все списковые эндпоинты поддерживают пагинацию:

    - `page` - номер страницы
    - `page_size` - размер страницы (макс. 100)

    ## Фильтрация

    Документы можно фильтровать по:

    - Категории
    - Тегам
    - Автору
    - Статусу
    - Дате создания/публикации

    ## Поиск

    Поддерживаются различные алгоритмы поиска:

    - `postgres` - PostgreSQL полнотекстовый поиск
    - `trigram` - Триграммный поиск (для опечаток)
    - `bm25` - Алгоритм BM25
    - `combined` - Комбинированный поиск
    ''',
    'VERSION': '1.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
    'COMPONENT_SPLIT_REQUEST': True,
    'SCHEMA_PATH_PREFIX': '/api/v1',

    # Группировка эндпоинтов по тегам
    'TAGS': [
        {'name': 'Authentication', 'description': 'Аутентификация и управление пользователями'},
        {'name': 'Documents', 'description': 'Управление документами'},
        {'name': 'Categories', 'description': 'Категории документов'},
        {'name': 'Tags', 'description': 'Теги документов'},
        {'name': 'Search', 'description': 'Поисковый функционал'},
        {'name': 'Analytics', 'description': 'Аналитика и статистика'},
    ],

    # Контактная информация
    'CONTACT': {
        'name': 'API Support',
        'email': 'api@example.com',
    },

    # Лицензия
    'LICENSE': {
        'name': 'MIT',
        'url': 'https://opensource.org/licenses/MIT',
    },

    # Внешняя документация
    'EXTERNAL_DOCS': {
        'description': 'Полная документация',
        'url': 'https://docs.example.com',
    },

    # Серверы
    'SERVERS': [
        {'url': 'http://localhost:8000', 'description': 'Локальный сервер разработки'},
        {'url': 'https://api.example.com', 'description': 'Production сервер'},
    ],

    # Настройки схемы
    'SCHEMA_MOUNT_PATH': '/api/schema/',
    'SCHEMA_COERCE_PATH_PK_SUFFIX': True,
    'SCHEMA_INFERENCE_RULES': [
        'drf_spectacular.extensions.OpenApiAuthenticationExtension',
        'drf_spectacular.extensions.OpenApiSerializerExtension',
        'drf_spectacular.extensions.OpenApiViewExtension',
        'drf_spectacular.extensions.OpenApiFilterExtension',
    ],

    # Настройки Swagger UI
    'SWAGGER_UI_SETTINGS': {
        'deepLinking': True,
        'persistAuthorization': True,
        'displayOperationId': False,
        'filter': True,
        'defaultModelsExpandDepth': 2,
        'defaultModelExpandDepth': 1,
        'docExpansion': 'list',
        'tagsSorter': 'alpha',
        'operationsSorter': 'alpha',
        'showExtensions': True,
        'showCommonExtensions': True,
    },

    # Примеры запросов
    'EXAMPLES': {
        'DocumentCreateExample': {
            'value': {
                'title': 'Пример документа',
                'description': 'Это пример создания документа',
                'content': 'Содержимое документа...',
                'category': 1,
                'tags': ['python', 'django'],
                'status': 'draft'
            }
        },
        'SearchQueryExample': {
            'value': {
                'q': 'python программирование',
                'algorithm': 'combined',
                'category': 1,
                'tags': ['python'],
                'ordering': 'relevance'
            }
        },
        'UserRegistrationExample': {
            'value': {
                'username': 'newuser',
                'email': 'newuser@example.com',
                'password': 'SecurePass123!',
                'password_confirm': 'SecurePass123!',
                'first_name': 'Иван',
                'last_name': 'Иванов'
            }
        }
    },

    # Коды ответов
    'POSTPROCESSING_HOOKS': [
        'drf_spectacular.hooks.postprocess_schema_enums',
    ],

    # Исключения из схемы
    'EXCLUDE_PATH_PATTERNS': [
        r'^/admin/',
        r'^/static/',
        r'^/media/',
    ],
}