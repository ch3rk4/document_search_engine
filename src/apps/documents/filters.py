"""
Фильтры для приложения documents.

Реализует расширенную фильтрацию документов с использованием django-filter.
"""
from django.contrib.auth.models import User
from django_filters import rest_framework as filters

from .models import Document, DocumentCategory, DocumentTag


class DocumentFilter(filters.FilterSet):
    """
    Фильтр для документов с поддержкой различных параметров.
    """

    # Текстовые фильтры
    title = filters.CharFilter(
        field_name='title',
        lookup_expr='icontains',
        help_text='Поиск по заголовку (частичное совпадение)'
    )

    description = filters.CharFilter(
        field_name='description',
        lookup_expr='icontains',
        help_text='Поиск по описанию (частичное совпадение)'
    )

    content = filters.CharFilter(
        field_name='content',
        lookup_expr='icontains',
        help_text='Поиск по содержимому (частичное совпадение)'
    )

    # Фильтры по связям
    author = filters.ModelChoiceFilter(
        queryset=User.objects.all(),
        field_name='author',
        help_text='Фильтр по автору'
    )

    author_username = filters.CharFilter(
        field_name='author__username',
        lookup_expr='iexact',
        help_text='Фильтр по имени пользователя автора'
    )

    category = filters.ModelChoiceFilter(
        queryset=DocumentCategory.objects.all(),
        field_name='category',
        help_text='Фильтр по категории'
    )

    category_slug = filters.CharFilter(
        field_name='category__slug',
        lookup_expr='exact',
        help_text='Фильтр по слагу категории'
    )

    tags = filters.ModelMultipleChoiceFilter(
        queryset=DocumentTag.objects.all(),
        field_name='tags',
        help_text='Фильтр по тегам (множественный выбор)'
    )

    tag_names = filters.CharFilter(
        method='filter_by_tag_names',
        help_text='Фильтр по названиям тегов (через запятую)'
    )

    # Фильтры по типу и статусу
    document_type = filters.MultipleChoiceFilter(
        choices=Document.DocumentType.choices,
        help_text='Фильтр по типу документа'
    )

    status = filters.ChoiceFilter(
        choices=Document.Status.choices,
        help_text='Фильтр по статусу'
    )

    # Фильтры по датам
    created_after = filters.DateTimeFilter(
        field_name='created_at',
        lookup_expr='gte',
        help_text='Документы созданные после указанной даты'
    )

    created_before = filters.DateTimeFilter(
        field_name='created_at',
        lookup_expr='lte',
        help_text='Документы созданные до указанной даты'
    )

    published_after = filters.DateTimeFilter(
        field_name='published_at',
        lookup_expr='gte',
        help_text='Документы опубликованные после указанной даты'
    )

    published_before = filters.DateTimeFilter(
        field_name='published_at',
        lookup_expr='lte',
        help_text='Документы опубликованные до указанной даты'
    )

    # Фильтры по числовым полям
    min_views = filters.NumberFilter(
        field_name='view_count',
        lookup_expr='gte',
        help_text='Минимальное количество просмотров'
    )

    max_views = filters.NumberFilter(
        field_name='view_count',
        lookup_expr='lte',
        help_text='Максимальное количество просмотров'
    )

    min_size = filters.NumberFilter(
        field_name='file_size',
        lookup_expr='gte',
        help_text='Минимальный размер файла в байтах'
    )

    max_size = filters.NumberFilter(
        field_name='file_size',
        lookup_expr='lte',
        help_text='Максимальный размер файла в байтах'
    )

    # Булевые фильтры
    has_file = filters.BooleanFilter(
        method='filter_has_file',
        help_text='Только документы с прикрепленными файлами'
    )

    # Сортировка
    ordering = filters.OrderingFilter(
        fields=(
            ('created_at', 'created_at'),
            ('updated_at', 'updated_at'),
            ('published_at', 'published_at'),
            ('title', 'title'),
            ('view_count', 'view_count'),
            ('search_rank', 'search_rank'),
        ),
        field_labels={
            'created_at': 'Дата создания',
            'updated_at': 'Дата обновления',
            'published_at': 'Дата публикации',
            'title': 'Заголовок',
            'view_count': 'Количество просмотров',
            'search_rank': 'Поисковый ранг',
        },
        help_text='Сортировка результатов'
    )

    class Meta:
        model = Document
        fields = [
            'title', 'description', 'content', 'author', 'author_username',
            'category', 'category_slug', 'tags', 'tag_names', 'document_type',
            'status', 'created_after', 'created_before', 'published_after',
            'published_before', 'min_views', 'max_views', 'min_size', 'max_size',
            'has_file'
        ]

    def filter_by_tag_names(self, queryset, name, value):
        """
        Фильтрация по названиям тегов.

        Принимает строку с названиями тегов через запятую.
        """
        if not value:
            return queryset

        # Разделяем теги и очищаем от пробелов
        tag_names = [tag.strip() for tag in value.split(',') if tag.strip()]

        if tag_names:
            # Фильтруем документы, которые содержат все указанные теги
            for tag_name in tag_names:
                queryset = queryset.filter(tags__name__iexact=tag_name)

        return queryset.distinct()

    def filter_has_file(self, queryset, name, value):
        """
        Фильтрация по наличию файла.
        """
        if value is True:
            return queryset.exclude(original_file='')
        elif value is False:
            return queryset.filter(original_file='')
        return queryset


class DocumentCategoryFilter(filters.FilterSet):
    """
    Фильтр для категорий документов.
    """

    name = filters.CharFilter(
        lookup_expr='icontains',
        help_text='Поиск по названию категории'
    )

    parent = filters.ModelChoiceFilter(
        queryset=DocumentCategory.objects.all(),
        help_text='Фильтр по родительской категории'
    )

    is_root = filters.BooleanFilter(
        method='filter_is_root',
        help_text='Только корневые категории'
    )

    has_documents = filters.BooleanFilter(
        method='filter_has_documents',
        help_text='Только категории с документами'
    )

    class Meta:
        model = DocumentCategory
        fields = ['name', 'parent', 'is_root', 'has_documents']

    def filter_is_root(self, queryset, name, value):
        """Фильтрация корневых категорий."""
        if value is True:
            return queryset.filter(parent__isnull=True)
        elif value is False:
            return queryset.exclude(parent__isnull=True)
        return queryset

    def filter_has_documents(self, queryset, name, value):
        """Фильтрация категорий с документами."""
        if value is True:
            return queryset.filter(documents__isnull=False).distinct()
        elif value is False:
            return queryset.filter(documents__isnull=True)
        return queryset


class DocumentTagFilter(filters.FilterSet):
    """
    Фильтр для тегов документов.
    """

    name = filters.CharFilter(
        lookup_expr='icontains',
        help_text='Поиск по названию тега'
    )

    has_documents = filters.BooleanFilter(
        method='filter_has_documents',
        help_text='Только теги с документами'
    )

    min_usage = filters.NumberFilter(
        method='filter_min_usage',
        help_text='Минимальное количество использований'
    )

    class Meta:
        model = DocumentTag
        fields = ['name', 'has_documents', 'min_usage']

    def filter_has_documents(self, queryset, name, value):
        """Фильтрация тегов с документами."""
        if value is True:
            return queryset.filter(documents__isnull=False).distinct()
        elif value is False:
            return queryset.filter(documents__isnull=True)
        return queryset

    def filter_min_usage(self, queryset, name, value):
        """Фильтрация по минимальному количеству использований."""
        from django.db.models import Count

        return queryset.annotate(
            usage_count=Count('documents')
        ).filter(usage_count__gte=value)