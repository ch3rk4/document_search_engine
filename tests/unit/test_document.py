"""
Тесты для приложения documents.
"""
import pytest
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework import status

from src.apps.documents.models import Document, DocumentCategory, DocumentTag, DocumentVersion
from src.apps.documents.serializers import DocumentDetailSerializer, DocumentListSerializer


@pytest.mark.django_db
class TestDocumentModels:
    """Тесты для моделей документов."""

    def test_document_creation(self, test_user):
        """Тест создания документа."""
        document = Document.objects.create(
            title='Test Document',
            slug='test-doc',
            content='Test content',
            author=test_user
        )

        assert document.title == 'Test Document'
        assert document.slug == 'test-doc'
        assert document.author == test_user
        assert document.status == Document.Status.DRAFT
        assert document.search_vector is not None

    def test_document_str_representation(self, test_document):
        """Тест строкового представления документа."""
        assert str(test_document) == 'Test Document'

    def test_document_publish(self, test_document):
        """Тест публикации документа."""
        assert test_document.published_at is None

        test_document.status = Document.Status.PUBLISHED
        test_document.save()

        assert test_document.published_at is not None

    def test_category_hierarchy(self, test_category):
        """Тест иерархии категорий."""
        child_category = DocumentCategory.objects.create(
            name='Child Category',
            slug='child-category',
            parent=test_category
        )

        assert child_category.parent == test_category
        assert child_category.get_full_path() == 'Test Category / Child Category'

    def test_document_version_creation(self, test_document, test_user):
        """Тест создания версии документа."""
        version = DocumentVersion.objects.create(
            document=test_document,
            version_number=2,
            title='Updated Title',
            content='Updated content',
            change_description='Test update',
            created_by=test_user
        )

        assert version.document == test_document
        assert version.version_number == 2
        assert str(version) == 'Test Document - v2'

    def test_increment_view_count(self, test_document):
        """Тест увеличения счетчика просмотров."""
        initial_count = test_document.view_count
        test_document.increment_view_count()

        test_document.refresh_from_db()
        assert test_document.view_count == initial_count + 1


@pytest.mark.django_db
class TestDocumentSerializers:
    """Тесты для сериализаторов документов."""

    def test_document_list_serializer(self, test_document, test_tag):
        """Тест сериализатора списка документов."""
        test_document.tags.add(test_tag)
        serializer = DocumentListSerializer(test_document)
        data = serializer.data

        assert data['title'] == 'Test Document'
        assert data['author_username'] == 'testuser'
        assert data['category_name'] == 'Test Category'
        assert len(data['tags']) == 1
        assert 'content_preview' in data

    def test_document_detail_serializer(self, test_document):
        """Тест детального сериализатора документа."""
        serializer = DocumentDetailSerializer(test_document)
        data = serializer.data

        assert data['title'] == 'Test Document'
        assert data['content'] == 'This is the content of the test document.'
        assert data['author']['username'] == 'testuser'
        assert data['category']['name'] == 'Test Category'

    def test_document_create_validation(self, test_user):
        """Тест валидации при создании документа."""
        data = {
            'title': 'New Document',
            'content': 'Some content'
        }

        serializer = DocumentDetailSerializer(data=data,
                                              context={'request': type('obj', (object,), {'user': test_user})})
        assert serializer.is_valid()

        # Тест без контента и файла
        data = {'title': 'No Content'}
        serializer = DocumentDetailSerializer(data=data,
                                              context={'request': type('obj', (object,), {'user': test_user})})
        assert not serializer.is_valid()


@pytest.mark.django_db
@pytest.mark.api
class TestDocumentViews:
    """Тесты для API представлений документов."""

    def test_list_documents(self, authenticated_client, test_document):
        """Тест получения списка документов."""
        url = reverse('documents:document-list')
        response = authenticated_client.get(url)

        assert response.status_code == status.HTTP_200_OK
        assert response.data['count'] == 1
        assert response.data['results'][0]['title'] == 'Test Document'

    def test_retrieve_document(self, authenticated_client, test_document):
        """Тест получения документа."""
        url = reverse('documents:document-detail', kwargs={'slug': test_document.slug})
        response = authenticated_client.get(url)

        assert response.status_code == status.HTTP_200_OK
        assert response.data['title'] == 'Test Document'

        # Проверяем увеличение счетчика просмотров
        test_document.refresh_from_db()
        assert test_document.view_count == 1

    def test_create_document(self, authenticated_client, test_category):
        """Тест создания документа."""
        url = reverse('documents:document-list')
        data = {
            'title': 'New Document',
            'slug': 'new-document',
            'description': 'A new document',
            'content': 'Content of the new document',
            'category': test_category.id,
            'status': 'draft'
        }

        response = authenticated_client.post(url, data, format='json')

        assert response.status_code == status.HTTP_201_CREATED
        assert Document.objects.filter(slug='new-document').exists()

        document = Document.objects.get(slug='new-document')
        assert document.author == authenticated_client.user

    def test_update_document(self, authenticated_client, test_document):
        """Тест обновления документа."""
        url = reverse('documents:document-detail', kwargs={'slug': test_document.slug})
        data = {
            'title': 'Updated Title',
            'content': 'Updated content'
        }

        response = authenticated_client.patch(url, data, format='json')

        assert response.status_code == status.HTTP_200_OK

        test_document.refresh_from_db()
        assert test_document.title == 'Updated Title'

        # Проверяем создание версии
        assert test_document.versions.count() == 1

    def test_delete_document(self, authenticated_client, test_document):
        """Тест удаления документа."""
        url = reverse('documents:document-detail', kwargs={'slug': test_document.slug})
        response = authenticated_client.delete(url)

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not Document.objects.filter(slug='test-document').exists()

    def test_document_permissions(self, authenticated_client, test_document, test_user):
        """Тест прав доступа к документам."""
        # Создаем документ другого пользователя
        other_user = User.objects.create_user(
            username='otheruser',
            password='otherpass'
        )
        other_document = Document.objects.create(
            title='Other Document',
            slug='other-document',
            content='Other content',
            author=other_user,
            status=Document.Status.DRAFT
        )

        # Пытаемся получить черновик другого пользователя
        url = reverse('documents:document-detail', kwargs={'slug': other_document.slug})
        response = authenticated_client.get(url)

        assert response.status_code == status.HTTP_404_NOT_FOUND

        # Публикуем документ
        other_document.status = Document.Status.PUBLISHED
        other_document.save()

        # Теперь должны иметь доступ
        response = authenticated_client.get(url)
        assert response.status_code == status.HTTP_200_OK

    def test_document_search(self, authenticated_client, test_document):
        """Тест поиска документов."""
        url = reverse('documents:document-search')
        data = {
            'q': 'test',
            'algorithm': 'postgres'
        }

        response = authenticated_client.post(url, data, format='json')

        assert response.status_code == status.HTTP_200_OK
        assert response.data['count'] >= 1

    def test_document_filter(self, authenticated_client, test_document, test_category):
        """Тест фильтрации документов."""
        url = reverse('documents:document-list')

        # Фильтр по категории
        response = authenticated_client.get(url, {'category': test_category.id})
        assert response.status_code == status.HTTP_200_OK
        assert response.data['count'] == 1

        # Фильтр по автору
        response = authenticated_client.get(url, {'author_username': 'testuser'})
        assert response.status_code == status.HTTP_200_OK
        assert response.data['count'] == 1

        # Фильтр по статусу
        response = authenticated_client.get(url, {'status': 'published'})
        assert response.status_code == status.HTTP_200_OK
        assert response.data['count'] == 1

    def test_document_export(self, authenticated_client, test_document):
        """Тест экспорта документов."""
        url = reverse('documents:document-export')

        # Экспорт в JSON
        response = authenticated_client.get(url, {'format': 'json'})
        assert response.status_code == status.HTTP_200_OK
        assert isinstance(response.json(), list)

        # Экспорт в CSV
        response = authenticated_client.get(url, {'format': 'csv'})
        assert response.status_code == status.HTTP_200_OK
        assert response['Content-Type'] == 'text/csv'

    def test_bulk_upload(self, authenticated_client, sample_text_file):
        """Тест массовой загрузки документов."""
        url = reverse('documents:document-bulk-upload')

        file1 = SimpleUploadedFile("test1.txt", b"Content 1", content_type="text/plain")
        file2 = SimpleUploadedFile("test2.txt", b"Content 2", content_type="text/plain")

        data = {
            'files': [file1, file2]
        }

        response = authenticated_client.post(url, data, format='multipart')

        assert response.status_code == status.HTTP_201_CREATED
        assert len(response.data['created']) == 2
        assert Document.objects.filter(title__in=['test1', 'test2']).count() == 2


@pytest.mark.django_db
class TestDocumentCategories:
    """Тесты для категорий документов."""

    def test_category_tree(self, authenticated_client, test_category):
        """Тест получения дерева категорий."""
        # Создаем дочерние категории
        child1 = DocumentCategory.objects.create(
            name='Child 1',
            slug='child-1',
            parent=test_category
        )
        child2 = DocumentCategory.objects.create(
            name='Child 2',
            slug='child-2',
            parent=test_category
        )

        url = reverse('documents:category-tree', kwargs={'slug': test_category.slug})
        response = authenticated_client.get(url)

        assert response.status_code == status.HTTP_200_OK
        assert response.data['name'] == 'Test Category'
        assert len(response.data['children']) == 2

    def test_category_documents(self, authenticated_client, test_category, test_document):
        """Тест получения документов категории."""
        url = reverse('documents:category-documents', kwargs={'slug': test_category.slug})
        response = authenticated_client.get(url)

        assert response.status_code == status.HTTP_200_OK
        assert response.data['count'] == 1
        assert response.data['results'][0]['title'] == 'Test Document'


@pytest.mark.django_db
class TestDocumentTags:
    """Тесты для тегов документов."""

    def test_popular_tags(self, authenticated_client, test_tag, test_document):
        """Тест получения популярных тегов."""
        test_document.tags.add(test_tag)

        url = reverse('documents:tag-popular')
        response = authenticated_client.get(url)

        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) >= 1
        assert response.data[0]['name'] == 'Test Tag'

    def test_tag_documents(self, authenticated_client, test_tag, test_document):
        """Тест получения документов с тегом."""
        test_document.tags.add(test_tag)

        url = reverse('documents:tag-documents', kwargs={'slug': test_tag.slug})
        response = authenticated_client.get(url)

        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 1
        assert response.data[0]['title'] == 'Test Document'