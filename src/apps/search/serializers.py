"""
Сериализаторы для приложения search.

Обрабатывают данные для поисковых запросов, индексов,
подсказок и кеша результатов.
"""
from typing import Dict, Any, List
from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from .models import SearchQuery, SearchIndex, SearchSuggestion, SearchCache
from apps.documents.models import Document
from apps.documents.serializers import DocumentListSerializer


class SearchQuerySerializer(serializers.ModelSerializer):
    """
    Сериализатор для истории поисковых запросов.

    Отображает информацию о выполненных поисках.
    """

    user_username = serializers.CharField(
        source='user.username',
        read_only=True,
        allow_null=True
    )
    clicked_documents = serializers.SerializerMethodField()

    class Meta:
        model = SearchQuery
        fields = [
            'id', 'query_text', 'normalized_query', 'query_terms',
            'user', 'user_username', 'results_count', 'execution_time',
            'clicked_results', 'clicked_documents', 'created_at',
            'search_params'
        ]
        read_only_fields = ['id', 'normalized_query', 'query_terms', 'created_at']

    def get_clicked_documents(self, obj: SearchQuery) -> List[Dict[str, Any]]:
        """Получить информацию о документах, на которые кликнул пользователь."""
        if not obj.clicked_results:
            return []

        documents = Document.objects.filter(
            id__in=obj.clicked_results
        ).select_related('author', 'category')[:10]

        return DocumentListSerializer(documents, many=True).data


class SearchIndexSerializer(serializers.ModelSerializer):
    """
    Сериализатор для поисковых индексов.

    Управление и мониторинг состояния индексов.
    """

    build_duration = serializers.SerializerMethodField()

    class Meta:
        model = SearchIndex
        fields = [
            'id', 'index_type', 'status', 'documents_count',
            'index_size', 'created_at', 'updated_at', 'completed_at',
            'build_duration', 'error_message', 'metadata'
        ]
        read_only_fields = [
            'id', 'created_at', 'updated_at', 'completed_at',
            'documents_count', 'index_size'
        ]

    def get_build_duration(self, obj: SearchIndex) -> Optional[float]:
        """Получить время построения индекса в секундах."""
        if obj.completed_at and obj.created_at:
            duration = obj.completed_at - obj.created_at
            return duration.total_seconds()
        return None

    def validate(self, attrs: Dict[str, Any]) -> Dict[str, Any]:
        """Валидация данных индекса."""
        index_type = attrs.get('index_type', self.instance.index_type if self.instance else None)
        status = attrs.get('status', self.instance.status if self.instance else None)

        # Проверяем, что не существует активного индекса такого же типа
        if not self.instance:  # Только при создании
            active_index = SearchIndex.objects.filter(
                index_type=index_type,
                status__in=[SearchIndex.Status.PENDING, SearchIndex.Status.BUILDING]
            ).exists()

            if active_index:
                raise serializers.ValidationError(
                    f"Индекс типа {index_type} уже строится или ожидает построения"
                )

        return attrs


class SearchSuggestionSerializer(serializers.ModelSerializer):
    """
    Сериализатор для поисковых подсказок.

    Управление автодополнением и исправлением опечаток.
    """

    class Meta:
        model = SearchSuggestion
        fields = [
            'id', 'term', 'normalized_term', 'frequency',
            'last_used', 'similar_terms', 'is_active', 'created_at'
        ]
        read_only_fields = ['id', 'normalized_term', 'created_at', 'last_used']

    def validate_term(self, value: str) -> str:
        """Валидация термина."""
        # Проверяем минимальную длину
        if len(value) < 2:
            raise serializers.ValidationError(
                "Термин должен содержать минимум 2 символа"
            )

        # Проверяем максимальную длину
        if len(value) > 100:
            raise serializers.ValidationError(
                "Термин не должен превышать 100 символов"
            )

        return value.strip()

    def create(self, validated_data: Dict[str, Any]) -> SearchSuggestion:
        """Создание новой подсказки с нормализацией."""
        # Нормализуем термин
        term = validated_data['term']
        validated_data['normalized_term'] = term.lower().strip()

        # Проверяем существование
        existing = SearchSuggestion.objects.filter(
            normalized_term=validated_data['normalized_term']
        ).first()

        if existing:
            # Увеличиваем частоту существующей подсказки
            existing.increment_frequency()
            return existing

        return super().create(validated_data)


class SearchCacheSerializer(serializers.ModelSerializer):
    """
    Сериализатор для кеша поисковых результатов.

    Отображение статистики кеширования.
    """

    is_valid = serializers.SerializerMethodField()
    time_to_live = serializers.SerializerMethodField()

    class Meta:
        model = SearchCache
        fields = [
            'id', 'cache_key', 'query_text', 'query_params',
            'results_count', 'hit_count', 'created_at', 'expires_at',
            'is_valid', 'time_to_live'
        ]
        read_only_fields = ['id', 'cache_key', 'created_at']

    def get_is_valid(self, obj: SearchCache) -> bool:
        """Проверить валидность кеша."""
        return obj.is_valid()

    def get_time_to_live(self, obj: SearchCache) -> Optional[float]:
        """Получить оставшееся время жизни кеша в секундах."""
        if obj.is_valid():
            remaining = obj.expires_at - timezone.now()
            return remaining.total_seconds()
        return None


class SearchResultSerializer(serializers.ModelSerializer):
    """
    Сериализатор для результатов поиска.

    Оптимизирован для отображения результатов с подсветкой
    и дополнительной информацией о релевантности.
    """

    author_username = serializers.CharField(
        source='author.username',
        read_only=True
    )
    category_name = serializers.CharField(
        source='category.name',
        read_only=True,
        allow_null=True
    )
    tags = serializers.StringRelatedField(many=True, read_only=True)

    # Поисковые метаданные
    search_rank = serializers.FloatField(read_only=True)
    headline = serializers.CharField(read_only=True, allow_null=True)
    relevance_score = serializers.FloatField(read_only=True, allow_null=True)

    class Meta:
        model = Document
        fields = [
            'id', 'title', 'slug', 'description', 'document_type',
            'author', 'author_username', 'category', 'category_name',
            'tags', 'created_at', 'published_at', 'view_count',
            'search_rank', 'headline', 'relevance_score'
        ]
        read_only_fields = fields


class SearchAnalyticsSerializer(serializers.Serializer):
    """
    Сериализатор для аналитики поиска.

    Агрегированные данные о поисковой активности.
    """

    period = serializers.ChoiceField(
        choices=['day', 'week', 'month', 'year'],
        default='week'
    )

    # Статистика запросов
    total_queries = serializers.IntegerField(read_only=True)
    unique_queries = serializers.IntegerField(read_only=True)
    avg_execution_time = serializers.FloatField(read_only=True)
    avg_results_count = serializers.FloatField(read_only=True)

    # Популярные запросы
    top_queries = serializers.ListField(
        child=serializers.DictField(),
        read_only=True
    )

    # Запросы без результатов
    no_results_queries = serializers.ListField(
        child=serializers.DictField(),
        read_only=True
    )

    # Производительность
    cache_hit_rate = serializers.FloatField(read_only=True)
    index_coverage = serializers.DictField(read_only=True)

    # Тренды
    query_trends = serializers.ListField(
        child=serializers.DictField(),
        read_only=True
    )


class SearchExportSerializer(serializers.Serializer):
    """
    Сериализатор для экспорта результатов поиска.

    Поддерживает различные форматы экспорта.
    """

    format = serializers.ChoiceField(
        choices=['json', 'csv', 'xlsx'],
        default='json',
        help_text="Формат экспорта"
    )
    fields = serializers.ListField(
        child=serializers.CharField(),
        required=False,
        help_text="Список полей для экспорта"
    )
    include_content = serializers.BooleanField(
        default=False,
        help_text="Включить полное содержимое документов"
    )
    max_results = serializers.IntegerField(
        default=100,
        min_value=1,
        max_value=1000,
        help_text="Максимальное количество результатов"
    )

    def validate_fields(self, value: List[str]) -> List[str]:
        """Валидация списка полей."""
        if not value:
            # Поля по умолчанию
            return ['id', 'title', 'description', 'author', 'created_at']

        # Проверяем допустимые поля
        allowed_fields = {
            'id', 'title', 'slug', 'description', 'content',
            'document_type', 'author', 'category', 'tags',
            'created_at', 'updated_at', 'published_at',
            'view_count', 'file_size'
        }

        invalid_fields = set(value) - allowed_fields
        if invalid_fields:
            raise serializers.ValidationError(
                f"Недопустимые поля: {', '.join(invalid_fields)}"
            )

        return value


class BulkSearchSerializer(serializers.Serializer):
    """
    Сериализатор для массового поиска.

    Позволяет выполнять несколько поисковых запросов одновременно.
    """

    queries = serializers.ListField(
        child=serializers.CharField(min_length=2, max_length=500),
        min_length=1,
        max_length=10,
        help_text="Список поисковых запросов"
    )
    algorithm = serializers.ChoiceField(
        choices=['postgres', 'trigram', 'bm25', 'combined'],
        default='combined',
        help_text="Алгоритм поиска для всех запросов"
    )
    max_results_per_query = serializers.IntegerField(
        default=10,
        min_value=1,
        max_value=50,
        help_text="Максимум результатов на запрос"
    )

    def validate_queries(self, value: List[str]) -> List[str]:
        """Валидация списка запросов."""
        # Удаляем дубликаты
        unique_queries = list(dict.fromkeys(value))

        # Проверяем количество уникальных запросов
        if len(unique_queries) > 10:
            raise serializers.ValidationError(
                "Максимальное количество уникальных запросов: 10"
            )

        return unique_queries


class SearchStatisticsSerializer(serializers.Serializer):
    """
    Сериализатор для общей статистики поиска.

    Предоставляет метрики для мониторинга системы.
    """

    # Общие метрики
    total_documents = serializers.IntegerField(read_only=True)
    indexed_documents = serializers.IntegerField(read_only=True)
    total_searches = serializers.IntegerField(read_only=True)
    unique_users = serializers.IntegerField(read_only=True)

    # Производительность
    avg_search_time = serializers.FloatField(read_only=True)
    cache_size = serializers.IntegerField(read_only=True)
    cache_hit_ratio = serializers.FloatField(read_only=True)

    # Индексы
    index_status = serializers.DictField(read_only=True)
    last_index_update = serializers.DateTimeField(read_only=True)

    # Активность
    searches_today = serializers.IntegerField(read_only=True)
    searches_this_week = serializers.IntegerField(read_only=True)
    searches_this_month = serializers.IntegerField(read_only=True)

    # Популярность
    most_searched_terms = serializers.ListField(
        child=serializers.DictField(),
        read_only=True
    )
    most_viewed_documents = serializers.ListField(
        child=serializers.DictField(),
        read_only=True
    )