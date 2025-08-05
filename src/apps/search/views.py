"""
Представления для приложения search.

Реализует расширенный поиск, аналитику и управление
поисковыми индексами.
"""
from datetime import datetime, timedelta
from typing import Dict, Any, List

from django.db.models import Count, Avg
from django.utils import timezone
from django.views.decorators.cache import cache_page
from rest_framework import viewsets, permissions, status, views
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError

from .models import SearchQuery as SearchQueryModel, SearchIndex, SearchSuggestion, SearchCache
from .serializers import (
    SearchQuerySerializer, SearchIndexSerializer,
    SearchSuggestionSerializer, SearchCacheSerializer,
    SearchAnalyticsSerializer, SearchExportSerializer,
    BulkSearchSerializer
)
from src.apps.documents.models import Document
from src.apps.search.serializers import SearchResultSerializer
from utils.search.algorithms import SearchAlgorithm, SearchOptimizer, TextProcessor
from utils.tasks import rebuild_search_index


class SearchQueryViewSet(viewsets.ReadOnlyModelViewSet):
    """
    ViewSet для просмотра истории поисковых запросов.

    Доступен только для аутентифицированных пользователей.
    """

    queryset = SearchQueryModel.objects.all()
    serializer_class = SearchQuerySerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        """Фильтрация запросов по пользователю."""
        queryset = super().get_queryset()

        # Обычные пользователи видят только свои запросы
        if not self.request.user.is_staff:
            queryset = queryset.filter(user=self.request.user)

        # Фильтры
        date_from = self.request.query_params.get('date_from')
        if date_from:
            queryset = queryset.filter(created_at__gte=date_from)

        date_to = self.request.query_params.get('date_to')
        if date_to:
            queryset = queryset.filter(created_at__lte=date_to)

        # Поиск по тексту запроса
        search = self.request.query_params.get('search')
        if search:
            queryset = queryset.filter(query_text__icontains=search)

        # Фильтр по количеству результатов
        has_results = self.request.query_params.get('has_results')
        if has_results is not None:
            if has_results.lower() == 'true':
                queryset = queryset.filter(results_count__gt=0)
            else:
                queryset = queryset.filter(results_count=0)

        return queryset.select_related('user').order_by('-created_at')

    @action(detail=True, methods=['post'])
    def click(self, request, pk=None):
        """Зарегистрировать клик по результату поиска."""
        search_query = self.get_object()
        document_id = request.data.get('document_id')

        if not document_id:
            raise ValidationError("document_id обязателен")

        # Проверяем существование документа
        if not Document.objects.filter(id=document_id).exists():
            raise ValidationError("Документ не найден")

        # Добавляем клик
        search_query.add_clicked_result(document_id)

        return Response({'status': 'success'})

    @action(detail=False, methods=['get'])
    def popular(self, request):
        """Получить популярные поисковые запросы."""
        days = int(request.query_params.get('days', 7))
        limit = int(request.query_params.get('limit', 10))

        popular = SearchQueryModel.get_popular_queries(days=days, limit=limit)

        return Response(popular)


class SearchIndexViewSet(viewsets.ModelViewSet):
    """
    ViewSet для управления поисковыми индексами.

    Доступен только администраторам.
    """

    queryset = SearchIndex.objects.all()
    serializer_class = SearchIndexSerializer
    permission_classes = [permissions.IsAdminUser]

    def get_queryset(self):
        """Фильтрация индексов."""
        queryset = super().get_queryset()

        # Фильтр по типу
        index_type = self.request.query_params.get('type')
        if index_type:
            queryset = queryset.filter(index_type=index_type)

        # Фильтр по статусу
        status = self.request.query_params.get('status')
        if status:
            queryset = queryset.filter(status=status)

        return queryset.order_by('-created_at')

    @action(detail=False, methods=['post'])
    def rebuild(self, request):
        """Запустить перестроение индекса."""
        index_type = request.data.get('index_type', SearchIndex.IndexType.FULL_TEXT)

        # Проверяем, что нет активного построения
        active_index = SearchIndex.objects.filter(
            index_type=index_type,
            status__in=[SearchIndex.Status.PENDING, SearchIndex.Status.BUILDING]
        ).exists()

        if active_index:
            raise ValidationError(
                f"Индекс типа {index_type} уже строится"
            )

        # Создаем новый индекс
        index = SearchIndex.objects.create(
            index_type=index_type,
            status=SearchIndex.Status.PENDING
        )

        # Запускаем асинхронную задачу
        rebuild_search_index.delay(index.id)

        serializer = self.get_serializer(index)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        """Отменить построение индекса."""
        index = self.get_object()

        if index.status not in [SearchIndex.Status.PENDING, SearchIndex.Status.BUILDING]:
            raise ValidationError("Можно отменить только активное построение")

        index.mark_as_failed("Отменено пользователем")

        serializer = self.get_serializer(index)
        return Response(serializer.data)


class SearchSuggestionViewSet(viewsets.ModelViewSet):
    """
    ViewSet для управления поисковыми подсказками.

    Автодополнение и исправление опечаток.
    """

    queryset = SearchSuggestion.objects.filter(is_active=True)
    serializer_class = SearchSuggestionSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]

    def get_queryset(self):
        """Фильтрация и поиск подсказок."""
        queryset = super().get_queryset()

        # Поиск по префиксу
        prefix = self.request.query_params.get('q', '').lower().strip()
        if prefix and len(prefix) >= 2:
            queryset = SearchSuggestion.get_suggestions(prefix, limit=10)
            # Преобразуем список в QuerySet для совместимости
            suggestion_ids = [s.id for s in queryset]
            queryset = SearchSuggestion.objects.filter(id__in=suggestion_ids)

        return queryset

    @action(detail=False, methods=['post'])
    def train(self, request):
        """Обучить систему подсказок на основе успешных поисков."""
        if not request.user.is_staff:
            raise permissions.PermissionDenied(
                "Только администраторы могут обучать систему"
            )

        # Получаем успешные поисковые запросы за последний месяц
        since = timezone.now() - timedelta(days=30)
        successful_queries = SearchQueryModel.objects.filter(
            created_at__gte=since,
            results_count__gt=0
        ).values('normalized_query').annotate(
            frequency=Count('id')
        ).filter(frequency__gte=3)  # Минимум 3 использования

        created_count = 0
        updated_count = 0

        for query_data in successful_queries:
            term = query_data['normalized_query']
            frequency = query_data['frequency']

            suggestion, created = SearchSuggestion.objects.get_or_create(
                normalized_term=term,
                defaults={
                    'term': term,
                    'frequency': frequency
                }
            )

            if created:
                created_count += 1
            else:
                # Обновляем частоту
                suggestion.frequency = frequency
                suggestion.save()
                updated_count += 1

        return Response({
            'created': created_count,
            'updated': updated_count
        })


class SearchCacheViewSet(viewsets.ReadOnlyModelViewSet):
    """
    ViewSet для просмотра кеша поисковых результатов.

    Только для администраторов.
    """

    queryset = SearchCache.objects.all()
    serializer_class = SearchCacheSerializer
    permission_classes = [permissions.IsAdminUser]

    def get_queryset(self):
        """Фильтрация кеша."""
        queryset = super().get_queryset()

        # Только валидные записи
        show_all = self.request.query_params.get('show_all', 'false')
        if show_all.lower() != 'true':
            queryset = queryset.filter(expires_at__gt=timezone.now())

        return queryset.order_by('-hit_count', '-created_at')

    @action(detail=False, methods=['post'])
    def clear(self, request):
        """Очистить кеш."""
        # Очищаем весь кеш или только истекшие записи
        clear_all = request.data.get('clear_all', False)

        if clear_all:
            deleted_count = SearchCache.objects.all().delete()[0]
        else:
            deleted_count = SearchCache.cleanup_expired()

        return Response({
            'deleted': deleted_count
        })

    @action(detail=False, methods=['get'])
    def statistics(self, request):
        """Получить статистику кеша."""
        total_entries = SearchCache.objects.count()
        valid_entries = SearchCache.objects.filter(
            expires_at__gt=timezone.now()
        ).count()

        # Считаем эффективность
        total_hits = SearchCache.objects.aggregate(
            total=Count('hit_count')
        )['total'] or 0

        # Средний hit rate
        avg_hit_rate = SearchCache.objects.aggregate(
            avg=Avg('hit_count')
        )['avg'] or 0

        # Топ кешированных запросов
        top_cached = SearchCache.objects.filter(
            expires_at__gt=timezone.now()
        ).order_by('-hit_count')[:10].values(
            'query_text', 'hit_count', 'results_count'
        )

        return Response({
            'total_entries': total_entries,
            'valid_entries': valid_entries,
            'expired_entries': total_entries - valid_entries,
            'total_hits': total_hits,
            'average_hit_rate': avg_hit_rate,
            'top_cached_queries': list(top_cached)
        })


class SearchAnalyticsView(views.APIView):
    """
    Представление для аналитики поиска.

    Предоставляет агрегированные данные о поисковой активности.
    """

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        """Получить аналитику за период."""
        serializer = SearchAnalyticsSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)

        period = serializer.validated_data['period']

        # Определяем временной диапазон
        now = timezone.now()
        if period == 'day':
            since = now - timedelta(days=1)
        elif period == 'week':
            since = now - timedelta(weeks=1)
        elif period == 'month':
            since = now - timedelta(days=30)
        else:  # year
            since = now - timedelta(days=365)

        # Базовая выборка
        queries = SearchQueryModel.objects.filter(created_at__gte=since)

        # Если не администратор, показываем только свои запросы
        if not request.user.is_staff:
            queries = queries.filter(user=request.user)

        # Общая статистика
        total_queries = queries.count()
        unique_queries = queries.values('normalized_query').distinct().count()

        avg_stats = queries.aggregate(
            avg_execution_time=Avg('execution_time'),
            avg_results_count=Avg('results_count')
        )

        # Популярные запросы
        top_queries = queries.values(
            'normalized_query'
        ).annotate(
            count=Count('id'),
            avg_results=Avg('results_count')
        ).order_by('-count')[:10]

        # Запросы без результатов
        no_results = queries.filter(
            results_count=0
        ).values(
            'normalized_query'
        ).annotate(
            count=Count('id')
        ).order_by('-count')[:10]

        # Производительность кеша
        cache_stats = self._calculate_cache_performance(since)

        # Покрытие индексов
        index_coverage = self._calculate_index_coverage()

        # Тренды по дням
        query_trends = self._calculate_trends(queries, period)

        response_data = {
            'period': period,
            'total_queries': total_queries,
            'unique_queries': unique_queries,
            'avg_execution_time': avg_stats['avg_execution_time'],
            'avg_results_count': avg_stats['avg_results_count'],
            'top_queries': list(top_queries),
            'no_results_queries': list(no_results),
            'cache_hit_rate': cache_stats['hit_rate'],
            'index_coverage': index_coverage,
            'query_trends': query_trends
        }

        return Response(response_data)

    def _calculate_cache_performance(self, since: datetime) -> Dict[str, Any]:
        """Рассчитать производительность кеша."""
        # Считаем попадания в кеш
        total_searches = SearchQueryModel.objects.filter(
            created_at__gte=since
        ).count()

        # Примерная оценка попаданий в кеш
        # В реальности это должно логироваться отдельно
        cache_hits = SearchCache.objects.filter(
            created_at__gte=since
        ).aggregate(
            total_hits=Count('hit_count')
        )['total_hits'] or 0

        hit_rate = (cache_hits / total_searches * 100) if total_searches > 0 else 0

        return {
            'hit_rate': hit_rate,
            'total_hits': cache_hits,
            'total_searches': total_searches
        }

    def _calculate_index_coverage(self) -> Dict[str, float]:
        """Рассчитать покрытие индексами."""
        total_documents = Document.objects.count()

        coverage = {}
        for index_type in SearchIndex.IndexType.choices:
            # Получаем последний завершенный индекс
            latest_index = SearchIndex.objects.filter(
                index_type=index_type[0],
                status=SearchIndex.Status.COMPLETED
            ).order_by('-completed_at').first()

            if latest_index:
                coverage[index_type[1]] = (
                        latest_index.documents_count / total_documents * 100
                ) if total_documents > 0 else 0
            else:
                coverage[index_type[1]] = 0

        return coverage

    def _calculate_trends(self, queries, period: str) -> List[Dict[str, Any]]:
        """Рассчитать тренды запросов."""
        from django.db.models import Count
        from django.db.models.functions import TruncDate, TruncHour

        # Выбираем функцию группировки в зависимости от периода
        if period == 'day':
            trunc_func = TruncHour
        else:
            trunc_func = TruncDate

        trends = queries.annotate(
            period=trunc_func('created_at')
        ).values('period').annotate(
            count=Count('id'),
            unique_queries=Count('normalized_query', distinct=True),
            avg_results=Avg('results_count')
        ).order_by('period')

        return list(trends)


class SearchExportView(views.APIView):
    """
    Представление для экспорта результатов поиска.
    """

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        """Экспортировать результаты поиска."""
        # Валидация параметров
        export_serializer = SearchExportSerializer(data=request.data)
        export_serializer.is_valid(raise_exception=True)

        params = export_serializer.validated_data

        # Получаем поисковый запрос
        query = request.data.get('query', '')
        if not query:
            raise ValidationError("Поисковый запрос обязателен")

        # Выполняем поиск
        search_algo = SearchAlgorithm(Document.objects.all())
        results = search_algo.search(query, limit=params['max_results'])

        # Выбираем поля для экспорта
        fields = params['fields']
        include_content = params['include_content']

        # Формируем данные для экспорта
        export_data = []
        for doc in results:
            item = {}
            for field in fields:
                if field == 'tags':
                    item[field] = ', '.join(tag.name for tag in doc.tags.all())
                elif field == 'author':
                    item[field] = doc.author.username
                elif field == 'category':
                    item[field] = doc.category.name if doc.category else ''
                elif field == 'content' and not include_content:
                    # Сокращаем контент если не запрошен полный
                    item[field] = doc.content[:500] + '...' if len(doc.content) > 500 else doc.content
                else:
                    item[field] = getattr(doc, field, '')

            export_data.append(item)

        # Экспортируем в нужном формате
        format_type = params['format']

        if format_type == 'json':
            return Response(export_data)

        elif format_type == 'csv':
            import csv
            from django.http import HttpResponse

            response = HttpResponse(content_type='text/csv')
            response['Content-Disposition'] = 'attachment; filename="search_results.csv"'

            if export_data:
                writer = csv.DictWriter(response, fieldnames=fields)
                writer.writeheader()
                writer.writerows(export_data)

            return response

        elif format_type == 'xlsx':
            import pandas as pd
            from django.http import HttpResponse

            df = pd.DataFrame(export_data)

            response = HttpResponse(
                content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            )
            response['Content-Disposition'] = 'attachment; filename="search_results.xlsx"'

            df.to_excel(response, index=False)

            return response


class BulkSearchView(views.APIView):
    """
    Представление для массового поиска.
    """

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        """Выполнить несколько поисков одновременно."""
        serializer = BulkSearchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        queries = serializer.validated_data['queries']
        algorithm = serializer.validated_data['algorithm']
        max_results = serializer.validated_data['max_results_per_query']

        # Выполняем поиски
        search_algo = SearchAlgorithm(Document.objects.all())
        results = {}

        for query in queries:
            search_results = search_algo.search(
                query,
                algorithm=algorithm,
                limit=max_results
            )

            # Сериализуем результаты
            serialized_results = SearchResultSerializer(
                search_results,
                many=True
            ).data

            results[query] = {
                'count': len(serialized_results),
                'results': serialized_results
            }

        return Response(results)


class SearchStatisticsView(views.APIView):
    """
    Представление для общей статистики системы поиска.
    """

    permission_classes = [permissions.IsAdminUser]

    @cache_page(60 * 5)  # Кешируем на 5 минут
    def get(self, request):
        """Получить общую статистику."""
        # Документы
        total_documents = Document.objects.count()
        indexed_documents = Document.objects.exclude(
            search_vector__isnull=True
        ).count()

        # Поиски
        total_searches = SearchQueryModel.objects.count()
        unique_users = SearchQueryModel.objects.filter(
            user__isnull=False
        ).values('user').distinct().count()

        # Производительность
        avg_search_time = SearchQueryModel.objects.aggregate(
            avg=Avg('execution_time')
        )['avg'] or 0

        # Кеш
        cache_size = SearchCache.objects.count()
        cache_stats = self._get_cache_statistics()

        # Индексы
        index_status = self._get_index_status()
        last_index_update = SearchIndex.objects.filter(
            status=SearchIndex.Status.COMPLETED
        ).order_by('-completed_at').values_list(
            'completed_at', flat=True
        ).first()

        # Активность
        now = timezone.now()
        searches_today = SearchQueryModel.objects.filter(
            created_at__date=now.date()
        ).count()

        searches_this_week = SearchQueryModel.objects.filter(
            created_at__gte=now - timedelta(days=7)
        ).count()

        searches_this_month = SearchQueryModel.objects.filter(
            created_at__gte=now - timedelta(days=30)
        ).count()

        # Популярность
        most_searched_terms = SearchQueryModel.objects.filter(
            created_at__gte=now - timedelta(days=30)
        ).values('normalized_query').annotate(
            count=Count('id')
        ).order_by('-count')[:10]

        most_viewed_documents = Document.objects.filter(
            view_count__gt=0
        ).order_by('-view_count')[:10].values(
            'id', 'title', 'view_count'
        )

        response_data = {
            'total_documents': total_documents,
            'indexed_documents': indexed_documents,
            'total_searches': total_searches,
            'unique_users': unique_users,
            'avg_search_time': avg_search_time,
            'cache_size': cache_size,
            'cache_hit_ratio': cache_stats['hit_ratio'],
            'index_status': index_status,
            'last_index_update': last_index_update,
            'searches_today': searches_today,
            'searches_this_week': searches_this_week,
            'searches_this_month': searches_this_month,
            'most_searched_terms': list(most_searched_terms),
            'most_viewed_documents': list(most_viewed_documents)
        }

        return Response(response_data)

    def _get_cache_statistics(self) -> Dict[str, float]:
        """Получить статистику кеша."""
        total_hits = SearchCache.objects.aggregate(
            total=Count('hit_count')
        )['total'] or 0

        # Примерная оценка общего количества запросов
        total_queries = SearchQueryModel.objects.count()

        hit_ratio = (total_hits / total_queries * 100) if total_queries > 0 else 0

        return {
            'hit_ratio': hit_ratio,
            'total_hits': total_hits
        }

    def _get_index_status(self) -> Dict[str, Dict[str, Any]]:
        """Получить статус всех индексов."""
        status_dict = {}

        for index_type in SearchIndex.IndexType.choices:
            latest = SearchIndex.objects.filter(
                index_type=index_type[0]
            ).order_by('-created_at').first()

            if latest:
                status_dict[index_type[1]] = {
                    'status': latest.get_status_display(),
                    'documents_count': latest.documents_count,
                    'updated_at': latest.updated_at,
                    'size': latest.index_size
                }
            else:
                status_dict[index_type[1]] = {
                    'status': 'Не создан',
                    'documents_count': 0,
                    'updated_at': None,
                    'size': 0
                }

        return status_dict