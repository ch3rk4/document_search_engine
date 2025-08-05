"""
Тесты для приложения search.
"""
import pytest
from datetime import timedelta
from django.urls import reverse
from django.utils import timezone
from rest_framework import status

from src.apps.search.models import SearchQuery, SearchIndex, SearchSuggestion, SearchCache
from src.apps.documents.models import Document
from src.utils.search.algorithms import SearchAlgorithm, TextProcessor


@pytest.mark.django_db
class TestSearchModels:
    """Тесты для моделей поиска."""

    def test_search_query_creation(self, test_user):
        """Тест создания поискового запроса."""
        query = SearchQuery.objects.create(
            query_text='test search',
            normalized_query='test search',
            query_terms=['test', 'search'],
            user=test_user,
            results_count=5,
            execution_time=0.123
        )

        assert query.query_text == 'test search'
        assert query.user == test_user
        assert query.results_count == 5
        assert str(query).startswith('test search')

    def test_add_clicked_result(self, test_user):
        """Тест добавления кликнутого результата."""
        query = SearchQuery.objects.create(
            query_text='test',
            normalized_query='test',
            user=test_user
        )

        query.add_clicked_result(1)
        query.add_clicked_result(2)
        query.add_clicked_result(1)  # Дубликат

        assert len(query.clicked_results) == 2
        assert 1 in query.clicked_results
        assert 2 in query.clicked_results

    def test_popular_queries(self, test_user):
        """Тест получения популярных запросов."""
        # Создаем несколько запросов
        for i in range(5):
            SearchQuery.objects.create(
                query_text='popular query',
                normalized_query='popular query',
                user=test_user,
                results_count=10
            )

        for i in range(2):
            SearchQuery.objects.create(
                query_text='unpopular query',
                normalized_query='unpopular query',
                user=test_user,
                results_count=1
            )

        popular = SearchQuery.get_popular_queries(days=7, limit=5)

        assert len(popular) >= 2
        assert popular[0]['normalized_query'] == 'popular query'
        assert popular[0]['count'] > popular[1]['count']

    def test_search_index_lifecycle(self):
        """Тест жизненного цикла поискового индекса."""
        index = SearchIndex.objects.create(
            index_type=SearchIndex.IndexType.FULL_TEXT,
            status=SearchIndex.Status.PENDING
        )

        assert index.status == SearchIndex.Status.PENDING

        # Отмечаем как завершенный
        index.mark_as_completed()
        assert index.status == SearchIndex.Status.COMPLETED
        assert index.completed_at is not None

        # Создаем новый индекс и отмечаем как проваленный
        failed_index = SearchIndex.objects.create(
            index_type=SearchIndex.IndexType.TRIGRAM,
            status=SearchIndex.Status.BUILDING
        )

        failed_index.mark_as_failed('Test error')
        assert failed_index.status == SearchIndex.Status.FAILED
        assert failed_index.error_message == 'Test error'

    def test_search_suggestion(self):
        """Тест поисковых подсказок."""
        suggestion = SearchSuggestion.objects.create(
            term='python programming',
            normalized_term='python programming',
            frequency=10
        )

        # Увеличиваем частоту
        suggestion.increment_frequency()
        suggestion.refresh_from_db()

        assert suggestion.frequency == 11
        assert suggestion.last_used is not None

    def test_search_suggestion_matching(self):
        """Тест поиска подсказок."""
        # Создаем подсказки
        SearchSuggestion.objects.create(
            term='python',
            normalized_term='python',
            frequency=20
        )
        SearchSuggestion.objects.create(
            term='python django',
            normalized_term='python django',
            frequency=15
        )
        SearchSuggestion.objects.create(
            term='java',
            normalized_term='java',
            frequency=10
        )

        # Ищем подсказки
        suggestions = SearchSuggestion.get_suggestions('pyth', limit=5)

        assert len(suggestions) >= 2
        assert suggestions[0].term == 'python'  # Более популярный

    def test_search_cache(self):
        """Тест кеширования результатов поиска."""
        expires_at = timezone.now() + timedelta(minutes=10)

        cache = SearchCache.objects.create(
            cache_key='test_query_hash',
            query_text='test query',
            results=[{'id': 1, 'title': 'Test'}],
            results_count=1,
            expires_at=expires_at
        )

        assert cache.is_valid()

        # Увеличиваем счетчик попаданий
        cache.increment_hits()
        cache.refresh_from_db()
        assert cache.hit_count == 1

        # Тест истекшего кеша
        expired_cache = SearchCache.objects.create(
            cache_key='expired_query',
            query_text='expired',
            results=[],
            expires_at=timezone.now() - timedelta(minutes=1)
        )

        assert not expired_cache.is_valid()

        # Очистка истекших
        deleted = SearchCache.cleanup_expired()
        assert deleted >= 1


@pytest.mark.django_db
class TestSearchAlgorithms:
    """Тесты для алгоритмов поиска."""

    def test_text_processor(self):
        """Тест обработки текста."""
        processor = TextProcessor()

        # Тест нормализации
        text = "  HELLO   World!  \n\n  Test  "
        normalized = processor.normalize_text(text)
        assert normalized == "hello world! test"

        # Тест токенизации
        tokens = processor.tokenize("Hello, world! Test-case 123.")
        assert 'hello' in tokens
        assert 'world' in tokens
        assert 'test-case' in tokens
        assert '123' in tokens

        # Тест стемминга
        stemmed = processor.stem_word('running')
        assert stemmed == 'run'

        # Тест полной обработки
        result = processor.process_query("Running tests in Python")
        assert 'run' in result['stemmed_tokens']
        assert 'python' in result['stemmed_tokens']
        assert len(result['bigrams']) > 0

    def test_search_algorithm_postgres(self, test_document, test_user):
        """Тест PostgreSQL полнотекстового поиска."""
        # Создаем дополнительные документы
        Document.objects.create(
            title='Python Programming Guide',
            slug='python-guide',
            content='Learn Python programming with this comprehensive guide.',
            author=test_user,
            status=Document.Status.PUBLISHED
        )

        Document.objects.create(
            title='Java Tutorial',
            slug='java-tutorial',
            content='Java programming tutorial for beginners.',
            author=test_user,
            status=Document.Status.PUBLISHED
        )

        # Поиск
        algo = SearchAlgorithm(Document.objects.all())
        results = algo.search('python programming', algorithm='postgres')

        assert results.count() >= 1
        assert results.first().title == 'Python Programming Guide'

    def test_search_algorithm_trigram(self, test_document, test_user):
        """Тест триграммного поиска."""
        # Создаем документ с опечаткой
        Document.objects.create(
            title='Programing in Pyton',  # Опечатки намеренные
            slug='typo-doc',
            content='This document has typos.',
            author=test_user,
            status=Document.Status.PUBLISHED
        )

        # Поиск с правильным написанием
        algo = SearchAlgorithm(Document.objects.all())
        results = algo.search('Programming Python', algorithm='trigram')

        # Должен найти документ с опечатками
        assert results.count() >= 1

    def test_extract_keywords(self):
        """Тест извлечения ключевых слов."""
        algo = SearchAlgorithm(Document.objects.none())

        text = """
        Python is a high-level programming language. 
        Python is widely used for web development, data science, and automation.
        The Python community is very active and helpful.
        """

        keywords = algo.extract_keywords(text, num_keywords=5)

        assert len(keywords) <= 5
        assert any('python' in kw[0] for kw in keywords)
        assert all(isinstance(kw[1], float) for kw in keywords)


@pytest.mark.django_db
@pytest.mark.api
class TestSearchViews:
    """Тесты для API представлений поиска."""

    def test_search_query_list(self, authenticated_client, test_user):
        """Тест получения истории поисков."""
        # Создаем поисковые запросы
        SearchQuery.objects.create(
            query_text='my search',
            normalized_query='my search',
            user=test_user
        )

        url = reverse('search:searchquery-list')
        response = authenticated_client.get(url)

        assert response.status_code == status.HTTP_200_OK
        assert response.data['count'] >= 1

    def test_search_query_click(self, authenticated_client, test_user, test_document):
        """Тест регистрации клика по результату."""
        query = SearchQuery.objects.create(
            query_text='test',
            normalized_query='test',
            user=test_user
        )

        url = reverse('search:searchquery-click', kwargs={'pk': query.id})
        data = {'document_id': test_document.id}

        response = authenticated_client.post(url, data, format='json')

        assert response.status_code == status.HTTP_200_OK

        query.refresh_from_db()
        assert test_document.id in query.clicked_results

    def test_search_suggestions(self, authenticated_client):
        """Тест получения поисковых подсказок."""
        # Создаем подсказки
        SearchSuggestion.objects.create(
            term='django rest framework',
            normalized_term='django rest framework',
            frequency=50
        )

        url = reverse('search:suggestion-list')
        response = authenticated_client.get(url, {'q': 'django'})

        assert response.status_code == status.HTTP_200_OK
        assert len(response.data['results']) >= 1

    def test_search_analytics(self, authenticated_client, test_user):
        """Тест получения аналитики поиска."""
        # Создаем данные для аналитики
        for i in range(10):
            SearchQuery.objects.create(
                query_text=f'query {i % 3}',
                normalized_query=f'query {i % 3}',
                user=test_user,
                results_count=i,
                execution_time=0.1 * i
            )

        url = reverse('search:analytics')
        response = authenticated_client.get(url, {'period': 'week'})

        assert response.status_code == status.HTTP_200_OK
        assert 'total_queries' in response.data
        assert 'top_queries' in response.data
        assert response.data['total_queries'] >= 10

    def test_search_export(self, authenticated_client, test_document):
        """Тест экспорта результатов поиска."""
        url = reverse('search:export')
        data = {
            'query': 'test',
            'format': 'json',
            'fields': ['id', 'title', 'description'],
            'max_results': 10
        }

        response = authenticated_client.post(url, data, format='json')

        assert response.status_code == status.HTTP_200_OK
        assert isinstance(response.data, list)

    def test_bulk_search(self, authenticated_client, test_document):
        """Тест массового поиска."""
        url = reverse('search:bulk-search')
        data = {
            'queries': ['test', 'document', 'content'],
            'algorithm': 'postgres',
            'max_results_per_query': 5
        }

        response = authenticated_client.post(url, data, format='json')

        assert response.status_code == status.HTTP_200_OK
        assert 'test' in response.data
        assert 'document' in response.data
        assert 'content' in response.data

    def test_search_statistics(self, admin_client, test_document):
        """Тест получения статистики поиска."""
        url = reverse('search:statistics')
        response = admin_client.get(url)

        assert response.status_code == status.HTTP_200_OK
        assert 'total_documents' in response.data
        assert 'total_searches' in response.data
        assert 'avg_search_time' in response.data

    def test_search_index_rebuild(self, admin_client):
        """Тест перестроения поискового индекса."""
        url = reverse('search:searchindex-rebuild')
        data = {
            'index_type': 'full_text'
        }

        response = admin_client.post(url, data, format='json')

        assert response.status_code == status.HTTP_201_CREATED
        assert SearchIndex.objects.filter(
            index_type='full_text',
            status=SearchIndex.Status.PENDING
        ).exists()

    def test_search_cache_management(self, admin_client):
        """Тест управления кешем поиска."""
        # Создаем кеш
        SearchCache.objects.create(
            cache_key='test_cache',
            query_text='test',
            results=[],
            expires_at=timezone.now() + timedelta(hours=1)
        )

        # Получаем статистику кеша
        url = reverse('search:searchcache-statistics')
        response = admin_client.get(url)

        assert response.status_code == status.HTTP_200_OK
        assert response.data['total_entries'] >= 1

        # Очищаем кеш
        url = reverse('search:searchcache-clear')
        response = admin_client.post(url, {'clear_all': True}, format='json')

        assert response.status_code == status.HTTP_200_OK
        assert response.data['deleted'] >= 0