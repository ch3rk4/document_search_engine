# Document Search Engine

Полнофункциональная поисковая система для документов, построенная на Django REST Framework с использованием PostgreSQL для полнотекстового поиска.

## 🚀 Возможности

- **Полнотекстовый поиск**: Использование возможностей PostgreSQL для эффективного поиска
- **Многоязычная поддержка**: Поиск на русском и английском языках
- **Умные алгоритмы**: Несколько алгоритмов поиска включая PostgreSQL FTS, триграммный поиск и BM25
- **Управление документами**: Полный CRUD для документов с версионированием
- **Категоризация**: Иерархическая система категорий и тегов
- **Аутентификация**: JWT токены, API ключи, двухфакторная аутентификация
- **Оптимизация**: Кеширование результатов, индексация, асинхронные задачи
- **API документация**: Автоматическая генерация OpenAPI/Swagger документации
- **Тестирование**: Покрытие тестами >75%

## 📋 Требования

- Python 3.11+
- PostgreSQL 15+
- Redis 7+
- Docker и Docker Compose (опционально)

## 🛠 Установка

### Локальная установка

1. Клонируйте репозиторий:
```bash
git clone https://github.com/ch3rk4/document-search-engine.git
cd document-search-engine
```

2. Создайте виртуальное окружение:
```bash
python -m venv venv
source venv/bin/activate  # Linux/Mac
# или
venv\Scripts\activate  # Windows
```

3. Установите зависимости:
```bash
pip install -r requirements.txt
```

4. Создайте файл `.env` на основе `.env.example`:
```bash
cp .env.example .env
# Отредактируйте .env и укажите свои настройки
```

5. Создайте базу данных PostgreSQL:
```sql
CREATE DATABASE document_search_db;
```

6. Примените миграции:
```bash
cd src
python manage.py migrate
```

7. Создайте суперпользователя:
```bash
python manage.py createsuperuser
```

8. Соберите статические файлы:
```bash
python manage.py collectstatic
```

9. Запустите сервер разработки:
```bash
python manage.py runserver
```

### Установка с Docker

1. Клонируйте репозиторий (как выше)

2. Создайте файл `.env`:
```bash
cp .env.example .env
```

3. Запустите контейнеры:
```bash
docker-compose up -d
```

Для режима разработки:
```bash
docker-compose -f docker-compose.yml -f docker-compose.dev.yml up
```

## 📖 Использование

### API Endpoints

#### Аутентификация
- `POST /api/v1/auth/register/` - Регистрация пользователя
- `POST /api/v1/auth/login/` - Вход (получение JWT токенов)
- `POST /api/v1/auth/token/refresh/` - Обновление токена
- `POST /api/v1/auth/logout/` - Выход

#### Документы
- `GET /api/v1/documents/` - Список документов
- `POST /api/v1/documents/` - Создание документа
- `GET /api/v1/documents/{slug}/` - Получение документа
- `PUT /api/v1/documents/{slug}/` - Обновление документа
- `DELETE /api/v1/documents/{slug}/` - Удаление документа
- `POST /api/v1/documents/search/` - Поиск документов
- `POST /api/v1/documents/bulk-upload/` - Массовая загрузка
- `GET /api/v1/documents/export/` - Экспорт документов

#### Поиск
- `POST /api/v1/search/` - Выполнить поиск
- `GET /api/v1/search/suggestions/` - Получить подсказки
- `GET /api/v1/search/analytics/` - Аналитика поиска

### Примеры использования

#### Регистрация и аутентификация
```bash
# Регистрация
curl -X POST http://localhost:8000/api/v1/auth/register/ \
  -H "Content-Type: application/json" \
  -d '{
    "username": "testuser",
    "email": "test@example.com",
    "password": "SecurePass123!",
    "password_confirm": "SecurePass123!"
  }'

# Вход
curl -X POST http://localhost:8000/api/v1/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{
    "username": "testuser",
    "password": "SecurePass123!"
  }'
```

#### Работа с документами
```bash
# Создание документа
curl -X POST http://localhost:8000/api/v1/documents/ \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Мой документ",
    "content": "Содержимое документа",
    "status": "published"
  }'

# Поиск документов
curl -X POST http://localhost:8000/api/v1/documents/search/ \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "q": "python программирование",
    "algorithm": "combined"
  }'
```

## 🧪 Тестирование

Запуск всех тестов:
```bash
pytest
```

Запуск с покрытием:
```bash
pytest --cov=src --cov-report=html
```

Запуск только unit тестов:
```bash
pytest -m unit
```

Запуск только интеграционных тестов:
```bash
pytest -m integration
```

## 📊 Мониторинг и администрирование

### Django Admin
Доступен по адресу: http://localhost:8000/admin/

### API Документация
- Swagger UI: http://localhost:8000/api/docs/
- ReDoc: http://localhost:8000/api/redoc/

### Дополнительные инструменты (при использовании Docker)
- pgAdmin: http://localhost:5050/
- Flower (Celery мониторинг): http://localhost:5555/
- MailHog: http://localhost:8025/

## 🔧 Конфигурация

### Переменные окружения

| Переменная | Описание | Значение по умолчанию |
|------------|----------|----------------------|
| `SECRET_KEY` | Django secret key | - |
| `DEBUG` | Режим отладки | False |
| `DB_NAME` | Имя базы данных | document_search_db |
| `DB_USER` | Пользователь БД | postgres |
| `DB_PASSWORD` | Пароль БД | postgres |
| `DB_HOST` | Хост БД | localhost |
| `DB_PORT` | Порт БД | 5432 |
| `REDIS_URL` | URL Redis | redis://localhost:6379/0 |

### Настройка поисковых алгоритмов

В файле `src/utils/search/algorithms.py` можно настроить параметры алгоритмов:

```python
# BM25 параметры
k1 = 1.2  # Насыщение частоты термина
b = 0.75  # Нормализация длины документа

# Триграммный поиск
min_similarity = 0.3  # Минимальное сходство
```

## 🚀 Развертывание

### Production настройки

1. Установите `DEBUG=False` в `.env`
2. Настройте правильный `SECRET_KEY`
3. Добавьте домен в `ALLOWED_HOSTS`
4. Настройте HTTPS (рекомендуется использовать Nginx + Let's Encrypt)
5. Настройте резервное копирование базы данных

### Использование с Nginx

Пример конфигурации находится в `docker/nginx-app.conf`

### Масштабирование

Для масштабирования можно:
- Увеличить количество worker'ов Gunicorn
- Использовать несколько экземпляров Celery worker
- Настроить репликацию PostgreSQL
- Использовать Redis Cluster

## 🤝 Вклад в проект

1. Fork репозитория
2. Создайте feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit изменения (`git commit -m 'Add some AmazingFeature'`)
4. Push в branch (`git push origin feature/AmazingFeature`)
5. Откройте Pull Request

### Стиль кода

- Следуйте PEP 8
- Максимальная длина строки: 120 символов
- Используйте type hints
- Пишите docstrings для всех функций и классов
- Покрывайте код тестами

## 📝 Лицензия

Этот проект лицензирован под MIT License - см. файл [LICENSE](LICENSE) для деталей.

## 👥 Авторы

- Ваше Имя - *Основная работа* - [YourGithub](https://github.com/yourusername)

## 🙏 Благодарности

- Django Software Foundation
- PostgreSQL Global Development Group
- Все контрибьюторы открытого ПО