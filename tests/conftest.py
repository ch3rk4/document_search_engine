"""
Конфигурация pytest и общие фикстуры для тестов.
"""
import pytest
from django.contrib.auth.models import User
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from src.apps.documents.models import Document, DocumentCategory, DocumentTag


@pytest.fixture
def api_client():
    """Фикстура для API клиента."""
    return APIClient()


@pytest.fixture
def test_user(db):
    """Фикстура для создания тестового пользователя."""
    user = User.objects.create_user(
        username='testuser',
        email='test@example.com',
        password='testpass123',
        first_name='Test',
        last_name='User'
    )
    return user


@pytest.fixture
def admin_user(db):
    """Фикстура для создания администратора."""
    user = User.objects.create_superuser(
        username='admin',
        email='admin@example.com',
        password='adminpass123'
    )
    return user


@pytest.fixture
def authenticated_client(api_client, test_user):
    """Фикстура для аутентифицированного API клиента."""
    refresh = RefreshToken.for_user(test_user)
    api_client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')
    api_client.user = test_user
    return api_client


@pytest.fixture
def admin_client(api_client, admin_user):
    """Фикстура для аутентифицированного клиента администратора."""
    refresh = RefreshToken.for_user(admin_user)
    api_client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')
    api_client.user = admin_user
    return api_client


@pytest.fixture
def test_category(db):
    """Фикстура для создания тестовой категории."""
    return DocumentCategory.objects.create(
        name='Test Category',
        slug='test-category',
        description='A test category'
    )


@pytest.fixture
def test_tag(db):
    """Фикстура для создания тестового тега."""
    return DocumentTag.objects.create(
        name='Test Tag',
        slug='test-tag'
    )


@pytest.fixture
def test_document(db, test_user, test_category):
    """Фикстура для создания тестового документа."""
    doc = Document.objects.create(
        title='Test Document',
        slug='test-document',
        description='A test document',
        content='This is the content of the test document.',
        document_type=Document.DocumentType.TEXT,
        status=Document.Status.PUBLISHED,
        author=test_user,
        category=test_category
    )
    return doc


@pytest.fixture
def draft_document(db, test_user):
    """Фикстура для создания черновика документа."""
    return Document.objects.create(
        title='Draft Document',
        slug='draft-document',
        description='A draft document',
        content='This is a draft.',
        document_type=Document.DocumentType.TEXT,
        status=Document.Status.DRAFT,
        author=test_user
    )


@pytest.fixture
def sample_pdf_file():
    """Фикстура для создания тестового PDF файла."""
    from io import BytesIO
    from reportlab.pdfgen import canvas

    buffer = BytesIO()
    p = canvas.Canvas(buffer)
    p.drawString(100, 750, "This is a test PDF document.")
    p.showPage()
    p.save()

    buffer.seek(0)
    return buffer


@pytest.fixture
def sample_text_file():
    """Фикстура для создания тестового текстового файла."""
    from io import BytesIO

    content = b"This is a test text file with some content.\nIt has multiple lines."
    return BytesIO(content)


# Настройки pytest
pytest_plugins = ['pytest_django']


# Маркеры для тестов
def pytest_configure(config):
    """Регистрация кастомных маркеров."""
    config.addinivalue_line(
        "markers", "unit: Unit tests"
    )
    config.addinivalue_line(
        "markers", "integration: Integration tests"
    )
    config.addinivalue_line(
        "markers", "slow: Slow running tests"
    )
    config.addinivalue_line(
        "markers", "api: API endpoint tests"
    )