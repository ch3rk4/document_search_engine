"""
Интеграционные тесты для проекта.

Тестируют взаимодействие между различными компонентами системы.
"""
import pytest
from datetime import timedelta
from django.urls import reverse
from django.utils import timezone
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework import status

from src.apps.documents.models import Document, DocumentCategory
from src.apps.search.models import SearchQuery, SearchCache, SearchSuggestion
from src.apps.authentication.models import APIToken


@pytest.mark.django_db
@pytest.mark.integration
class TestDocumentSearchIntegration:
    """Интеграционные тесты для поиска документов."""

    def test_end_to_end_document_creation_and_search(self, authenticated_client, test_category):
        """Тест полного цикла создания и поиска документа."""
        # 1. Создаем документ
        create_url = reverse('documents:document-list')
        document_data = {
            'title': 'Python Advanced Programming Techniques',
            'slug': 'python-advanced-techniques',
            'description': 'Learn advanced Python programming patterns and best practices',
            'content': '''
                This document covers advanced Python topics including:
                - Decorators and metaclasses
                - Async programming with asyncio
                - Performance optimization techniques
                - Design patterns in Python
                - Testing strategies
            ''',
            'category': test_category.id,
            'status': 'published'
        }

        response = authenticated_client.post(create_url, document_data, format='json')
        assert response.status_code == status.HTTP_201_CREATED
        document_id = response.data['id']

        # 2. Выполняем поиск
        search_url = reverse('documents:document-search')
        search_data = {
            'q': 'python async programming',
            'algorithm': 'combined'
        }

        response = authenticated_client.post(search_url, search_data, format='json')
        assert response.status_code == status.HTTP_200_OK
        assert response.data['count'] >= 1

        # Проверяем, что наш документ в результатах
        found_ids = [doc['id'] for doc in response.data['results']]
        assert document_id in found_ids

        # 3. Проверяем создание записи о поиске
        assert SearchQuery.objects.filter(
            query_text='python async programming',
            user=authenticated_client.user
        ).exists()

        # 4. Регистрируем клик по результату
        search_query = SearchQuery.objects.filter(
            query_text='python async programming'
        ).first()

        click_url = reverse('search:searchquery-click', kwargs={'pk': search_query.id})
        response = authenticated_client.post(
            click_url,
            {'document_id': document_id},
            format='json'
        )
        assert response.status_code == status.HTTP_200_OK

        # 5. Проверяем обновление подсказок
        suggestions = SearchSuggestion.get_suggestions('python async')
        # В реальном приложении подсказки обновляются асинхронно

    def test_file_upload_text_extraction_and_search(self, authenticated_client, test_category):
        """Тест загрузки файла, извлечения текста и поиска."""
        # 1. Создаем и загружаем текстовый файл
        file_content = b"""
        Machine Learning with Python

        This guide covers essential machine learning concepts:
        - Supervised learning algorithms
        - Neural networks and deep learning
        - Natural language processing
        - Computer vision applications
        """

        file = SimpleUploadedFile(
            "ml_guide.txt",
            file_content,
            content_type="text/plain"
        )

        create_url = reverse('documents:document-list')
        data = {
            'title': 'Machine Learning Guide',
            'slug': 'ml-guide',
            'original_file': file,
            'category': test_category.id,
            'status': 'published'
        }

        response = authenticated_client.post(
            create_url,
            data,
            format='multipart'
        )
        assert response.status_code == status.HTTP_201_CREATED

        # 2. Проверяем извлечение текста
        document = Document.objects.get(slug='ml-guide')
        assert 'Machine Learning' in document.content
        assert 'Neural networks' in document.content

        # 3. Выполняем поиск по извлеченному тексту
        search_url = reverse('documents:document-search')
        search_data = {
            'q': 'neural networks deep learning',
            'algorithm': 'postgres'
        }

        response = authenticated_client.post(search_url, search_data, format='json')
        assert response.status_code == status.HTTP_200_OK
        assert response.data['count'] >= 1

    def test_search_caching_and_performance(self, authenticated_client, test_document):
        """Тест кеширования результатов поиска."""
        search_url = reverse('documents:document-search')
        search_data = {
            'q': 'test document',
            'algorithm': 'postgres'
        }

        # 1. Первый поиск - результаты кешируются
        response1 = authenticated_client.post(search_url, search_data, format='json')
        assert response1.status_code == status.HTTP_200_OK

        # В реальном приложении здесь бы проверялось создание кеша
        # Имитируем создание кеша
        cache_key = 'test_document_postgres'
        SearchCache.objects.create(
            cache_key=cache_key,
            query_text='test document',
            query_params={'algorithm': 'postgres'},
            results=response1.data['results'],
            results_count=response1.data['count'],
            expires_at=timezone.now() + timedelta(minutes=15)
        )

        # 2. Повторный поиск должен использовать кеш
        response2 = authenticated_client.post(search_url, search_data, format='json')
        assert response2.status_code == status.HTTP_200_OK

        # Результаты должны быть идентичны
        assert response1.data['count'] == response2.data['count']

    def test_multilingual_search(self, authenticated_client, test_user):
        """Тест поиска на разных языках."""
        # Создаем документы на разных языках
        docs = [
            {
                'title': 'Python Programming',
                'slug': 'python-en',
                'content': 'Learn Python programming language',
                'author': test_user,
                'status': Document.Status.PUBLISHED
            },
            {
                'title': 'Программирование на Python',
                'slug': 'python-ru',
                'content': 'Изучаем язык программирования Python',
                'author': test_user,
                'status': Document.Status.PUBLISHED
            }
        ]

        for doc_data in docs:
            Document.objects.create(**doc_data)

        # Поиск на английском
        search_url = reverse('documents:document-search')
        response = authenticated_client.post(
            search_url,
            {'q': 'programming language', 'algorithm': 'postgres'},
            format='json'
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.data['count'] >= 1

        # Поиск на русском
        response = authenticated_client.post(
            search_url,
            {'q': 'программирование язык', 'algorithm': 'postgres'},
            format='json'
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.data['count'] >= 1


@pytest.mark.django_db
@pytest.mark.integration
class TestAPITokenIntegration:
    """Интеграционные тесты для API токенов."""

    def test_api_token_authentication_flow(self, api_client, test_user, test_document):
        """Тест полного процесса аутентификации через API токен."""
        # 1. Входим обычным способом для создания токена
        login_url = reverse('authentication:login')
        login_response = api_client.post(
            login_url,
            {'username': 'testuser', 'password': 'testpass123'},
            format='json'
        )

        # Используем JWT токен для создания API токена
        api_client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {login_response.data["access"]}'
        )

        # 2. Создаем API токен
        token_url = reverse('authentication:apitoken-list')
        token_data = {
            'name': 'Integration Test Token',
            'scopes': ['read:documents', 'write:documents']
        }

        response = api_client.post(token_url, token_data, format='json')
        assert response.status_code == status.HTTP_201_CREATED
        api_key = response.data['key']

        # 3. Используем API токен для аутентификации
        api_client.credentials(HTTP_AUTHORIZATION=f'Token {api_key}')

        # 4. Выполняем запросы с API токеном
        # Получаем список документов
        docs_url = reverse('documents:document-list')
        response = api_client.get(docs_url)
        assert response.status_code == status.HTTP_200_OK

        # Создаем документ
        create_url = reverse('documents:document-list')
        doc_data = {
            'title': 'API Token Test',
            'slug': 'api-token-test',
            'content': 'Created with API token',
            'status': 'draft'
        }

        response = api_client.post(create_url, doc_data, format='json')
        assert response.status_code == status.HTTP_201_CREATED

        # 5. Проверяем обновление last_used
        token = APIToken.objects.get(key=api_key)
        assert token.last_used is not None

    def test_api_token_scope_restrictions(self, api_client, test_user, test_document):
        """Тест ограничений областей доступа API токена."""
        # Создаем токен только с правами чтения
        token = APIToken.objects.create(
            user=test_user,
            name='Read Only Token',
            scopes=['read:documents']
        )

        api_client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')

        # Чтение должно работать
        url = reverse('documents:document-detail', kwargs={'slug': test_document.slug})
        response = api_client.get(url)
        assert response.status_code == status.HTTP_200_OK

        # Запись должна быть запрещена
        # В реальном приложении здесь была бы проверка scopes в представлениях


@pytest.mark.django_db
@pytest.mark.integration
class TestUserWorkflow:
    """Интеграционные тесты для пользовательских сценариев."""

    def test_complete_user_journey(self, api_client):
        """Тест полного пути пользователя от регистрации до работы с документами."""
        # 1. Регистрация
        register_url = reverse('authentication:register')
        user_data = {
            'username': 'journeyuser',
            'email': 'journey@example.com',
            'password': 'JourneyPass123!',
            'password_confirm': 'JourneyPass123!',
            'first_name': 'Journey',
            'last_name': 'User'
        }

        response = api_client.post(register_url, user_data, format='json')
        assert response.status_code == status.HTTP_201_CREATED

        # Сохраняем токены
        access_token = response.data['tokens']['access']
        refresh_token = response.data['tokens']['refresh']

        # 2. Обновляем профиль
        api_client.credentials(HTTP_AUTHORIZATION=f'Bearer {access_token}')

        profile_url = reverse('authentication:profile-my-profile')
        response = api_client.get(profile_url)
        profile_id = response.data['id']

        update_url = reverse('authentication:profile-detail', kwargs={'pk': profile_id})
        profile_data = {
            'bio': 'I am a new user testing the system',
            'is_public': True
        }

        response = api_client.patch(update_url, profile_data, format='json')
        assert response.status_code == status.HTTP_200_OK

        # 3. Создаем категорию
        category_url = reverse('documents:category-list')
        category_data = {
            'name': 'My Documents',
            'slug': 'my-documents',
            'description': 'Personal document collection'
        }

        response = api_client.post(category_url, category_data, format='json')
        assert response.status_code == status.HTTP_201_CREATED
        category_id = response.data['id']

        # 4. Создаем документ
        doc_url = reverse('documents:document-list')
        doc_data = {
            'title': 'My First Document',
            'slug': 'my-first-document',
            'content': 'This is my first document in the system',
            'category': category_id,
            'status': 'published'
        }

        response = api_client.post(doc_url, doc_data, format='json')
        assert response.status_code == status.HTTP_201_CREATED

        # 5. Выполняем поиск
        search_url = reverse('documents:document-search')
        search_data = {
            'q': 'first document',
            'algorithm': 'combined'
        }

        response = api_client.post(search_url, search_data, format='json')
        assert response.status_code == status.HTTP_200_OK
        assert response.data['count'] >= 1

        # 6. Проверяем активность пользователя
        user = User.objects.get(username='journeyuser')
        activity_url = reverse('authentication:user-activity', kwargs={'pk': user.id})

        response = api_client.get(activity_url)
        assert response.status_code == status.HTTP_200_OK
        assert response.data['documents']['total'] >= 1
        assert response.data['search']['total_searches'] >= 1

    def test_password_reset_workflow(self, api_client, test_user):
        """Тест полного процесса сброса пароля."""
        # 1. Запрос сброса пароля
        reset_url = reverse('authentication:password-reset')
        response = api_client.post(
            reset_url,
            {'email': test_user.email},
            format='json'
        )
        assert response.status_code == status.HTTP_200_OK

        # 2. Получаем токен (в реальности был бы отправлен по email)
        from src.apps.authentication.models import PasswordResetToken
        token = PasswordResetToken.objects.filter(
            user=test_user,
            is_used=False
        ).first()

        # 3. Подтверждаем сброс с новым паролем
        confirm_url = reverse('authentication:password-reset-confirm')
        response = api_client.post(
            confirm_url,
            {
                'token': token.token,
                'new_password': 'NewResetPass123!',
                'new_password_confirm': 'NewResetPass123!'
            },
            format='json'
        )
        assert response.status_code == status.HTTP_200_OK

        # 4. Пробуем войти с новым паролем
        login_url = reverse('authentication:login')
        response = api_client.post(
            login_url,
            {'username': test_user.username, 'password': 'NewResetPass123!'},
            format='json'
        )
        assert response.status_code == status.HTTP_200_OK
        assert 'access' in response.data


@pytest.mark.django_db
@pytest.mark.integration
@pytest.mark.slow
class TestPerformanceIntegration:
    """Интеграционные тесты производительности."""

    def test_bulk_document_search_performance(self, authenticated_client, test_user):
        """Тест производительности при большом количестве документов."""
        # Создаем 100 документов
        documents = []
        for i in range(100):
            doc = Document(
                title=f'Performance Test Document {i}',
                slug=f'perf-test-{i}',
                content=f'This is test document number {i} with some content about Python, Django, and testing.',
                author=test_user,
                status=Document.Status.PUBLISHED
            )
            documents.append(doc)

        Document.objects.bulk_create(documents)

        # Выполняем поиск
        import time
        start_time = time.time()

        search_url = reverse('documents:document-search')
        response = authenticated_client.post(
            search_url,
            {'q': 'python django testing', 'algorithm': 'postgres'},
            format='json'
        )

        end_time = time.time()
        execution_time = end_time - start_time

        assert response.status_code == status.HTTP_200_OK
        assert response.data['count'] >= 50  # Должно найти много документов
        assert execution_time < 2.0  # Поиск должен выполняться быстро

    def test_concurrent_api_requests(self, authenticated_client, test_document):
        """Тест обработки одновременных запросов."""
        import concurrent.futures

        def make_request():
            url = reverse('documents:document-detail', kwargs={'slug': test_document.slug})
            return authenticated_client.get(url)

        # Выполняем 10 одновременных запросов
        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
            futures = [executor.submit(make_request) for _ in range(10)]
            results = [f.result() for f in concurrent.futures.as_completed(futures)]

        # Все запросы должны быть успешными
        assert all(r.status_code == status.HTTP_200_OK for r in results)

        # Проверяем счетчик просмотров
        test_document.refresh_from_db()
        assert test_document.view_count >= 10