"""
Management команда для перестроения поискового индекса.

Использование:
    python manage.py rebuild_search_index --type full_text
"""
import time
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction, connection
from django.utils import timezone

from apps.documents.models import Document
from apps.search.models import SearchIndex


class Command(BaseCommand):
    """Команда для перестроения поисковых индексов."""

    help = 'Перестраивает поисковые индексы для документов'

    def add_arguments(self, parser):
        """Определение аргументов команды."""
        parser.add_argument(
            '--type',
            type=str,
            choices=['full_text', 'trigram', 'all'],
            default='all',
            help='Тип индекса для перестроения'
        )

        parser.add_argument(
            '--batch-size',
            type=int,
            default=100,
            help='Размер пакета для обработки документов'
        )

        parser.add_argument(
            '--force',
            action='store_true',
            help='Принудительное перестроение даже если индекс строится'
        )

        parser.add_argument(
            '--analyze',
            action='store_true',
            help='Выполнить ANALYZE после построения индекса'
        )

    def handle(self, *args, **options):
        """Основная логика команды."""
        index_types = []

        if options['type'] == 'all':
            index_types = [SearchIndex.IndexType.FULL_TEXT, SearchIndex.IndexType.TRIGRAM]
        else:
            index_types = [options['type']]

        for index_type in index_types:
            self.stdout.write(f'Построение индекса: {index_type}')

            try:
                self._rebuild_index(index_type, options)
            except Exception as e:
                self.stdout.write(
                    self.style.ERROR(f'Ошибка при построении индекса {index_type}: {str(e)}')
                )

    def _rebuild_index(self, index_type: str, options: Dict[str, Any]) -> None:
        """Перестраивает конкретный тип индекса."""
        # Проверяем, не строится ли уже индекс
        active_index = SearchIndex.objects.filter(
            index_type=index_type,
            status__in=[SearchIndex.Status.PENDING, SearchIndex.Status.BUILDING]
        ).first()

        if active_index and not options['force']:
            raise CommandError(
                f'Индекс {index_type} уже строится. '
                'Используйте --force для принудительного перестроения.'
            )

        # Отмечаем старые индексы как неактивные
        if active_index and options['force']:
            active_index.mark_as_failed('Прервано принудительным перестроением')

        # Создаем новый индекс
        index = SearchIndex.objects.create(
            index_type=index_type,
            status=SearchIndex.Status.BUILDING
        )

        start_time = time.time()

        try:
            if index_type == SearchIndex.IndexType.FULL_TEXT:
                self._rebuild_fulltext_index(options['batch_size'])
            elif index_type == SearchIndex.IndexType.TRIGRAM:
                self._rebuild_trigram_index(options['batch_size'])

            # Обновляем статистику
            index.documents_count = Document.objects.count()
            index.status = SearchIndex.Status.COMPLETED
            index.completed_at = timezone.now()
            index.metadata = {
                'build_time': time.time() - start_time,
                'batch_size': options['batch_size'],
            }
            index.save()

            self.stdout.write(
                self.style.SUCCESS(
                    f'Индекс {index_type} успешно построен за '
                    f'{time.time() - start_time:.2f} секунд'
                )
            )

            # Выполняем ANALYZE если указано
            if options['analyze']:
                self._analyze_tables()

        except Exception as e:
            index.mark_as_failed(str(e))
            raise

    def _rebuild_fulltext_index(self, batch_size: int) -> None:
        """Перестраивает полнотекстовый индекс."""
        total_docs = Document.objects.count()
        processed = 0

        with connection.cursor() as cursor:
            # Удаляем старый индекс если существует
            cursor.execute("""
                DROP INDEX IF EXISTS documents_document_search_vector_gin;
            """)

            # Обновляем search_vector для всех документов пакетами
            for offset in range(0, total_docs, batch_size):
                cursor.execute("""
                    UPDATE documents_document 
                    SET search_vector = 
                        setweight(to_tsvector('russian', COALESCE(title, '')), 'A') ||
                        setweight(to_tsvector('russian', COALESCE(description, '')), 'B') ||
                        setweight(to_tsvector('russian', COALESCE(content, '')), 'C')
                    WHERE id IN (
                        SELECT id FROM documents_document 
                        ORDER BY id 
                        LIMIT %s OFFSET %s
                    );
                """, [batch_size, offset])

                processed += min(batch_size, total_docs - offset)
                self.stdout.write(f'Обработано документов: {processed}/{total_docs}')

            # Создаем GIN индекс
            self.stdout.write('Создание GIN индекса...')
            cursor.execute("""
                CREATE INDEX documents_document_search_vector_gin 
                ON documents_document 
                USING gin(search_vector);
            """)

    def _rebuild_trigram_index(self, batch_size: int) -> None:
        """Перестраивает триграммный индекс."""
        with connection.cursor() as cursor:
            # Включаем расширение pg_trgm если не включено
            cursor.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm;")

            # Удаляем старые индексы
            cursor.execute("""
                DROP INDEX IF EXISTS documents_document_title_trgm;
                DROP INDEX IF EXISTS documents_document_content_trgm;
            """)

            # Создаем триграммные индексы
            self.stdout.write('Создание триграммных индексов...')

            cursor.execute("""
                CREATE INDEX documents_document_title_trgm 
                ON documents_document 
                USING gin(title gin_trgm_ops);
            """)

            cursor.execute("""
                CREATE INDEX documents_document_content_trgm 
                ON documents_document 
                USING gin(content gin_trgm_ops);
            """)

    def _analyze_tables(self) -> None:
        """Выполняет ANALYZE для оптимизации запросов."""
        self.stdout.write('Выполнение ANALYZE...')

        with connection.cursor() as cursor:
            cursor.execute("ANALYZE documents_document;")
            cursor.execute("ANALYZE documents_documentcategory;")
            cursor.execute("ANALYZE documents_documenttag;")
            cursor.execute("ANALYZE search_searchquery;")

        self.stdout.write(self.style.SUCCESS('ANALYZE выполнен успешно'))