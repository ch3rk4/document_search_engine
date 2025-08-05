"""
Асинхронные задачи для Celery.

В данном примере представлены заглушки задач.
В реальном проекте здесь были бы настоящие Celery задачи.
"""
import logging
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta

from django.utils import timezone
from django.db.models import F

logger = logging.getLogger(__name__)


# Декоратор-заглушка для Celery задач
def task(func):
    """Декоратор-заглушка для Celery задач."""

    def wrapper(*args, **kwargs):
        logger.info(f"Выполнение задачи {func.__name__} с аргументами: {args}, {kwargs}")
        return func(*args, **kwargs)

    # Добавляем метод delay для совместимости с Celery API
    wrapper.delay = lambda *args, **kwargs: wrapper(*args, **kwargs)
    wrapper.apply_async = lambda *args, **kwargs: wrapper(*args, **kwargs)

    return wrapper


@task
def rebuild_search_index(index_id: int) -> None:
    """
    Перестроение поискового индекса.

    Args:
        index_id: ID индекса для построения
    """
    from src.apps.search.models import SearchIndex
    from src.apps.documents.models import Document
    from django.contrib.postgres.search import SearchVector

    try:
        # Получаем индекс
        index = SearchIndex.objects.get(id=index_id)
        index.status = SearchIndex.Status.BUILDING
        index.save()

        # Имитация построения индекса
        logger.info(f"Начало построения индекса {index.index_type}")

        # Обновляем поисковые векторы для всех документов
        documents = Document.objects.all()
        total_docs = documents.count()

        for i, doc in enumerate(documents):
            # Обновляем search_vector
            doc.save()  # Это вызовет сигнал обновления search_vector

            # Логируем прогресс
            if i % 100 == 0:
                logger.info(f"Обработано {i}/{total_docs} документов")

        # Обновляем статистику индекса
        index.documents_count = total_docs
        index.status = SearchIndex.Status.COMPLETED
        index.completed_at = timezone.now()
        index.save()

        logger.info(f"Индекс {index.index_type} успешно построен")

    except Exception as e:
        logger.error(f"Ошибка построения индекса: {str(e)}")
        if 'index' in locals():
            index.mark_as_failed(str(e))


@task
def process_document_upload(document_id: int) -> None:
    """
    Обработка загруженного документа.

    Извлекает текст, генерирует превью, обновляет метаданные.

    Args:
        document_id: ID документа для обработки
    """
    from src.apps.documents.models import Document
    from src.utils.text_extraction import TextExtractor

    try:
        document = Document.objects.get(id=document_id)

        if document.original_file:
            # Извлекаем текст
            extractor = TextExtractor()
            extracted_text = extractor.extract(document.original_file)

            # Обновляем содержимое
            document.content = extracted_text

            # Вычисляем статистику
            stats = TextExtractor.get_text_stats(extracted_text)
            document.metadata = document.metadata or {}
            document.metadata['text_stats'] = stats

            document.save()

            logger.info(f"Документ {document_id} успешно обработан")

    except Exception as e:
        logger.error(f"Ошибка обработки документа {document_id}: {str(e)}")


@task
def cleanup_expired_cache() -> int:
    """
    Очистка истекшего кеша.

    Returns:
        Количество удаленных записей
    """
    from src.apps.search.models import SearchCache

    deleted_count = SearchCache.cleanup_expired()
    logger.info(f"Удалено {deleted_count} истекших записей кеша")

    return deleted_count


@task
def send_email_notification(
        user_id: int,
        subject: str,
        template: str,
        context: Dict[str, Any]
) -> bool:
    """
    Отправка email уведомления.

    Args:
        user_id: ID пользователя
        subject: Тема письма
        template: Шаблон письма
        context: Контекст для шаблона

    Returns:
        True если отправлено успешно
    """
    from django.contrib.auth.models import User
    from django.core.mail import send_mail
    from django.template.loader import render_to_string

    try:
        user = User.objects.get(id=user_id)

        if not user.email:
            logger.warning(f"У пользователя {user_id} не указан email")
            return False

        # Рендерим шаблон
        html_content = render_to_string(f'emails/{template}.html', context)

        # Отправляем письмо
        send_mail(
            subject=subject,
            message='',  # Текстовая версия
            from_email='noreply@documentsearch.com',
            recipient_list=[user.email],
            html_message=html_content,
            fail_silently=False
        )

        logger.info(f"Email отправлен пользователю {user_id}")
        return True

    except Exception as e:
        logger.error(f"Ошибка отправки email: {str(e)}")
        return False


@task
def update_search_suggestions() -> None:
    """
    Обновление поисковых подсказок на основе популярных запросов.
    """
    from src.apps.search.models import SearchQuery, SearchSuggestion

    # Получаем популярные запросы за последнюю неделю
    since = timezone.now() - timedelta(days=7)

    popular_queries = SearchQuery.objects.filter(
        created_at__gte=since,
        results_count__gt=0  # Только успешные поиски
    ).values('normalized_query').annotate(
        frequency=F('results_count')
    ).filter(frequency__gte=5).order_by('-frequency')[:100]

    # Обновляем или создаем подсказки
    for query_data in popular_queries:
        term = query_data['normalized_query']
        frequency = query_data['frequency']

        SearchSuggestion.objects.update_or_create(
            normalized_term=term,
            defaults={
                'term': term,
                'frequency': frequency,
                'is_active': True
            }
        )

    logger.info("Поисковые подсказки обновлены")


@task
def generate_search_analytics_report(period: str = 'week') -> Dict[str, Any]:
    """
    Генерация отчета по поисковой аналитике.

    Args:
        period: Период отчета ('day', 'week', 'month')

    Returns:
        Словарь с данными отчета
    """
    from src.apps.search.models import SearchQuery
    from django.db.models import Count, Avg

    # Определяем временной диапазон
    now = timezone.now()
    if period == 'day':
        since = now - timedelta(days=1)
    elif period == 'week':
        since = now - timedelta(weeks=1)
    else:
        since = now - timedelta(days=30)

    # Собираем статистику
    queries = SearchQuery.objects.filter(created_at__gte=since)

    report = {
        'period': period,
        'generated_at': now,
        'total_searches': queries.count(),
        'unique_queries': queries.values('normalized_query').distinct().count(),
        'avg_results': queries.aggregate(avg=Avg('results_count'))['avg'] or 0,
        'avg_execution_time': queries.aggregate(avg=Avg('execution_time'))['avg'] or 0,
        'top_queries': list(
            queries.values('query_text').annotate(
                count=Count('id')
            ).order_by('-count')[:20]
        ),
        'no_results_queries': list(
            queries.filter(results_count=0).values('query_text').annotate(
                count=Count('id')
            ).order_by('-count')[:10]
        )
    }

    logger.info(f"Сгенерирован отчет по аналитике за период: {period}")

    return report


@task
def check_document_duplicates(document_id: int) -> Optional[int]:
    """
    Проверка документа на дубликаты.

    Args:
        document_id: ID документа для проверки

    Returns:
        ID дубликата если найден, иначе None
    """
    from src.apps.documents.models import Document
    import hashlib

    try:
        document = Document.objects.get(id=document_id)

        # Вычисляем хеш содержимого
        content_hash = hashlib.sha256(
            document.content.encode('utf-8')
        ).hexdigest()

        # Ищем документы с таким же хешом
        duplicate = Document.objects.exclude(
            id=document_id
        ).filter(
            file_hash=content_hash
        ).first()

        if duplicate:
            logger.warning(f"Найден дубликат документа {document_id}: {duplicate.id}")
            return duplicate.id

        # Обновляем хеш документа
        document.file_hash = content_hash
        document.save(update_fields=['file_hash'])

    except Exception as e:
        logger.error(f"Ошибка проверки дубликатов: {str(e)}")

    return None


@task
def optimize_database_indexes() -> None:
    """
    Оптимизация индексов базы данных.

    Анализирует использование индексов и выполняет VACUUM/ANALYZE.
    """
    from django.db import connection

    with connection.cursor() as cursor:
        # Анализируем таблицы
        tables = [
            'documents_document',
            'documents_documentcategory',
            'documents_documenttag',
            'search_searchquery',
            'search_searchcache'
        ]

        for table in tables:
            cursor.execute(f"ANALYZE {table};")
            logger.info(f"Выполнен ANALYZE для таблицы {table}")

        # Выполняем VACUUM для освобождения места
        cursor.execute("VACUUM ANALYZE;")
        logger.info("Выполнена оптимизация базы данных")


@task
def backup_search_statistics() -> str:
    """
    Резервное копирование статистики поиска.

    Returns:
        Путь к файлу резервной копии
    """
    import json
    from django.conf import settings

    # Собираем данные для резервного копирования
    backup_data = {
        'created_at': timezone.now().isoformat(),
        'search_queries': [],
        'search_suggestions': [],
        'popular_documents': []
    }

    # Здесь был бы код сбора данных

    # Сохраняем в файл
    backup_path = settings.BASE_DIR / 'backups' / f'search_stats_{timezone.now().strftime("%Y%m%d_%H%M%S")}.json'
    backup_path.parent.mkdir(exist_ok=True)

    with open(backup_path, 'w') as f:
        json.dump(backup_data, f, indent=2, ensure_ascii=False)

    logger.info(f"Создана резервная копия статистики: {backup_path}")

    return str(backup_path)