"""
Management команда для импорта документов из различных источников.

Использование:
    python manage.py import_documents --source /path/to/documents --format txt
"""
import os
import json
import csv
from pathlib import Path
from typing import List, Dict, Any

from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth.models import User
from django.db import transaction
from django.utils.text import slugify

from src.apps.documents.models import Document, DocumentCategory
from src.utils.text_extraction import TextExtractor


class Command(BaseCommand):
    """Команда для массового импорта документов."""

    help = 'Импортирует документы из файлов или директорий'

    def add_arguments(self, parser):
        """Определение аргументов команды."""
        parser.add_argument(
            '--source',
            type=str,
            required=True,
            help='Путь к файлу или директории с документами'
        )

        parser.add_argument(
            '--format',
            type=str,
            choices=['txt', 'pdf', 'docx', 'json', 'csv', 'auto'],
            default='auto',
            help='Формат импортируемых файлов'
        )

        parser.add_argument(
            '--category',
            type=str,
            help='Слаг категории для импортированных документов'
        )

        parser.add_argument(
            '--author',
            type=str,
            default='admin',
            help='Username автора документов'
        )

        parser.add_argument(
            '--status',
            type=str,
            choices=['draft', 'published'],
            default='draft',
            help='Статус импортированных документов'
        )

        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Выполнить пробный запуск без сохранения'
        )

        parser.add_argument(
            '--update-existing',
            action='store_true',
            help='Обновлять существующие документы'
        )

    def handle(self, *args, **options):
        """Основная логика команды."""
        source = Path(options['source'])

        if not source.exists():
            raise CommandError(f'Источник {source} не существует')

        # Получаем автора
        try:
            author = User.objects.get(username=options['author'])
        except User.DoesNotExist:
            raise CommandError(f'Пользователь {options["author"]} не найден')

        # Получаем категорию если указана
        category = None
        if options['category']:
            try:
                category = DocumentCategory.objects.get(slug=options['category'])
            except DocumentCategory.DoesNotExist:
                raise CommandError(f'Категория {options["category"]} не найдена')

        # Определяем файлы для импорта
        if source.is_file():
            files = [source]
        else:
            files = self._get_files_from_directory(source, options['format'])

        self.stdout.write(f'Найдено {len(files)} файлов для импорта')

        # Импортируем файлы
        imported = 0
        errors = []

        with transaction.atomic():
            for file_path in files:
                try:
                    if options['format'] == 'json':
                        imported += self._import_json(file_path, author, category, options)
                    elif options['format'] == 'csv':
                        imported += self._import_csv(file_path, author, category, options)
                    else:
                        imported += self._import_document_file(file_path, author, category, options)
                except Exception as e:
                    errors.append(f'{file_path}: {str(e)}')
                    self.stdout.write(self.style.ERROR(f'Ошибка при импорте {file_path}: {str(e)}'))

            if options['dry_run']:
                # Откатываем транзакцию при пробном запуске
                transaction.set_rollback(True)
                self.stdout.write(self.style.WARNING('Пробный запуск - изменения не сохранены'))

        # Выводим результаты
        self.stdout.write(self.style.SUCCESS(f'Импортировано документов: {imported}'))

        if errors:
            self.stdout.write(self.style.ERROR(f'Ошибок: {len(errors)}'))
            for error in errors[:10]:  # Показываем первые 10 ошибок
                self.stdout.write(self.style.ERROR(f'  - {error}'))

    def _get_files_from_directory(self, directory: Path, format_filter: str) -> List[Path]:
        """Получает список файлов из директории."""
        extensions = {
            'txt': ['.txt'],
            'pdf': ['.pdf'],
            'docx': ['.docx', '.doc'],
            'auto': ['.txt', '.pdf', '.docx', '.doc', '.html', '.md'],
        }

        allowed_extensions = extensions.get(format_filter, [])
        files = []

        for ext in allowed_extensions:
            files.extend(directory.rglob(f'*{ext}'))

        return sorted(files)

    def _import_document_file(self, file_path: Path, author: User,
                              category: DocumentCategory, options: Dict[str, Any]) -> int:
        """Импортирует отдельный файл документа."""
        # Извлекаем текст
        extractor = TextExtractor()

        with open(file_path, 'rb') as f:
            try:
                content = extractor.extract(f)
            except Exception as e:
                raise CommandError(f'Не удалось извлечь текст: {str(e)}')

        # Создаем документ
        title = file_path.stem.replace('_', ' ').replace('-', ' ').title()
        slug = slugify(title)

        # Проверяем существование
        if Document.objects.filter(slug=slug).exists():
            if options['update_existing']:
                document = Document.objects.get(slug=slug)
                document.content = content
                document.save()
                self.stdout.write(f'Обновлен: {title}')
            else:
                self.stdout.write(self.style.WARNING(f'Пропущен (уже существует): {title}'))
                return 0
        else:
            document = Document.objects.create(
                title=title,
                slug=slug,
                content=content,
                author=author,
                category=category,
                status=options['status'],
                document_type=self._detect_document_type(file_path)
            )
            self.stdout.write(f'Импортирован: {title}')

        return 1

    def _import_json(self, file_path: Path, author: User,
                     category: DocumentCategory, options: Dict[str, Any]) -> int:
        """Импортирует документы из JSON файла."""
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        if not isinstance(data, list):
            data = [data]

        imported = 0
        for item in data:
            slug = item.get('slug', slugify(item['title']))

            if Document.objects.filter(slug=slug).exists():
                if not options['update_existing']:
                    continue
                document = Document.objects.get(slug=slug)
                for key, value in item.items():
                    if hasattr(document, key) and key not in ['id', 'author', 'created_at']:
                        setattr(document, key, value)
                document.save()
            else:
                document = Document.objects.create(
                    title=item['title'],
                    slug=slug,
                    description=item.get('description', ''),
                    content=item.get('content', ''),
                    author=author,
                    category=category or item.get('category'),
                    status=item.get('status', options['status']),
                    document_type=item.get('document_type', Document.DocumentType.TEXT)
                )

            imported += 1

        return imported

    def _import_csv(self, file_path: Path, author: User,
                    category: DocumentCategory, options: Dict[str, Any]) -> int:
        """Импортирует документы из CSV файла."""
        imported = 0

        with open(file_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)

            for row in reader:
                slug = row.get('slug', slugify(row['title']))

                if Document.objects.filter(slug=slug).exists():
                    if not options['update_existing']:
                        continue
                    document = Document.objects.get(slug=slug)
                    document.title = row['title']
                    document.content = row.get('content', '')
                    document.description = row.get('description', '')
                    document.save()
                else:
                    Document.objects.create(
                        title=row['title'],
                        slug=slug,
                        description=row.get('description', ''),
                        content=row.get('content', ''),
                        author=author,
                        category=category,
                        status=options['status']
                    )

                imported += 1

        return imported

    def _detect_document_type(self, file_path: Path) -> str:
        """Определяет тип документа по расширению файла."""
        ext_to_type = {
            '.pdf': Document.DocumentType.PDF,
            '.doc': Document.DocumentType.DOCX,
            '.docx': Document.DocumentType.DOCX,
            '.txt': Document.DocumentType.TEXT,
            '.html': Document.DocumentType.HTML,
            '.md': Document.DocumentType.MARKDOWN,
        }

        return ext_to_type.get(file_path.suffix.lower(), Document.DocumentType.TEXT)