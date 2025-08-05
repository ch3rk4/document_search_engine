"""
Сериализаторы для приложения documents.

Преобразуют модели документов в JSON и обратно,
выполняют валидацию данных и обработку файлов.
"""
import os
import mimetypes
from typing import Dict, Any, Optional

from django.contrib.auth.models import User
from django.db import transaction
from rest_framework import serializers
from rest_framework.exceptions import ValidationError

from .models import Document, DocumentCategory, DocumentTag, DocumentVersion
from utils.text_extraction import TextExtractor


class DocumentTagSerializer(serializers.ModelSerializer):
    """
    Сериализатор для тегов документов.

    Простой сериализатор для CRUD операций с тегами.
    """

    class Meta:
        model = DocumentTag
        fields = ['id', 'name', 'slug', 'created_at']
        read_only_fields = ['id', 'created_at']

    def validate_name(self, value: str) -> str:
        """Валидация имени тега."""
        # Проверяем длину
        if len(value) < 2:
            raise ValidationError("Название тега должно содержать минимум 2 символа")

        # Проверяем на недопустимые символы
        if not value.replace(' ', '').replace('-', '').isalnum():
            raise ValidationError("Название тега может содержать только буквы, цифры, пробелы и дефисы")

        return value


class DocumentCategorySerializer(serializers.ModelSerializer):
    """
    Сериализатор для категорий документов.

    Поддерживает иерархическую структуру категорий.
    """

    children = serializers.SerializerMethodField()
    full_path = serializers.SerializerMethodField()
    document_count = serializers.SerializerMethodField()

    class Meta:
        model = DocumentCategory
        fields = [
            'id', 'name', 'slug', 'description', 'parent',
            'children', 'full_path', 'document_count', 'created_at'
        ]
        read_only_fields = ['id', 'created_at']

    def get_children(self, obj: DocumentCategory) -> list:
        """Получить дочерние категории."""
        # Рекурсивно сериализуем дочерние категории
        children = obj.children.all()
        return DocumentCategorySerializer(children, many=True).data

    def get_full_path(self, obj: DocumentCategory) -> str:
        """Получить полный путь категории."""
        return obj.get_full_path()

    def get_document_count(self, obj: DocumentCategory) -> int:
        """Получить количество документов в категории."""
        # Считаем документы включая дочерние категории
        count = obj.documents.filter(status=Document.Status.PUBLISHED).count()

        # Рекурсивно добавляем документы из дочерних категорий
        for child in obj.children.all():
            count += self.get_document_count(child)

        return count

    def validate(self, attrs: Dict[str, Any]) -> Dict[str, Any]:
        """Валидация данных категории."""
        parent = attrs.get('parent')

        # Проверяем, что категория не является своим же родителем
        if self.instance and parent and parent.id == self.instance.id:
            raise ValidationError("Категория не может быть своим родителем")

        # Проверяем на циклические зависимости
        if self.instance and parent:
            current = parent
            while current:
                if current.id == self.instance.id:
                    raise ValidationError("Обнаружена циклическая зависимость категорий")
                current = current.parent

        return attrs


class DocumentVersionSerializer(serializers.ModelSerializer):
    """
    Сериализатор для версий документов.

    Отслеживает историю изменений документов.
    """

    created_by_username = serializers.CharField(
        source='created_by.username',
        read_only=True
    )

    class Meta:
        model = DocumentVersion
        fields = [
            'id', 'version_number', 'title', 'content',
            'change_description', 'created_by', 'created_by_username',
            'created_at'
        ]
        read_only_fields = ['id', 'version_number', 'created_by', 'created_at']


class DocumentListSerializer(serializers.ModelSerializer):
    """
    Сериализатор для списка документов.

    Оптимизирован для отображения списков с минимальным набором полей.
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
    tags = DocumentTagSerializer(many=True, read_only=True)
    content_preview = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = [
            'id', 'title', 'slug', 'description', 'content_preview',
            'document_type', 'status', 'author', 'author_username',
            'category', 'category_name', 'tags', 'file_size',
            'view_count', 'created_at', 'updated_at', 'published_at'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']

    def get_content_preview(self, obj: Document) -> str:
        """Получить превью контента (первые 200 символов)."""
        if obj.content:
            return obj.content[:200] + '...' if len(obj.content) > 200 else obj.content
        return ''


class DocumentDetailSerializer(serializers.ModelSerializer):
    """
    Детальный сериализатор для документов.

    Включает всю информацию о документе, включая контент и метаданные.
    """

    author = serializers.SerializerMethodField()
    category = DocumentCategorySerializer(read_only=True)
    category_id = serializers.PrimaryKeyRelatedField(
        queryset=DocumentCategory.objects.all(),
        source='category',
        write_only=True,
        required=False,
        allow_null=True
    )
    tags = DocumentTagSerializer(many=True, read_only=True)
    tag_ids = serializers.PrimaryKeyRelatedField(
        queryset=DocumentTag.objects.all(),
        source='tags',
        write_only=True,
        many=True,
        required=False
    )
    versions = DocumentVersionSerializer(many=True, read_only=True)
    file_url = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = [
            'id', 'title', 'slug', 'description', 'content',
            'original_file', 'file_url', 'document_type', 'file_size',
            'file_hash', 'category', 'category_id', 'author', 'tags',
            'tag_ids', 'status', 'view_count', 'search_rank',
            'versions', 'created_at', 'updated_at', 'published_at'
        ]
        read_only_fields = [
            'id', 'file_size', 'file_hash', 'author', 'view_count',
            'search_rank', 'created_at', 'updated_at'
        ]
        extra_kwargs = {
            'original_file': {'write_only': True}
        }

    def get_author(self, obj: Document) -> Dict[str, Any]:
        """Получить информацию об авторе."""
        return {
            'id': obj.author.id,
            'username': obj.author.username,
            'email': obj.author.email if obj.author.profile.show_email else None,
            'full_name': obj.author.get_full_name() or obj.author.username
        }

    def get_file_url(self, obj: Document) -> Optional[str]:
        """Получить URL файла."""
        if obj.original_file:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.original_file.url)
        return None

    def validate_original_file(self, value):
        """Валидация загружаемого файла."""
        if value:
            # Проверяем размер файла (максимум 10 МБ)
            if value.size > 10 * 1024 * 1024:
                raise ValidationError("Размер файла не должен превышать 10 МБ")

            # Проверяем тип файла
            allowed_types = {
                'application/pdf',
                'application/msword',
                'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                'text/plain',
                'text/html',
                'text/markdown'
            }

            file_type = mimetypes.guess_type(value.name)[0]
            if file_type not in allowed_types:
                raise ValidationError(
                    f"Неподдерживаемый тип файла. Разрешены: "
                    f"{', '.join(allowed_types)}"
                )

        return value

    def validate_slug(self, value: str) -> str:
        """Валидация слага."""
        # Проверяем формат слага
        if not value.replace('-', '').replace('_', '').isalnum():
            raise ValidationError(
                "Слаг может содержать только буквы, цифры, дефисы и подчеркивания"
            )

        # Проверяем уникальность (исключая текущий документ при обновлении)
        queryset = Document.objects.filter(slug=value)
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)

        if queryset.exists():
            raise ValidationError("Документ с таким слагом уже существует")

        return value

    @transaction.atomic
    def create(self, validated_data: Dict[str, Any]) -> Document:
        """Создание нового документа."""
        # Извлекаем связанные данные
        tags_data = validated_data.pop('tags', [])

        # Устанавливаем автора из контекста
        validated_data['author'] = self.context['request'].user

        # Обрабатываем загруженный файл
        original_file = validated_data.get('original_file')
        if original_file:
            # Извлекаем текст из файла
            text_extractor = TextExtractor()
            try:
                extracted_text = text_extractor.extract(original_file)
                validated_data['content'] = extracted_text

                # Определяем тип документа по расширению
                file_ext = os.path.splitext(original_file.name)[1].lower()
                type_mapping = {
                    '.pdf': Document.DocumentType.PDF,
                    '.doc': Document.DocumentType.DOCX,
                    '.docx': Document.DocumentType.DOCX,
                    '.txt': Document.DocumentType.TEXT,
                    '.html': Document.DocumentType.HTML,
                    '.md': Document.DocumentType.MARKDOWN
                }
                validated_data['document_type'] = type_mapping.get(
                    file_ext,
                    Document.DocumentType.TEXT
                )
            except Exception as e:
                raise ValidationError(f"Ошибка извлечения текста: {str(e)}")

        # Создаем документ
        document = Document.objects.create(**validated_data)

        # Добавляем теги
        if tags_data:
            document.tags.set(tags_data)

        # Создаем первую версию
        DocumentVersion.objects.create(
            document=document,
            version_number=1,
            title=document.title,
            content=document.content,
            change_description="Первоначальная версия",
            created_by=document.author
        )

        return document

    @transaction.atomic
    def update(self, instance: Document, validated_data: Dict[str, Any]) -> Document:
        """Обновление существующего документа."""
        # Сохраняем текущее состояние для версионирования
        old_title = instance.title
        old_content = instance.content

        # Извлекаем связанные данные
        tags_data = validated_data.pop('tags', None)

        # Обрабатываем новый файл если загружен
        original_file = validated_data.get('original_file')
        if original_file:
            # Удаляем старый файл
            if instance.original_file:
                instance.original_file.delete(save=False)

            # Извлекаем текст из нового файла
            text_extractor = TextExtractor()
            try:
                extracted_text = text_extractor.extract(original_file)
                validated_data['content'] = extracted_text
            except Exception as e:
                raise ValidationError(f"Ошибка извлечения текста: {str(e)}")

        # Обновляем поля документа
        for attr, value in validated_data.items():
            setattr(instance, attr, value)

        instance.save()

        # Обновляем теги если переданы
        if tags_data is not None:
            instance.tags.set(tags_data)

        # Создаем новую версию если изменился контент или заголовок
        if old_title != instance.title or old_content != instance.content:
            # Получаем последний номер версии
            last_version = instance.versions.order_by('-version_number').first()
            new_version_number = (last_version.version_number + 1) if last_version else 1

            DocumentVersion.objects.create(
                document=instance,
                version_number=new_version_number,
                title=instance.title,
                content=instance.content,
                change_description="Обновление документа",
                created_by=self.context['request'].user
            )

        return instance


class DocumentCreateSerializer(serializers.ModelSerializer):
    """
    Сериализатор для создания документов.

    Упрощенная версия с минимальным набором обязательных полей.
    """

    tags = serializers.ListField(
        child=serializers.CharField(),
        required=False,
        help_text="Список названий тегов"
    )

    class Meta:
        model = Document
        fields = [
            'title', 'slug', 'description', 'content',
            'original_file', 'category', 'tags', 'status'
        ]
        extra_kwargs = {
            'slug': {'required': False},
            'status': {'default': Document.Status.DRAFT}
        }

    def validate(self, attrs: Dict[str, Any]) -> Dict[str, Any]:
        """Общая валидация данных."""
        # Генерируем слаг если не указан
        if not attrs.get('slug'):
            from django.utils.text import slugify
            attrs['slug'] = slugify(attrs['title'])

            # Убеждаемся в уникальности слага
            base_slug = attrs['slug']
            counter = 1
            while Document.objects.filter(slug=attrs['slug']).exists():
                attrs['slug'] = f"{base_slug}-{counter}"
                counter += 1

        # Проверяем, что указан либо контент, либо файл
        if not attrs.get('content') and not attrs.get('original_file'):
            raise ValidationError(
                "Необходимо указать либо текстовое содержимое, либо загрузить файл"
            )

        return attrs

    def create(self, validated_data: Dict[str, Any]) -> Document:
        """Создание документа с обработкой тегов."""
        # Извлекаем теги
        tag_names = validated_data.pop('tags', [])

        # Используем детальный сериализатор для создания
        detail_serializer = DocumentDetailSerializer(
            data=validated_data,
            context=self.context
        )
        detail_serializer.is_valid(raise_exception=True)
        document = detail_serializer.save()

        # Создаем или находим теги
        if tag_names:
            tags = []
            for tag_name in tag_names:
                tag, _ = DocumentTag.objects.get_or_create(
                    name=tag_name,
                    defaults={'slug': slugify(tag_name)}
                )
                tags.append(tag)
            document.tags.set(tags)

        return document


class DocumentSearchSerializer(serializers.Serializer):
    """
    Сериализатор для поискового запроса.

    Валидирует параметры поиска.
    """

    q = serializers.CharField(
        required=True,
        min_length=2,
        max_length=500,
        help_text="Поисковый запрос"
    )
    algorithm = serializers.ChoiceField(
        choices=['postgres', 'trigram', 'bm25', 'combined'],
        default='combined',
        help_text="Алгоритм поиска"
    )
    category = serializers.PrimaryKeyRelatedField(
        queryset=DocumentCategory.objects.all(),
        required=False,
        allow_null=True,
        help_text="Фильтр по категории"
    )
    tags = serializers.ListField(
        child=serializers.CharField(),
        required=False,
        help_text="Фильтр по тегам"
    )
    document_type = serializers.ChoiceField(
        choices=Document.DocumentType.choices,
        required=False,
        allow_null=True,
        help_text="Фильтр по типу документа"
    )
    author = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(),
        required=False,
        allow_null=True,
        help_text="Фильтр по автору"
    )
    date_from = serializers.DateField(
        required=False,
        allow_null=True,
        help_text="Начальная дата публикации"
    )
    date_to = serializers.DateField(
        required=False,
        allow_null=True,
        help_text="Конечная дата публикации"
    )
    ordering = serializers.ChoiceField(
        choices=['relevance', '-created_at', 'created_at', '-view_count', 'title'],
        default='relevance',
        help_text="Сортировка результатов"
    )

    def validate_q(self, value: str) -> str:
        """Валидация поискового запроса."""
        # Удаляем лишние пробелы
        value = ' '.join(value.split())

        # Проверяем на слишком короткие слова
        words = value.split()
        if all(len(word) < 2 for word in words):
            raise ValidationError(
                "Поисковый запрос должен содержать хотя бы одно слово "
                "длиной 2 символа или более"
            )

        return value

    def validate(self, attrs: Dict[str, Any]) -> Dict[str, Any]:
        """Общая валидация параметров поиска."""
        date_from = attrs.get('date_from')
        date_to = attrs.get('date_to')

        if date_from and date_to and date_from > date_to:
            raise ValidationError(
                "Начальная дата не может быть позже конечной"
            )

        return attrs