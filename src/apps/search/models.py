"""
Модели для приложения search.

Этот модуль содержит модели для отслеживания поисковых запросов,
индексации и оптимизации поискового функционала.
"""
from typing import List

from django.contrib.auth.models import User
from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import Count
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class SearchQuery(models.Model):
    """
    Модель для хранения поисковых запросов пользователей.

    Эта модель помогает нам анализировать популярные запросы,
    улучшать алгоритмы поиска и предоставлять рекомендации.
    """

    # Поисковая информация
    query_text = models.CharField(
        max_length=500,
        verbose_name=_('Текст запроса'),
        help_text=_('Оригинальный текст поискового запроса')
    )
    normalized_query = models.CharField(
        max_length=500,
        verbose_name=_('Нормализованный запрос'),
        help_text=_('Обработанный запрос для поиска'),
        db_index=True
    )
    query_terms = ArrayField(
        models.CharField(max_length=100),
        verbose_name=_('Термины запроса'),
        help_text=_('Массив отдельных поисковых терминов'),
        default=list
    )

    # Метаданные запроса
    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='search_queries',
        verbose_name=_('Пользователь')
    )
    ip_address = models.GenericIPAddressField(
        null=True,
        blank=True,
        verbose_name=_('IP адрес'),
        help_text=_('IP адрес для анонимной статистики')
    )
    user_agent = models.TextField(
        blank=True,
        verbose_name=_('User Agent'),
        help_text=_('Информация о браузере пользователя')
    )

    # Результаты поиска
    results_count = models.PositiveIntegerField(
        default=0,
        verbose_name=_('Количество результатов'),
        help_text=_('Сколько документов было найдено')
    )
    execution_time = models.FloatField(
        default=0.0,
        verbose_name=_('Время выполнения'),
        help_text=_('Время поиска в секундах')
    )
    clicked_results = ArrayField(
        models.IntegerField(),
        verbose_name=_('Кликнутые результаты'),
        help_text=_('ID документов, которые открыл пользователь'),
        default=list,
        blank=True
    )

    # Временные метки
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_('Дата создания'),
        db_index=True
    )

    # Дополнительные параметры поиска
    search_params = models.JSONField(
        default=dict,
        blank=True,
        verbose_name=_('Параметры поиска'),
        help_text=_('Фильтры, сортировка и другие параметры')
    )

    class Meta:
        verbose_name = _('Поисковый запрос')
        verbose_name_plural = _('Поисковые запросы')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['normalized_query', '-created_at']),
            models.Index(fields=['user', '-created_at']),
            models.Index(fields=['-created_at']),
        ]

    def __str__(self) -> str:
        return f"{self.query_text} ({self.created_at.strftime('%Y-%m-%d %H:%M')})"

    def add_clicked_result(self, document_id: int) -> None:
        """Добавить документ в список кликнутых результатов."""
        if document_id not in self.clicked_results:
            self.clicked_results.append(document_id)
            self.save(update_fields=['clicked_results'])

    @classmethod
    def get_popular_queries(cls, days: int = 7, limit: int = 10) -> List['SearchQuery']:
        """
        Получить популярные поисковые запросы за последние N дней.
        """
        since = timezone.now() - timezone.timedelta(days=days)
        return cls.objects.filter(
            created_at__gte=since
        ).values(
            'normalized_query'
        ).annotate(
            count=Count('id')
        ).order_by('-count')[:limit]


class SearchIndex(models.Model):
    """
    Модель для управления поисковыми индексами.

    Позволяет отслеживать состояние индексации документов
    и управлять различными типами индексов.
    """

    class IndexType(models.TextChoices):
        FULL_TEXT = 'full_text', _('Полнотекстовый')
        TRIGRAM = 'trigram', _('Триграммный')
        METAPHONE = 'metaphone', _('Метафонический')
        STEMMING = 'stemming', _('Стемминг')

    class Status(models.TextChoices):
        PENDING = 'pending', _('Ожидает')
        BUILDING = 'building', _('Строится')
        COMPLETED = 'completed', _('Завершен')
        FAILED = 'failed', _('Ошибка')

    # Основная информация
    index_type = models.CharField(
        max_length=20,
        choices=IndexType.choices,
        verbose_name=_('Тип индекса')
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        verbose_name=_('Статус')
    )

    # Статистика индекса
    documents_count = models.PositiveIntegerField(
        default=0,
        verbose_name=_('Количество документов'),
        help_text=_('Сколько документов проиндексировано')
    )
    index_size = models.BigIntegerField(
        default=0,
        verbose_name=_('Размер индекса'),
        help_text=_('Размер индекса в байтах')
    )

    # Временные метки
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_('Дата создания')
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name=_('Дата обновления')
    )
    completed_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_('Дата завершения')
    )

    # Дополнительная информация
    error_message = models.TextField(
        blank=True,
        verbose_name=_('Сообщение об ошибке')
    )
    metadata = models.JSONField(
        default=dict,
        blank=True,
        verbose_name=_('Метаданные'),
        help_text=_('Дополнительная информация об индексе')
    )

    class Meta:
        verbose_name = _('Поисковый индекс')
        verbose_name_plural = _('Поисковые индексы')
        ordering = ['-created_at']
        unique_together = [['index_type', 'status']]

    def __str__(self) -> str:
        return f"{self.get_index_type_display()} - {self.get_status_display()}"

    def mark_as_completed(self) -> None:
        """Отметить индекс как завершенный."""
        self.status = self.Status.COMPLETED
        self.completed_at = timezone.now()
        self.save(update_fields=['status', 'completed_at'])

    def mark_as_failed(self, error_message: str) -> None:
        """Отметить индекс как проваленный с ошибкой."""
        self.status = self.Status.FAILED
        self.error_message = error_message
        self.save(update_fields=['status', 'error_message'])


class SearchSuggestion(models.Model):
    """
    Модель для хранения поисковых подсказок.

    Используется для автодополнения и исправления опечаток
    в поисковых запросах.
    """

    # Основные поля
    term = models.CharField(
        max_length=200,
        unique=True,
        verbose_name=_('Термин'),
        help_text=_('Поисковый термин или фраза')
    )
    normalized_term = models.CharField(
        max_length=200,
        db_index=True,
        verbose_name=_('Нормализованный термин'),
        help_text=_('Термин после обработки')
    )

    # Статистика использования
    frequency = models.PositiveIntegerField(
        default=1,
        verbose_name=_('Частота'),
        help_text=_('Как часто используется этот термин')
    )
    last_used = models.DateTimeField(
        auto_now=True,
        verbose_name=_('Последнее использование')
    )

    # Связанные термины для исправления опечаток
    similar_terms = ArrayField(
        models.CharField(max_length=200),
        default=list,
        blank=True,
        verbose_name=_('Похожие термины'),
        help_text=_('Термины с похожим написанием')
    )

    # Метаданные
    is_active = models.BooleanField(
        default=True,
        verbose_name=_('Активен'),
        help_text=_('Показывать ли в подсказках')
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_('Дата создания')
    )

    class Meta:
        verbose_name = _('Поисковая подсказка')
        verbose_name_plural = _('Поисковые подсказки')
        ordering = ['-frequency', 'term']
        indexes = [
            models.Index(fields=['normalized_term', '-frequency']),
            models.Index(fields=['is_active', '-frequency']),
        ]

    def __str__(self) -> str:
        return self.term

    def increment_frequency(self) -> None:
        """Увеличить частоту использования термина."""
        from django.db.models import F
        SearchSuggestion.objects.filter(pk=self.pk).update(
            frequency=F('frequency') + 1,
            last_used=timezone.now()
        )

    @classmethod
    def get_suggestions(cls, query: str, limit: int = 5) -> List['SearchSuggestion']:
        """
        Получить подсказки для заданного запроса.

        Использует различные алгоритмы для поиска похожих терминов,
        включая префиксный поиск и поиск по расстоянию Левенштейна.
        """
        from django.contrib.postgres.search import TrigramSimilarity

        # Нормализуем запрос
        normalized_query = query.lower().strip()

        # Сначала ищем точные префиксные совпадения
        prefix_matches = cls.objects.filter(
            is_active=True,
            normalized_term__istartswith=normalized_query
        ).order_by('-frequency')[:limit]

        if len(prefix_matches) >= limit:
            return list(prefix_matches)

        # Если не хватает результатов, используем триграммное сходство
        remaining_limit = limit - len(prefix_matches)
        similarity_matches = cls.objects.filter(
            is_active=True
        ).exclude(
            pk__in=[s.pk for s in prefix_matches]
        ).annotate(
            similarity=TrigramSimilarity('normalized_term', normalized_query)
        ).filter(
            similarity__gt=0.3
        ).order_by('-similarity', '-frequency')[:remaining_limit]

        return list(prefix_matches) + list(similarity_matches)


class SearchCache(models.Model):
    """
    Кеш результатов поиска для оптимизации производительности.

    Сохраняет результаты частых запросов для быстрого доступа.
    """

    # Ключ кеша
    cache_key = models.CharField(
        max_length=255,
        unique=True,
        verbose_name=_('Ключ кеша'),
        help_text=_('Уникальный идентификатор запроса')
    )

    # Данные запроса
    query_text = models.CharField(
        max_length=500,
        verbose_name=_('Текст запроса')
    )
    query_params = models.JSONField(
        default=dict,
        verbose_name=_('Параметры запроса')
    )

    # Результаты
    results = models.JSONField(
        verbose_name=_('Результаты'),
        help_text=_('Закешированные результаты поиска')
    )
    results_count = models.PositiveIntegerField(
        default=0,
        verbose_name=_('Количество результатов')
    )

    # Метаданные кеша
    hit_count = models.PositiveIntegerField(
        default=0,
        verbose_name=_('Количество попаданий'),
        help_text=_('Сколько раз использовался этот кеш')
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_('Дата создания')
    )
    expires_at = models.DateTimeField(
        verbose_name=_('Дата истечения')
    )

    class Meta:
        verbose_name = _('Кеш поиска')
        verbose_name_plural = _('Кеш поиска')
        ordering = ['-hit_count', '-created_at']
        indexes = [
            models.Index(fields=['cache_key']),
            models.Index(fields=['expires_at']),
        ]

    def __str__(self) -> str:
        return f"Cache: {self.query_text[:50]}..."

    def is_valid(self) -> bool:
        """Проверить, действителен ли кеш."""
        return timezone.now() < self.expires_at

    def increment_hits(self) -> None:
        """Увеличить счетчик попаданий."""
        from django.db.models import F
        SearchCache.objects.filter(pk=self.pk).update(
            hit_count=F('hit_count') + 1
        )

    @classmethod
    def cleanup_expired(cls) -> int:
        """Удалить истекшие записи кеша."""
        deleted_count, _ = cls.objects.filter(
            expires_at__lt=timezone.now()
        ).delete()
        return deleted_count