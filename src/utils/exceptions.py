"""
Обработчики исключений и кастомные исключения.

Обеспечивают единообразную обработку ошибок в API.
"""

import logging
from typing import Any, Dict, Optional

from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404

from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)


def custom_exception_handler(exc: Exception, context: Dict[str, Any]) -> Optional[Response]:
    """
    Кастомный обработчик исключений для DRF.

    Расширяет стандартный обработчик, добавляя:
    - Логирование ошибок
    - Дополнительную информацию в ответах
    - Обработку специфичных исключений Django
    """
    # Получаем стандартный ответ от DRF
    response = exception_handler(exc, context)

    # Если DRF не обработал исключение, обрабатываем сами
    if response is None:
        if isinstance(exc, DjangoValidationError):
            # Преобразуем Django ValidationError в формат DRF
            data = {
                "error": "Ошибка валидации",
                "details": exc.messages if hasattr(exc, "messages") else str(exc),
                "status_code": status.HTTP_400_BAD_REQUEST,
            }
            response = Response(data, status=status.HTTP_400_BAD_REQUEST)

        elif isinstance(exc, Http404):
            data = {
                "error": "Объект не найден",
                "details": "Запрашиваемый ресурс не существует",
                "status_code": status.HTTP_404_NOT_FOUND,
            }
            response = Response(data, status=status.HTTP_404_NOT_FOUND)

    # Если есть ответ, дополняем его информацией
    if response is not None:
        # Логируем ошибку
        _log_exception(exc, context, response)

        # Добавляем дополнительные поля в ответ
        custom_response_data = {
            "success": False,
            "status_code": response.status_code,
        }

        # Сохраняем оригинальные данные ошибки
        if isinstance(response.data, dict):
            custom_response_data.update(response.data)
        else:
            custom_response_data["detail"] = response.data

        # Добавляем код ошибки если есть
        if hasattr(exc, "get_codes"):
            custom_response_data["error_codes"] = exc.get_codes()

        # Добавляем тип ошибки
        custom_response_data["error_type"] = exc.__class__.__name__

        response.data = custom_response_data

    return response


def _log_exception(exc: Exception, context: Dict[str, Any], response: Response) -> None:
    """
    Логирует информацию об исключении.
    """
    # Получаем информацию о запросе
    request = context.get("request")
    view = context.get("view")

    # Формируем сообщение для лога
    log_data = {
        "exception_type": exc.__class__.__name__,
        "exception_message": str(exc),
        "status_code": response.status_code,
        "view": view.__class__.__name__ if view else "Unknown",
        "path": request.path if request else "Unknown",
        "method": request.method if request else "Unknown",
        "user": request.user.username if request and request.user.is_authenticated else "Anonymous",
    }

    # Выбираем уровень логирования
    if response.status_code >= 500:
        logger.error("Server error occurred", extra=log_data, exc_info=True)
    elif response.status_code >= 400:
        logger.warning("Client error occurred", extra=log_data)
    else:
        logger.info("Exception handled", extra=log_data)


# Кастомные исключения


class DocumentNotFoundError(APIException):
    """Документ не найден."""

    status_code = status.HTTP_404_NOT_FOUND
    default_detail = "Документ не найден"
    default_code = "document_not_found"


class InsufficientPermissionsError(APIException):
    """Недостаточно прав доступа."""

    status_code = status.HTTP_403_FORBIDDEN
    default_detail = "У вас недостаточно прав для выполнения этого действия"
    default_code = "insufficient_permissions"


class InvalidFileFormatError(APIException):
    """Неверный формат файла."""

    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "Неподдерживаемый формат файла"
    default_code = "invalid_file_format"


class FileSizeLimitExceededError(APIException):
    """Превышен лимит размера файла."""

    status_code = status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
    default_detail = "Размер файла превышает допустимый лимит"
    default_code = "file_size_limit_exceeded"


class SearchError(APIException):
    """Ошибка поиска."""

    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_detail = "Произошла ошибка при выполнении поиска"
    default_code = "search_error"


class IndexBuildError(APIException):
    """Ошибка построения индекса."""

    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_detail = "Не удалось построить поисковый индекс"
    default_code = "index_build_error"


class RateLimitExceededError(APIException):
    """Превышен лимит запросов."""

    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    default_detail = "Превышен лимит запросов. Попробуйте позже."
    default_code = "rate_limit_exceeded"


class AuthenticationFailedError(APIException):
    """Ошибка аутентификации."""

    status_code = status.HTTP_401_UNAUTHORIZED
    default_detail = "Ошибка аутентификации"
    default_code = "authentication_failed"


class TwoFactorRequiredError(APIException):
    """Требуется двухфакторная аутентификация."""

    status_code = status.HTTP_403_FORBIDDEN
    default_detail = "Для этого действия требуется двухфакторная аутентификация"
    default_code = "two_factor_required"


class TokenExpiredError(APIException):
    """Токен истек."""

    status_code = status.HTTP_401_UNAUTHORIZED
    default_detail = "Токен истек или недействителен"
    default_code = "token_expired"


class DuplicateDocumentError(APIException):
    """Дубликат документа."""

    status_code = status.HTTP_409_CONFLICT
    default_detail = "Документ с таким содержимым уже существует"
    default_code = "duplicate_document"


class InvalidSearchQueryError(APIException):
    """Неверный поисковый запрос."""

    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "Неверный формат поискового запроса"
    default_code = "invalid_search_query"


class ExportLimitExceededError(APIException):
    """Превышен лимит экспорта."""

    status_code = status.HTTP_403_FORBIDDEN
    default_detail = "Превышен лимит количества документов для экспорта"
    default_code = "export_limit_exceeded"


class InvalidAPITokenError(APIException):
    """Недействительный API токен."""

    status_code = status.HTTP_401_UNAUTHORIZED
    default_detail = "Недействительный или отозванный API токен"
    default_code = "invalid_api_token"
