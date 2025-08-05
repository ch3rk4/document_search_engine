"""
Представления для приложения documents.

Реализует API эндпоинты для работы с документами,
категориями и тегами.
"""
import os
import csv
import json
from typing import Any, Dict

from django.contrib.auth.models import User
from django.db.models import Q, Count, Avg, F
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django_filters import rest_framework as filters
from rest_framework import viewsets, permissions, status, generics
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.exceptions import PermissionDenied, ValidationError

from src.apps.search.serializers import SearchResultSerializer

from .models import Document, DocumentCategory, DocumentTag, DocumentVersion
from .serializers import (
    DocumentListSerializer, DocumentDetailSerializer,
    DocumentCreateSerializer, DocumentCategorySerializer,
    DocumentTagSerializer, DocumentVersionSerializer,
    DocumentSearchSerializer
)
from .filters import DocumentFilter
from .permissions import IsOwnerOrReadOnly, IsPublishedOrOwner
from utils.pagination import StandardResultsSetPagination


class DocumentCategoryViewSet(viewsets.ModelViewSet):
    """
    ViewSet для управления категориями документов.

    Поддерживает полный CRUD и иерархическую структуру категорий.
    """

    queryset = DocumentCategory.objects.all()
    serializer_class = DocumentCategorySerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]
    lookup_field = 'slug'

    def get_queryset(self):
        """Фильтрация категорий."""
        queryset = super().get_queryset()

        # Фильтр по родительской категории
        parent = self.request.query_params.get('parent')
        if parent:
            if parent == 'null':
                queryset = queryset.filter(parent__isnull=True)
            else:
                queryset = queryset.filter(parent__slug=parent)

        # Только корневые категории для списка
        if self.action == 'list':
            show_all = self.request.query_params.get('show_all', 'false')
            if show_all.lower() != 'true':
                queryset = queryset.filter(parent__isnull=True)

        return queryset.select_related('parent').prefetch_related('children')

    @action(detail=True, methods=['get'])
    def documents(self, request, slug=None):
        """Получить документы в категории."""
        category = self.get_object()

        # Включать документы из подкатегорий?
        include_subcategories = request.query_params.get(
            'include_subcategories', 'false'
        ).lower() == 'true'

        if include_subcategories:
            # Рекурсивно собираем все подкатегории
            categories = self._get_all_subcategories(category)
            documents = Document.objects.filter(
                category__in=categories,
                status=Document.Status.PUBLISHED
            )
        else:
            documents = category.documents.filter(
                status=Document.Status.PUBLISHED
            )

        # Применяем фильтры и пагинацию
        documents = documents.select_related('author', 'category')

        page = self.paginate_queryset(documents)
        if page is not None:
            serializer = DocumentListSerializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = DocumentListSerializer(documents, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['get'])
    def tree(self, request, slug=None):
        """Получить дерево подкатегорий."""
        category = self.get_object()

        def build_tree(cat):
            data = DocumentCategorySerializer(cat).data
            children = []
            for child in cat.children.all():
                children.append(build_tree(child))
            data['children'] = children
            return data

        tree_data = build_tree(category)
        return Response(tree_data)

    def _get_all_subcategories(self, category):
        """Рекурсивно получить все подкатегории."""
        categories = [category]
        for child in category.children.all():
            categories.extend(self._get_all_subcategories(child))
        return categories


class DocumentTagViewSet(viewsets.ModelViewSet):
    """
    ViewSet для управления тегами документов.

    Поддерживает CRUD операции и статистику использования.
    """

    queryset = DocumentTag.objects.all()
    serializer_class = DocumentTagSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]
    lookup_field = 'slug'

    def get_queryset(self):
        """Фильтрация и сортировка тегов."""
        queryset = super().get_queryset()

        # Поиск по имени
        search = self.request.query_params.get('search')
        if search:
            queryset = queryset.filter(name__icontains=search)

        # Сортировка
        ordering = self.request.query_params.get('ordering', 'name')
        if ordering == 'popular':
            queryset = queryset.annotate(
                doc_count=Count('documents')
            ).order_by('-doc_count', 'name')
        else:
            queryset = queryset.order_by(ordering)

        return queryset

    @action(detail=False, methods=['get'])
    def popular(self, request):
        """Получить популярные теги."""
        limit = int(request.query_params.get('limit', 10))

        tags = self.get_queryset().annotate(
            doc_count=Count('documents')
        ).filter(doc_count__gt=0).order_by('-doc_count')[:limit]

        serializer = self.get_serializer(tags, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['get'])
    def documents(self, request, slug=None):
        """Получить документы с данным тегом."""
        tag = self.get_object()
        documents = tag.documents.filter(
            status=Document.Status.PUBLISHED
        ).select_related('author', 'category')

        page = self.paginate_queryset(documents)
        if page is not None:
            serializer = DocumentListSerializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = DocumentListSerializer(documents, many=True)
        return Response(serializer.data)


class DocumentViewSet(viewsets.ModelViewSet):
    """
    ViewSet для управления документами.

    Поддерживает CRUD операции, поиск, версионирование и экспорт.
    """

    queryset = Document.objects.all()
    permission_classes = [IsPublishedOrOwner]
    pagination_class = StandardResultsSetPagination
    filter_backends = [filters.DjangoFilterBackend]
    filterset_class = DocumentFilter
    lookup_field = 'slug'
    parser_classes = [MultiPartParser, FormParser]

    def get_serializer_class(self):
        """Выбор сериализатора в зависимости от действия."""
        if self.action == 'list':
            return DocumentListSerializer
        elif self.action == 'create':
            return DocumentCreateSerializer
        elif self.action in ['retrieve', 'update', 'partial_update']:
            return DocumentDetailSerializer
        elif self.action == 'search':
            return DocumentSearchSerializer
        return DocumentDetailSerializer

    def get_queryset(self):
        """Оптимизированная выборка документов."""
        queryset = super().get_queryset()

        # Оптимизация запросов
        if self.action == 'list':
            queryset = queryset.select_related(
                'author', 'category'
            ).prefetch_related('tags')
        elif self.action == 'retrieve':
            queryset = queryset.select_related(
                'author', 'category'
            ).prefetch_related('tags', 'versions')

        # Фильтрация по статусу для не-владельцев
        user = self.request.user
        if not user.is_authenticated or not user.is_staff:
            # Показываем только опубликованные документы
            # или собственные документы пользователя
            if user.is_authenticated:
                queryset = queryset.filter(
                    Q(status=Document.Status.PUBLISHED) |
                    Q(author=user)
                )
            else:
                queryset = queryset.filter(status=Document.Status.PUBLISHED)

        return queryset

    def perform_create(self, serializer):
        """Сохранение документа с автором."""
        serializer.save(author=self.request.user)

    def retrieve(self, request, *args, **kwargs):
        """Получение документа с увеличением счетчика просмотров."""
        instance = self.get_object()

        # Увеличиваем счетчик просмотров
        instance.increment_view_count()

        serializer = self.get_serializer(instance)
        return Response(serializer.data)

    @action(detail=False, methods=['post'])
    def search(self, request):
        """
        Поиск документов.

        Использует оптимизированные алгоритмы поиска.
        """
        # Валидируем параметры поиска
        serializer = DocumentSearchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        search_params = serializer.validated_data
        query = search_params['q']
        algorithm = search_params.get('algorithm', 'combined')

        # Импортируем алгоритмы поиска
        from src.utils.search.algorithms import SearchAlgorithm
        from src.apps.search.models import SearchQuery

        # Базовая выборка с фильтрами
        queryset = self.get_queryset()

        # Применяем фильтры
        if search_params.get('category'):
            queryset = queryset.filter(category=search_params['category'])

        if search_params.get('tags'):
            queryset = queryset.filter(tags__name__in=search_params['tags'])

        if search_params.get('document_type'):
            queryset = queryset.filter(document_type=search_params['document_type'])

        if search_params.get('author'):
            queryset = queryset.filter(author=search_params['author'])

        if search_params.get('date_from'):
            queryset = queryset.filter(published_at__gte=search_params['date_from'])

        if search_params.get('date_to'):
            queryset = queryset.filter(published_at__lte=search_params['date_to'])

        # Выполняем поиск
        search_algo = SearchAlgorithm(queryset)
        results = search_algo.search(query, algorithm=algorithm)

        # Логируем поисковый запрос
        SearchQuery.objects.create(
            query_text=query,
            normalized_query=query.lower().strip(),
            query_terms=query.lower().split(),
            user=request.user if request.user.is_authenticated else None,
            ip_address=self._get_client_ip(request),
            user_agent=request.META.get('HTTP_USER_AGENT', ''),
            results_count=results.count(),
            search_params=search_params
        )

        # Пагинация результатов
        page = self.paginate_queryset(results)
        if page is not None:
            serializer = SearchResultSerializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = SearchResultSerializer(results, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['get'])
    def versions(self, request, slug=None):
        """Получить историю версий документа."""
        document = self.get_object()

        # Проверяем права доступа
        if document.status != Document.Status.PUBLISHED and document.author != request.user:
            raise PermissionDenied("У вас нет доступа к версиям этого документа")

        versions = document.versions.all().order_by('-version_number')

        page = self.paginate_queryset(versions)
        if page is not None:
            serializer = DocumentVersionSerializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = DocumentVersionSerializer(versions, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['get'])
    def download(self, request, slug=None):
        """Скачать оригинальный файл документа."""
        document = self.get_object()

        if not document.original_file:
            return Response(
                {"error": "Файл не найден"},
                status=status.HTTP_404_NOT_FOUND
            )

        # Открываем файл
        try:
            file_handle = document.original_file.open('rb')
            response = HttpResponse(
                file_handle.read(),
                content_type='application/octet-stream'
            )
            response['Content-Disposition'] = f'attachment; filename="{os.path.basename(document.original_file.name)}"'
            return response
        except Exception as e:
            return Response(
                {"error": f"Ошибка при скачивании файла: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    @action(detail=False, methods=['post'])
    def bulk_upload(self, request):
        """Массовая загрузка документов."""
        if not request.user.is_authenticated:
            raise PermissionDenied("Требуется аутентификация")

        files = request.FILES.getlist('files')
        if not files:
            raise ValidationError("Файлы не предоставлены")

        if len(files) > 10:
            raise ValidationError("Максимум 10 файлов за раз")

        created_documents = []
        errors = []

        for file in files:
            try:
                # Создаем документ для каждого файла
                serializer = DocumentCreateSerializer(
                    data={
                        'title': os.path.splitext(file.name)[0],
                        'original_file': file,
                        'status': Document.Status.DRAFT
                    },
                    context={'request': request}
                )
                serializer.is_valid(raise_exception=True)
                document = serializer.save()
                created_documents.append(document)
            except Exception as e:
                errors.append({
                    'file': file.name,
                    'error': str(e)
                })

        return Response({
            'created': DocumentListSerializer(created_documents, many=True).data,
            'errors': errors
        }, status=status.HTTP_201_CREATED if created_documents else status.HTTP_400_BAD_REQUEST)

    @action(detail=False, methods=['get'])
    def export(self, request):
        """Экспорт документов в различных форматах."""
        # Получаем отфильтрованную выборку
        queryset = self.filter_queryset(self.get_queryset())

        # Ограничиваем количество
        limit = min(int(request.query_params.get('limit', 100)), 1000)
        queryset = queryset[:limit]

        # Определяем формат
        export_format = request.query_params.get('format', 'json')

        if export_format == 'json':
            serializer = DocumentListSerializer(queryset, many=True)
            return JsonResponse(serializer.data, safe=False)

        elif export_format == 'csv':
            response = HttpResponse(content_type='text/csv')
            response['Content-Disposition'] = 'attachment; filename="documents.csv"'

            writer = csv.writer(response)
            writer.writerow([
                'ID', 'Title', 'Description', 'Type', 'Author',
                'Category', 'Tags', 'Created', 'Published'
            ])

            for doc in queryset:
                writer.writerow([
                    doc.id,
                    doc.title,
                    doc.description,
                    doc.get_document_type_display(),
                    doc.author.username,
                    doc.category.name if doc.category else '',
                    ', '.join(tag.name for tag in doc.tags.all()),
                    doc.created_at.strftime('%Y-%m-%d %H:%M'),
                    doc.published_at.strftime('%Y-%m-%d %H:%M') if doc.published_at else ''
                ])

            return response

        else:
            raise ValidationError(f"Неподдерживаемый формат: {export_format}")

    @action(detail=False, methods=['get'])
    def statistics(self, request):
        """Получить статистику документов."""
        # Базовая статистика
        stats = {
            'total_documents': self.get_queryset().count(),
            'published_documents': self.get_queryset().filter(
                status=Document.Status.PUBLISHED
            ).count(),
            'draft_documents': self.get_queryset().filter(
                status=Document.Status.DRAFT
            ).count(),
            'archived_documents': self.get_queryset().filter(
                status=Document.Status.ARCHIVED
            ).count(),
        }

        # Статистика по типам
        type_stats = self.get_queryset().values(
            'document_type'
        ).annotate(count=Count('id'))
        stats['by_type'] = {
            item['document_type']: item['count']
            for item in type_stats
        }

        # Статистика по категориям
        category_stats = self.get_queryset().filter(
            category__isnull=False
        ).values(
            'category__name'
        ).annotate(count=Count('id')).order_by('-count')[:10]
        stats['top_categories'] = list(category_stats)

        # Статистика по авторам
        author_stats = self.get_queryset().values(
            'author__username'
        ).annotate(
            count=Count('id'),
            avg_views=Avg('view_count')
        ).order_by('-count')[:10]
        stats['top_authors'] = list(author_stats)

        # Средние показатели
        avg_stats = self.get_queryset().aggregate(
            avg_views=Avg('view_count'),
            avg_rank=Avg('search_rank')
        )
        stats.update(avg_stats)

        return Response(stats)

    def _get_client_ip(self, request):
        """Получить IP адрес клиента."""
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0]
        else:
            ip = request.META.get('REMOTE_ADDR', '127.0.0.1')
        return ip


class DocumentVersionDetailView(generics.RetrieveAPIView):
    """
    Представление для получения конкретной версии документа.
    """

    queryset = DocumentVersion.objects.all()
    serializer_class = DocumentVersionSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        """Получить версию с проверкой прав доступа."""
        document_slug = self.kwargs.get('document_slug')
        version_number = self.kwargs.get('version_number')

        document = get_object_or_404(Document, slug=document_slug)

        # Проверяем права доступа к документу
        if document.status != Document.Status.PUBLISHED and document.author != self.request.user:
            raise PermissionDenied("У вас нет доступа к версиям этого документа")

        version = get_object_or_404(
            DocumentVersion,
            document=document,
            version_number=version_number
        )

        return version