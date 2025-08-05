"""
Алгоритмы поиска для эффективного полнотекстового поиска.

Этот модуль содержит различные алгоритмы и стратегии поиска,
оптимизированные для работы с документами на русском и английском языках.
"""
import re
from collections import Counter
from typing import List, Dict, Tuple, Any
from functools import lru_cache
import math

import nltk
from nltk.corpus import stopwords
from nltk.stem.snowball import SnowballStemmer
from django.contrib.postgres.search import (
    SearchVector, SearchQuery, SearchRank, SearchHeadline, TrigramSimilarity
)
from django.db.models import F, QuerySet

# Инициализация NLTK компонентов
try:
    # Загружаем необходимые данные NLTK
    nltk.download('stopwords', quiet=True)
    nltk.download('punkt', quiet=True)
    nltk.download('wordnet', quiet=True)
except:
    pass

# Создаем стеммеры для русского и английского языков
RUSSIAN_STEMMER = SnowballStemmer('russian')
ENGLISH_STEMMER = SnowballStemmer('english')

# Стоп-слова для фильтрации
RUSSIAN_STOPWORDS = set(stopwords.words('russian')) if 'russian' in stopwords.fileids() else set()
ENGLISH_STOPWORDS = set(stopwords.words('english')) if 'english' in stopwords.fileids() else set()

# Дополнительные русские стоп-слова
CUSTOM_RUSSIAN_STOPWORDS = {
    'это', 'как', 'так', 'и', 'в', 'над', 'к', 'до', 'не', 'на', 'но', 'за',
    'то', 'с', 'ли', 'а', 'во', 'от', 'со', 'для', 'о', 'же', 'ну', 'вы',
    'бы', 'что', 'кто', 'он', 'она', 'оно', 'они', 'мы', 'ты', 'я', 'его',
    'её', 'их', 'нас', 'вас', 'кого', 'кому', 'кем', 'чего', 'чему', 'чем'
}

ALL_STOPWORDS = RUSSIAN_STOPWORDS | ENGLISH_STOPWORDS | CUSTOM_RUSSIAN_STOPWORDS


class TextProcessor:
    """
    Класс для предварительной обработки текста перед поиском.

    Выполняет нормализацию, токенизацию, стемминг и другие операции
    для улучшения качества поиска.
    """

    @staticmethod
    def normalize_text(text: str) -> str:
        """
        Нормализует текст для поиска.

        Приводит к нижнему регистру, удаляет лишние пробелы
        и специальные символы.
        """
        # Приводим к нижнему регистру
        text = text.lower()

        # Заменяем переносы строк на пробелы
        text = text.replace('\n', ' ').replace('\r', ' ')

        # Удаляем множественные пробелы
        text = ' '.join(text.split())

        return text

    @staticmethod
    def tokenize(text: str) -> List[str]:
        """
        Разбивает текст на токены (слова).

        Учитывает особенности русского и английского языков.
        """
        # Удаляем знаки препинания, оставляя только буквы, цифры и пробелы
        # Сохраняем дефисы внутри слов (например, "интернет-магазин")
        text = re.sub(r'[^\w\s\-]', ' ', text)
        text = re.sub(r'(?<!\w)-|-(?!\w)', ' ', text)  # Удаляем отдельные дефисы

        # Разбиваем на слова
        tokens = text.split()

        # Фильтруем слишком короткие токены
        tokens = [token for token in tokens if len(token) > 2]

        return tokens

    @staticmethod
    @lru_cache(maxsize=10000)
    def stem_word(word: str) -> str:
        """
        Выполняет стемминг слова.

        Пытается определить язык слова и применить соответствующий стеммер.
        Кеширует результаты для повышения производительности.
        """
        # Простая эвристика для определения языка
        # Если слово содержит кириллицу - используем русский стеммер
        if re.search(r'[а-яА-Я]', word):
            return RUSSIAN_STEMMER.stem(word)
        else:
            return ENGLISH_STEMMER.stem(word)

    @classmethod
    def process_query(cls, query: str, use_stemming: bool = True,
                      remove_stopwords: bool = True) -> Dict[str, Any]:
        """
        Полная обработка поискового запроса.

        Возвращает словарь с различными представлениями запроса
        для использования в разных алгоритмах поиска.
        """
        # Нормализуем текст
        normalized = cls.normalize_text(query)

        # Токенизируем
        tokens = cls.tokenize(normalized)

        # Фильтруем стоп-слова если нужно
        if remove_stopwords:
            tokens = [token for token in tokens if token not in ALL_STOPWORDS]

        # Применяем стемминг если нужно
        if use_stemming:
            stemmed_tokens = [cls.stem_word(token) for token in tokens]
        else:
            stemmed_tokens = tokens

        # Создаем различные представления для поиска
        return {
            'original': query,
            'normalized': normalized,
            'tokens': tokens,
            'stemmed_tokens': stemmed_tokens,
            'tokens_set': set(tokens),
            'stemmed_set': set(stemmed_tokens),
            'bigrams': cls._generate_ngrams(tokens, 2),
            'trigrams': cls._generate_ngrams(tokens, 3)
        }

    @staticmethod
    def _generate_ngrams(tokens: List[str], n: int) -> List[str]:
        """Генерирует n-граммы из списка токенов."""
        if len(tokens) < n:
            return []

        ngrams = []
        for i in range(len(tokens) - n + 1):
            ngram = ' '.join(tokens[i:i + n])
            ngrams.append(ngram)

        return ngrams


class SearchAlgorithm:
    """
    Основной класс с алгоритмами поиска.

    Реализует различные стратегии поиска и их комбинации
    для достижения наилучших результатов.
    """

    def __init__(self, queryset: QuerySet):
        """
        Инициализирует алгоритм поиска с базовым QuerySet.

        Args:
            queryset: Базовый QuerySet документов для поиска
        """
        self.queryset = queryset
        self.text_processor = TextProcessor()

    def search(self, query: str, algorithm: str = 'combined',
               limit: int = 100, **kwargs) -> QuerySet:
        """
        Выполняет поиск с использованием указанного алгоритма.

        Args:
            query: Поисковый запрос
            algorithm: Алгоритм поиска ('postgres', 'trigram', 'combined', 'bm25')
            limit: Максимальное количество результатов
            **kwargs: Дополнительные параметры для алгоритмов

        Returns:
            QuerySet с результатами поиска
        """
        # Обрабатываем запрос
        processed_query = self.text_processor.process_query(query)

        # Выбираем алгоритм
        if algorithm == 'postgres':
            return self._postgres_search(processed_query, limit, **kwargs)
        elif algorithm == 'trigram':
            return self._trigram_search(processed_query, limit, **kwargs)
        elif algorithm == 'bm25':
            return self._bm25_search(processed_query, limit, **kwargs)
        elif algorithm == 'combined':
            return self._combined_search(processed_query, limit, **kwargs)
        else:
            raise ValueError(f"Неизвестный алгоритм поиска: {algorithm}")

    def _postgres_search(self, processed_query: Dict[str, Any],
                         limit: int, **kwargs) -> QuerySet:
        """
        Поиск с использованием встроенного полнотекстового поиска PostgreSQL.

        Использует tsvector и tsquery для эффективного поиска
        с учетом морфологии языка.
        """
        # Создаем поисковый запрос
        # Используем stemmed токены для лучшего покрытия
        search_query = SearchQuery(
            ' | '.join(processed_query['stemmed_tokens']),
            config='russian',
            search_type='raw'  # Используем raw для OR запросов
        )

        # Создаем поисковый вектор с весами
        # A - заголовок (наивысший приоритет)
        # B - описание (средний приоритет)
        # C - контент (низкий приоритет)
        search_vector = SearchVector(
            'title', weight='A', config='russian'
        ) + SearchVector(
            'description', weight='B', config='russian'
        ) + SearchVector(
            'content', weight='C', config='russian'
        )

        # Выполняем поиск с ранжированием
        results = self.queryset.annotate(
            search=search_vector,
            rank=SearchRank(search_vector, search_query, cover_density=True)
        ).filter(
            search=search_query
        ).order_by('-rank', '-search_rank')

        # Добавляем подсветку найденных фрагментов
        results = results.annotate(
            headline=SearchHeadline(
                'content',
                search_query,
                config='russian',
                start_sel='<mark>',
                stop_sel='</mark>',
                max_words=50,
                min_words=20
            )
        )

        return results[:limit]

    def _trigram_search(self, processed_query: Dict[str, Any],
                        limit: int, **kwargs) -> QuerySet:
        """
        Поиск с использованием триграммного сходства.

        Эффективен для поиска с опечатками и неточными совпадениями.
        """
        query_text = processed_query['normalized']

        # Минимальный порог сходства
        min_similarity = kwargs.get('min_similarity', 0.3)

        # Используем триграммное сходство для разных полей
        results = self.queryset.annotate(
            title_similarity=TrigramSimilarity('title', query_text),
            description_similarity=TrigramSimilarity('description', query_text),
            content_similarity=TrigramSimilarity('content', query_text),
            # Комбинированная оценка с весами
            total_similarity=(
                                     F('title_similarity') * 3 +  # Заголовок важнее
                                     F('description_similarity') * 2 +
                                     F('content_similarity')
                             ) / 6  # Нормализуем
        ).filter(
            total_similarity__gt=min_similarity
        ).order_by('-total_similarity', '-search_rank')

        return results[:limit]

    def _bm25_search(self, processed_query: Dict[str, Any],
                     limit: int, **kwargs) -> QuerySet:
        """
        Реализация алгоритма BM25 (Best Matching 25).

        Один из наиболее эффективных алгоритмов ранжирования
        в информационном поиске.
        """
        # Параметры BM25
        k1 = kwargs.get('k1', 1.2)  # Насыщение частоты термина
        b = kwargs.get('b', 0.75)  # Нормализация длины документа

        # Получаем все документы для расчета статистики
        # В реальном приложении это должно быть предвычислено
        documents = list(self.queryset.values('id', 'title', 'content'))

        if not documents:
            return self.queryset.none()

        # Вычисляем IDF (Inverse Document Frequency) для каждого термина
        query_terms = processed_query['stemmed_tokens']
        term_idf = self._calculate_idf(documents, query_terms)

        # Вычисляем среднюю длину документа
        avg_doc_length = sum(
            len(doc['title'].split()) + len(doc['content'].split())
            for doc in documents
        ) / len(documents)

        # Вычисляем BM25 оценку для каждого документа
        doc_scores = []
        for doc in documents:
            doc_text = f"{doc['title']} {doc['content']}".lower()
            doc_terms = self.text_processor.tokenize(doc_text)
            doc_length = len(doc_terms)

            # Считаем частоты терминов в документе
            term_freq = Counter(
                self.text_processor.stem_word(term)
                for term in doc_terms
            )

            # Вычисляем BM25 оценку
            score = 0.0
            for term in query_terms:
                if term in term_freq:
                    tf = term_freq[term]
                    idf = term_idf.get(term, 0)

                    # Формула BM25
                    numerator = tf * (k1 + 1)
                    denominator = tf + k1 * (1 - b + b * doc_length / avg_doc_length)
                    score += idf * (numerator / denominator)

            doc_scores.append((doc['id'], score))

        # Сортируем по оценке
        doc_scores.sort(key=lambda x: x[1], reverse=True)

        # Получаем отсортированные ID
        sorted_ids = [doc_id for doc_id, _ in doc_scores[:limit]]

        # Возвращаем отсортированный QuerySet
        # Сохраняем порядок с помощью Case/When
        from django.db.models import Case, When
        preserved = Case(*[
            When(pk=pk, then=pos)
            for pos, pk in enumerate(sorted_ids)
        ])

        return self.queryset.filter(
            id__in=sorted_ids
        ).order_by(preserved)

    def _calculate_idf(self, documents: List[Dict], terms: List[str]) -> Dict[str, float]:
        """
        Вычисляет IDF (Inverse Document Frequency) для терминов.

        IDF = log(N / df), где N - общее количество документов,
        df - количество документов, содержащих термин.
        """
        N = len(documents)
        term_doc_count = Counter()

        # Считаем в скольких документах встречается каждый термин
        for doc in documents:
            doc_text = f"{doc['title']} {doc['content']}".lower()
            doc_terms = set(
                self.text_processor.stem_word(term)
                for term in self.text_processor.tokenize(doc_text)
            )

            for term in terms:
                if term in doc_terms:
                    term_doc_count[term] += 1

        # Вычисляем IDF
        idf = {}
        for term in terms:
            df = term_doc_count.get(term, 0)
            if df > 0:
                idf[term] = math.log(N / df)
            else:
                idf[term] = 0

        return idf

    def _combined_search(self, processed_query: Dict[str, Any],
                         limit: int, **kwargs) -> QuerySet:
        """
        Комбинированный поиск, объединяющий несколько алгоритмов.

        Использует взвешенную комбинацию результатов разных алгоритмов
        для достижения наилучшего качества.
        """
        # Сначала пробуем точный полнотекстовый поиск
        postgres_results = self._postgres_search(
            processed_query,
            limit=limit * 2  # Берем больше для последующей фильтрации
        )

        # Если нашли достаточно результатов с хорошим рангом, возвращаем их
        if postgres_results.exists():
            high_rank_results = postgres_results.filter(rank__gt=0.1)
            if high_rank_results.count() >= limit // 2:
                return high_rank_results[:limit]

        # Если точных результатов мало, добавляем нечеткий поиск
        trigram_results = self._trigram_search(
            processed_query,
            limit=limit,
            min_similarity=0.2
        )

        # Объединяем результаты
        # Используем Union для объединения QuerySet'ов
        combined_ids = set()
        combined_results = []

        # Добавляем результаты PostgreSQL поиска
        for doc in postgres_results:
            if doc.id not in combined_ids:
                combined_ids.add(doc.id)
                combined_results.append((doc.id, doc.rank * 2))  # Удваиваем вес точных совпадений

        # Добавляем результаты триграммного поиска
        for doc in trigram_results:
            if doc.id not in combined_ids:
                combined_ids.add(doc.id)
                combined_results.append((doc.id, doc.total_similarity))
            else:
                # Если документ уже есть, увеличиваем его оценку
                for i, (doc_id, score) in enumerate(combined_results):
                    if doc_id == doc.id:
                        combined_results[i] = (doc_id, score + doc.total_similarity)
                        break

        # Сортируем по комбинированной оценке
        combined_results.sort(key=lambda x: x[1], reverse=True)

        # Получаем отсортированные ID
        sorted_ids = [doc_id for doc_id, _ in combined_results[:limit]]

        # Возвращаем отсортированный QuerySet
        from django.db.models import Case, When
        preserved = Case(*[
            When(pk=pk, then=pos)
            for pos, pk in enumerate(sorted_ids)
        ])

        return self.queryset.filter(
            id__in=sorted_ids
        ).order_by(preserved)

    def suggest_corrections(self, query: str, max_suggestions: int = 5) -> List[str]:
        """
        Предлагает исправления для поискового запроса.

        Использует различные методы для обнаружения и исправления опечаток.
        """
        from apps.search.models import SearchSuggestion

        # Получаем похожие термины из базы подсказок
        suggestions = SearchSuggestion.get_suggestions(query, limit=max_suggestions)

        return [s.term for s in suggestions]

    def extract_keywords(self, text: str, num_keywords: int = 10) -> List[Tuple[str, float]]:
        """
        Извлекает ключевые слова из текста.

        Использует TF-IDF для определения наиболее важных терминов.
        """
        # Обрабатываем текст
        tokens = self.text_processor.tokenize(text.lower())

        # Фильтруем стоп-слова
        tokens = [token for token in tokens if token not in ALL_STOPWORDS]

        # Применяем стемминг
        stemmed_tokens = [self.text_processor.stem_word(token) for token in tokens]

        # Вычисляем частоты
        term_freq = Counter(stemmed_tokens)

        # Для простоты используем частоту как вес
        # В реальном приложении здесь был бы полноценный TF-IDF
        total_terms = len(stemmed_tokens)

        keywords = []
        for term, freq in term_freq.most_common(num_keywords):
            weight = freq / total_terms
            keywords.append((term, weight))

        return keywords


class SearchOptimizer:
    """
    Класс для оптимизации поисковых запросов.

    Анализирует паттерны использования и оптимизирует
    индексы и алгоритмы для повышения производительности.
    """

    @staticmethod
    def analyze_query_performance(query: str, execution_time: float) -> Dict[str, Any]:
        """
        Анализирует производительность поискового запроса.

        Возвращает рекомендации по оптимизации.
        """
        analysis = {
            'query': query,
            'execution_time': execution_time,
            'recommendations': []
        }

        # Анализируем время выполнения
        if execution_time > 1.0:
            analysis['recommendations'].append(
                'Время выполнения превышает 1 секунду. '
                'Рекомендуется использовать кеширование.'
            )

        # Анализируем сложность запроса
        tokens = query.split()
        if len(tokens) > 5:
            analysis['recommendations'].append(
                'Запрос содержит много слов. '
                'Рекомендуется ограничить количество поисковых терминов.'
            )

        # Проверяем наличие специальных символов
        if re.search(r'[^\w\s]', query):
            analysis['recommendations'].append(
                'Запрос содержит специальные символы. '
                'Рекомендуется предварительная нормализация.'
            )

        return analysis

    @staticmethod
    def optimize_index_configuration(document_stats: Dict[str, Any]) -> Dict[str, Any]:
        """
        Предлагает оптимальную конфигурацию индексов
        на основе статистики документов.
        """
        recommendations = {
            'indexes': [],
            'settings': {}
        }

        # Анализируем размер коллекции
        doc_count = document_stats.get('total_documents', 0)
        avg_doc_size = document_stats.get('avg_document_size', 0)

        if doc_count > 10000:
            recommendations['indexes'].append({
                'type': 'GIN',
                'fields': ['search_vector'],
                'reason': 'Большое количество документов требует GIN индекс'
            })

        if avg_doc_size > 5000:
            recommendations['settings']['work_mem'] = '256MB'
            recommendations['settings']['maintenance_work_mem'] = '512MB'

        return recommendations