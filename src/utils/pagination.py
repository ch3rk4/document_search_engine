"""
Классы пагинации для API.

Определяют различные стратегии пагинации результатов.
"""

from rest_framework.pagination import LimitOffsetPagination, PageNumberPagination
from rest_framework.response import Response


class StandardResultsSetPagination(PageNumberPagination):
    """
    Стандартная пагинация для большинства эндпоинтов.

    Поддерживает настройку размера страницы через параметр запроса.
    """

    # Размер страницы по умолчанию
    page_size = 20

    # Параметр запроса для указания размера страницы
    page_size_query_param = "page_size"

    # Максимальный размер страницы
    max_page_size = 100

    # Параметр запроса для номера страницы
    page_query_param = "page"

    # Описание параметров для документации
    page_query_description = "Номер страницы в пагинированном наборе результатов."
    page_size_query_description = "Количество результатов на странице."

    def get_paginated_response(self, data):
        """
        Возвращает пагинированный ответ с метаданными.
        """
        return Response(
            {
                "count": self.page.paginator.count,
                "next": self.get_next_link(),
                "previous": self.get_previous_link(),
                "page_size": self.page_size,
                "total_pages": self.page.paginator.num_pages,
                "current_page": self.page.number,
                "results": data,
            }
        )


class LargeResultsSetPagination(PageNumberPagination):
    """
    Пагинация для больших наборов данных.

    Увеличенный размер страницы для эффективной работы
    с большими объемами данных.
    """

    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 200

    def get_paginated_response(self, data):
        """
        Возвращает пагинированный ответ с дополнительной информацией.
        """
        return Response(
            {
                "count": self.page.paginator.count,
                "next": self.get_next_link(),
                "previous": self.get_previous_link(),
                "page_size": self.page_size,
                "total_pages": self.page.paginator.num_pages,
                "current_page": self.page.number,
                "has_next": self.page.has_next(),
                "has_previous": self.page.has_previous(),
                "results": data,
            }
        )


class CustomLimitOffsetPagination(LimitOffsetPagination):
    """
    Пагинация с использованием limit/offset.

    Подходит для случаев, когда нужен более гибкий контроль
    над выборкой результатов.
    """

    # Лимит по умолчанию
    default_limit = 20

    # Параметр запроса для лимита
    limit_query_param = "limit"

    # Параметр запроса для смещения
    offset_query_param = "offset"

    # Максимальный лимит
    max_limit = 100

    def get_paginated_response(self, data):
        """
        Возвращает пагинированный ответ с метаданными.
        """
        return Response(
            {
                "count": self.count,
                "next": self.get_next_link(),
                "previous": self.get_previous_link(),
                "limit": self.limit,
                "offset": self.offset,
                "results": data,
            }
        )


class SearchResultsPagination(PageNumberPagination):
    """
    Специальная пагинация для результатов поиска.

    Оптимизирована для работы с поисковыми запросами
    и включает дополнительную информацию о релевантности.
    """

    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 50

    def get_paginated_response(self, data):
        """
        Возвращает пагинированный ответ с информацией о поиске.
        """
        response_data = {
            "count": self.page.paginator.count,
            "next": self.get_next_link(),
            "previous": self.get_previous_link(),
            "page_size": self.page_size,
            "total_pages": self.page.paginator.num_pages,
            "current_page": self.page.number,
            "results": data,
        }

        # Добавляем информацию о времени поиска если доступна
        if hasattr(self, "search_time"):
            response_data["search_time"] = self.search_time

        # Добавляем предложения по исправлению если доступны
        if hasattr(self, "suggestions"):
            response_data["suggestions"] = self.suggestions

        return Response(response_data)
