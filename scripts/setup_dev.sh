#!/bin/bash
# Скрипт для быстрой настройки окружения разработки

set -e

echo "🚀 Настройка окружения разработки для Document Search Engine"
echo "=========================================================="

# Проверяем наличие Python
if ! command -v python3 &> /dev/null; then
    echo "❌ Python 3 не найден. Пожалуйста, установите Python 3.11+"
    exit 1
fi

# Проверяем наличие PostgreSQL
if ! command -v psql &> /dev/null; then
    echo "⚠️  PostgreSQL не найден. Убедитесь, что PostgreSQL установлен и запущен."
fi

# Создаем виртуальное окружение
echo "📦 Создание виртуального окружения..."
python3 -m venv venv

# Активируем виртуальное окружение
echo "🔄 Активация виртуального окружения..."
source venv/bin/activate

# Обновляем pip
echo "📥 Обновление pip..."
pip install --upgrade pip

# Устанавливаем зависимости
echo "📚 Установка зависимостей..."
pip install -r requirements.txt
pip install -r requirements-dev.txt

# Копируем .env файл если не существует
if [ ! -f .env ]; then
    echo "📄 Создание .env файла..."
    cp .env.example .env
    echo "⚠️  Не забудьте отредактировать .env файл!"
fi

# Создаем базу данных
echo "🗄️  Создание базы данных..."
createdb document_search_db 2>/dev/null || echo "База данных уже существует"

# Применяем миграции
echo "🔄 Применение миграций..."
cd src
python manage.py migrate

# Создаем суперпользователя
echo "👤 Создание суперпользователя..."
python manage.py shell << END
from django.contrib.auth import get_user_model
User = get_user_model()
if not User.objects.filter(username='admin').exists():
    User.objects.create_superuser('admin', 'admin@example.com', 'admin123')
    print('✅ Суперпользователь создан (admin/admin123)')
else:
    print('ℹ️  Суперпользователь уже существует')
END

# Собираем статические файлы
echo "📁 Сбор статических файлов..."
python manage.py collectstatic --noinput

# Создаем необходимые директории
echo "📂 Создание директорий..."
cd ..
mkdir -p logs media staticfiles backups

# Устанавливаем pre-commit хуки
echo "🔗 Установка pre-commit хуков..."
pre-commit install

# Выводим информацию о завершении
echo ""
echo "✅ Настройка завершена!"
echo ""
echo "Дальнейшие шаги:"
echo "1. Отредактируйте .env файл с вашими настройками"
echo "2. Запустите сервер разработки: make run"
echo "3. Откройте http://localhost:8000 в браузере"
echo "4. Админ панель: http://localhost:8000/admin (admin/admin123)"
echo "5. API документация: http://localhost:8000/api/docs/"
echo ""
echo "Полезные команды:"
echo "- make test         # Запустить тесты"
echo "- make lint         # Проверить код"
echo "- make format       # Отформатировать код"
echo "- make docker-up    # Запустить в Docker"
echo ""
echo "Удачной разработки! 🎉"