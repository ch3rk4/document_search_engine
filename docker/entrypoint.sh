#!/bin/sh
# Entrypoint скрипт для Docker контейнера

set -e

# Ждем доступности базы данных
echo "Waiting for PostgreSQL..."
while ! nc -z db 5432; do
  sleep 0.1
done
echo "PostgreSQL is ready!"

# Ждем доступности Redis
echo "Waiting for Redis..."
while ! nc -z redis 6379; do
  sleep 0.1
done
echo "Redis is ready!"

# Переходим в директорию с manage.py
cd /app/src

# Применяем миграции
echo "Applying database migrations..."
python manage.py migrate --noinput

# Собираем статические файлы
echo "Collecting static files..."
python manage.py collectstatic --noinput --clear

# Создаем суперпользователя если его нет
echo "Creating superuser if it doesn't exist..."
python manage.py shell << END
from django.contrib.auth import get_user_model
User = get_user_model()
if not User.objects.filter(username='admin').exists():
    User.objects.create_superuser('admin', 'admin@example.com', 'adminpass123')
    print('Superuser created.')
else:
    print('Superuser already exists.')
END

# Загружаем начальные данные если нужно
if [ "$LOAD_INITIAL_DATA" = "true" ]; then
    echo "Loading initial data..."
    python manage.py loaddata initial_data.json || true
fi

# Запускаем команду, переданную в CMD
exec "$@"