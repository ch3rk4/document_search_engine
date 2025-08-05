# Makefile для проекта Document Search Engine

.PHONY: help
help: ## Показать это сообщение помощи
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-30s\033[0m %s\n", $$1, $$2}'

.PHONY: install
install: ## Установить зависимости
	pip install -r requirements.txt

.PHONY: install-dev
install-dev: ## Установить зависимости для разработки
	pip install -r requirements.txt
	pip install -r requirements-dev.txt

.PHONY: migrate
migrate: ## Применить миграции
	cd src && python manage.py migrate

.PHONY: makemigrations
makemigrations: ## Создать миграции
	cd src && python manage.py makemigrations

.PHONY: superuser
superuser: ## Создать суперпользователя
	cd src && python manage.py createsuperuser

.PHONY: run
run: ## Запустить сервер разработки
	cd src && python manage.py runserver

.PHONY: test
test: ## Запустить тесты
	pytest

.PHONY: test-unit
test-unit: ## Запустить unit тесты
	pytest -m unit

.PHONY: test-integration
test-integration: ## Запустить интеграционные тесты
	pytest -m integration

.PHONY: test-coverage
test-coverage: ## Запустить тесты с покрытием
	pytest --cov=src --cov-report=html --cov-report=term

.PHONY: lint
lint: ## Проверить код линтерами
	flake8 src tests
	mypy src

.PHONY: format
format: ## Отформатировать код
	black src tests --line-length 120
	isort src tests

.PHONY: clean
clean: ## Очистить временные файлы
	find . -type f -name '*.pyc' -delete
	find . -type d -name '__pycache__' -delete
	find . -type d -name '.pytest_cache' -delete
	find . -type d -name '.mypy_cache' -delete
	rm -rf htmlcov/
	rm -f .coverage
	rm -rf dist/
	rm -rf *.egg-info

.PHONY: docker-build
docker-build: ## Собрать Docker образы
	docker-compose build

.PHONY: docker-up
docker-up: ## Запустить контейнеры
	docker-compose up -d

.PHONY: docker-down
docker-down: ## Остановить контейнеры
	docker-compose down

.PHONY: docker-logs
docker-logs: ## Показать логи контейнеров
	docker-compose logs -f

.PHONY: docker-shell
docker-shell: ## Открыть shell в контейнере web
	docker-compose exec web /bin/bash

.PHONY: docker-migrate
docker-migrate: ## Применить миграции в Docker
	docker-compose exec web python src/manage.py migrate

.PHONY: docker-test
docker-test: ## Запустить тесты в Docker
	docker-compose exec web pytest

.PHONY: docker-clean
docker-clean: ## Очистить Docker ресурсы
	docker-compose down -v
	docker system prune -f

.PHONY: celery
celery: ## Запустить Celery worker
	cd src && celery -A config worker -l info

.PHONY: celery-beat
celery-beat: ## Запустить Celery beat
	cd src && celery -A config beat -l info

.PHONY: flower
flower: ## Запустить Flower для мониторинга Celery
	cd src && celery -A config flower

.PHONY: shell
shell: ## Открыть Django shell
	cd src && python manage.py shell_plus

.PHONY: dbshell
dbshell: ## Открыть PostgreSQL shell
	cd src && python manage.py dbshell

.PHONY: collectstatic
collectstatic: ## Собрать статические файлы
	cd src && python manage.py collectstatic --noinput

.PHONY: search-index
search-index: ## Перестроить поисковый индекс
	cd src && python manage.py rebuild_search_index

.PHONY: backup-db
backup-db: ## Создать резервную копию базы данных
	mkdir -p backups
	docker-compose exec db pg_dump -U postgres document_search_db > backups/backup_$(shell date +%Y%m%d_%H%M%S).sql

.PHONY: restore-db
restore-db: ## Восстановить базу данных из последней резервной копии
	docker-compose exec -T db psql -U postgres document_search_db < $(shell ls -t backups/*.sql | head -1)

.PHONY: generate-secret
generate-secret: ## Сгенерировать SECRET_KEY
	@python -c 'from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())'

.PHONY: check-deploy
check-deploy: ## Проверить готовность к развертыванию
	cd src && python manage.py check --deploy

.PHONY: performance-test
performance-test: ## Запустить тесты производительности
	locust -f tests/performance/locustfile.py --host=http://localhost:8000