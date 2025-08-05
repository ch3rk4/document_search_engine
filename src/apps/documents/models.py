"""
Модели для приложения documents.

Этот модуль содержит модели для хранения документов и связанных с ними данных.
Мы используем возможности PostgreSQL для полнотекстового поиска.
"""
import hashlib
import os

from django.contrib.auth.models import User
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVectorField
from django.db import models
from django.db.models.signals import post_save, pre_delete
from django.dispatch import receiver
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class DocumentCategory(models.Model):
    """
    Категория документов для организации и фильтрации.

    Категории помогают пользователям быстрее находить нужные документы
    и позволяют применять различные стратегии поиска для разных типов контента.
    """
    name = models.CharField(
        max_length=100,
        unique=True,
        verbose_name=_('Название'),
        help_text=_('Уникальное название категории')
    )
    slug = models.SlugField(
        max_length=100,
        unique=True,
        verbose_name=_('Слаг'),
        help_text=_('URL-совместимое название категории')
    )
    description = models.TextField(
        blank=True,
        verbose_name=_('Описание'),
        help_text=_('Подробное описание категории')
    )
    parent = models.ForeignKey(
        'self',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='children',
        verbose_name=_('Родительская категория'),
        help_text=_('Для создания иерархии категорий')
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_('Дата создания')
    )

    class Meta:
        verbose_name = _('Категория документов')
        verbose_name_plural = _('Категории документов')
        ordering = ['name']
        indexes = [
            models.Index(fields=['slug']),
        ]

    def __str__(self) -> str:
        return self.name

    def get_full_path(self) -> str:
        """Получить полный путь категории включая родителей."""
        if self.parent:
            return f"{self.parent.get_full_path()} / {self.name}"
        return self.name


class Document(models.Model):
    """
    Основная модель документа.

    Эта модель хранит метаданные документа и его содержимое для поиска.
    Мы используем PostgreSQL SearchVectorField для эффективного полнотекстового поиска.
    """

    # Статусы документа определяют его видимость и доступность
    class Status(models.TextChoices):
        DRAFT = 'draft', _('Черновик')
        PUBLISHED = 'published', _('Опубликован')
        ARCHIVED = 'archived', _('В архиве')

    # Типы документов для различной обработки контента
    class DocumentType(models.TextChoices):
        TEXT = 'text', _('Текстовый документ')
        PDF = 'pdf', _('PDF документ')
        DOCX = 'docx', _('Word документ')
        HTML = 'html', _('HTML документ')
        MARKDOWN = 'markdown', _('Markdown документ')

    # Основные поля документа
    title = models.CharField(
        max_length=255,
        verbose_name=_('Заголовок'),
        help_text=_('Название документа для отображения')
    )
    slug = models.SlugField(
        max_length=255,
        unique=True,
        verbose_name=_('Слаг'),
        help_text=_('URL-совместимое название документа')
    )
    description = models.TextField(
        blank=True,
        verbose_name=_('Описание'),
        help_text=_('Краткое описание содержимого документа')
    )

    # Контент документа
    content = models.TextField(
        verbose_name=_('Содержимое'),
        help_text=_('Текстовое содержимое документа для поиска')
    )
    original_file = models.FileField(
        upload_to='documents/%Y/%m/%d/',
        null=True,
        blank=True,
        verbose_name=_('Исходный файл'),
        help_text=_('Загруженный файл документа')
    )

    # Метаданные
    document_type = models.CharField(
        max_length=20,
        choices=DocumentType.choices,
        default=DocumentType.TEXT,
        verbose_name=_('Тип документа')
    )
    file_size = models.PositiveIntegerField(
        default=0,
        verbose_name=_('Размер файла'),
        help_text=_('Размер файла в байтах')
    )
    file_hash = models.CharField(
        max_length=64,
        blank=True,
        verbose_name=_('Хеш файла'),
        help_text=_('SHA256 хеш для проверки целостности')
    )

    # Связи
    category = models.ForeignKey(
        DocumentCategory,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='documents',
        verbose_name=_('Категория')
    )
    author = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='documents',
        verbose_name=_('Автор')
    )
    tags = models.ManyToManyField(
        'DocumentTag',
        blank=True,
        related_name='documents',
        verbose_name=_('Теги')
    )

    # Статус и временные метки
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
        verbose_name=_('Статус')
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_('Дата создания')
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name=_('Дата обновления')
    )
    published_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_('Дата публикации')
    )

    # Поисковые поля
    # SearchVectorField автоматически обновляется при сохранении
    search_vector = SearchVectorField(
        null=True,
        verbose_name=_('Поисковый вектор'),
        help_text=_('Предвычисленный вектор для полнотекстового поиска')
    )

    # Статистика
    view_count = models.PositiveIntegerField(
        default=0,
        verbose_name=_('Количество просмотров')
    )
    search_rank = models.FloatField(
        default=0.0,
        verbose_name=_('Ранг в поиске'),
        help_text=_('Вес документа для ранжирования результатов')
    )

    class Meta:
        verbose_name = _('Документ')
        verbose_name_plural = _('Документы')
        ordering = ['-created_at']
        indexes = [
            # GIN индекс для быстрого полнотекстового поиска
            GinIndex(fields=['search_vector']),
            models.Index(fields=['status', '-created_at']),
            models.Index(fields=['author', 'status']),
            models.Index(fields=['category', 'status']),
            models.Index(fields=['slug']),
            models.Index(fields=['-search_rank']),
        ]

    def __str__(self) -> str:
        return self.title

    def save(self, *args, **kwargs) -> None:
        """
        Переопределяем метод save для автоматического обновления метаданных.
        """
        # Устанавливаем дату публикации при первой публикации
        if self.status == self.Status.PUBLISHED and not self.published_at:
            self.published_at = timezone.now()

        # Вычисляем хеш файла если есть файл
        if self.original_file and not self.file_hash:
            self.file_hash = self._calculate_file_hash()
            self.file_size = self.original_file.size

        super().save(*args, **kwargs)

    def _calculate_file_hash(self) -> str:
        """Вычислить SHA256 хеш файла."""
        sha256_hash = hashlib.sha256()
        # Читаем файл блоками для экономии памяти
        for chunk in self.original_file.chunks():
            sha256_hash.update(chunk)
        return sha256_hash.hexdigest()

    def get_absolute_url(self) -> str:
        """Получить абсолютный URL документа."""
        from django.urls import reverse
        return reverse('documents:detail', kwargs={'slug': self.slug})

    def increment_view_count(self) -> None:
        """Увеличить счетчик просмотров."""
        # Используем F объект для атомарного обновления
        from django.db.models import F
        Document.objects.filter(pk=self.pk).update(
            view_count=F('view_count') + 1
        )


class DocumentTag(models.Model):
    """
    Теги для документов.

    Теги помогают в категоризации и поиске документов.
    Мы используем их для улучшения релевантности поиска.
    """
    name = models.CharField(
        max_length=50,
        unique=True,
        verbose_name=_('Название')
    )
    slug = models.SlugField(
        max_length=50,
        unique=True,
        verbose_name=_('Слаг')
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_('Дата создания')
    )

    class Meta:
        verbose_name = _('Тег')
        verbose_name_plural = _('Теги')
        ordering = ['name']

    def __str__(self) -> str:
        return self.name


class DocumentVersion(models.Model):
    """
    Версионирование документов.

    Сохраняет историю изменений документа для отслеживания
    и возможности восстановления предыдущих версий.
    """
    document = models.ForeignKey(
        Document,
        on_delete=models.CASCADE,
        related_name='versions',
        verbose_name=_('Документ')
    )
    version_number = models.PositiveIntegerField(
        verbose_name=_('Номер версии')
    )
    title = models.CharField(
        max_length=255,
        verbose_name=_('Заголовок')
    )
    content = models.TextField(
        verbose_name=_('Содержимое')
    )
    change_description = models.TextField(
        blank=True,
        verbose_name=_('Описание изменений')
    )
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        verbose_name=_('Создан пользователем')
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_('Дата создания')
    )

    class Meta:
        verbose_name = _('Версия документа')
        verbose_name_plural = _('Версии документов')
        ordering = ['document', '-version_number']
        unique_together = [['document', 'version_number']]

    def __str__(self) -> str:
        return f"{self.document.title} - v{self.version_number}"


# Сигналы для автоматического обновления поискового вектора
@receiver(post_save, sender=Document)
def update_search_vector(sender, instance: Document, **kwargs) -> None:
    """
    Обновляет поисковый вектор документа после сохранения.

    Мы используем PostgreSQL полнотекстовый поиск для эффективного
    поиска по содержимому документов.
    """
    from django.contrib.postgres.search import SearchVector
    from django.db import connection

    # Обновляем search_vector используя сырой SQL для лучшей производительности
    # Мы взвешиваем разные части документа для улучшения релевантности
    with connection.cursor() as cursor:
        cursor.execute("""
            UPDATE documents_document 
            SET search_vector = 
                setweight(to_tsvector('russian', COALESCE(title, '')), 'A') ||
                setweight(to_tsvector('russian', COALESCE(description, '')), 'B') ||
                setweight(to_tsvector('russian', COALESCE(content, '')), 'C')
            WHERE id = %s
        """, [instance.id])


@receiver(pre_delete, sender=Document)
def delete_document_file(sender, instance: Document, **kwargs) -> None:
    """
    Удаляет связанный файл при удалении документа.
    """
    if instance.original_file:
        if os.path.isfile(instance.original_file.path):
            os.remove(instance.original_file.path)