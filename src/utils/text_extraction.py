"""
Утилиты для извлечения текста из различных форматов файлов.

Поддерживает PDF, DOCX, TXT, HTML и другие форматы.
"""

import mimetypes
import os
import re
from io import BytesIO
from typing import Any, Dict, Optional

import chardet
import docx
import markdown
import PyPDF2
from bs4 import BeautifulSoup


class TextExtractor:
    """
    Класс для извлечения текста из различных типов файлов.

    Автоматически определяет тип файла и использует
    соответствующий метод извлечения.
    """

    # Максимальный размер файла для обработки (50 МБ)
    MAX_FILE_SIZE = 50 * 1024 * 1024

    # Поддерживаемые типы файлов
    SUPPORTED_TYPES = {
        "application/pdf": "extract_pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "extract_docx",
        "application/msword": "extract_doc",
        "text/plain": "extract_text",
        "text/html": "extract_html",
        "text/markdown": "extract_markdown",
        "application/rtf": "extract_rtf",
    }

    def extract(self, file_obj) -> str:
        """
        Извлекает текст из файла.

        Args:
            file_obj: Файловый объект Django

        Returns:
            Извлеченный текст

        Raises:
            ValueError: Если тип файла не поддерживается
            Exception: При ошибках извлечения
        """
        # Проверяем размер файла
        if file_obj.size > self.MAX_FILE_SIZE:
            raise ValueError(f"Файл слишком большой. Максимальный размер: {self.MAX_FILE_SIZE // 1024 // 1024} МБ")

        # Определяем тип файла
        file_type = self._detect_file_type(file_obj)

        if file_type not in self.SUPPORTED_TYPES:
            raise ValueError(f"Неподдерживаемый тип файла: {file_type}")

        # Получаем метод извлечения
        method_name = self.SUPPORTED_TYPES[file_type]
        method = getattr(self, method_name)

        # Извлекаем текст
        try:
            text = method(file_obj)
        except Exception as e:
            raise Exception(f"Ошибка извлечения текста: {str(e)}")

        # Очищаем и нормализуем текст
        text = self._clean_text(text)

        return text

    def _detect_file_type(self, file_obj) -> str:
        """
        Определяет MIME-тип файла.

        Использует несколько методов для надежного определения.
        """
        # Сначала пробуем по имени файла
        mime_type, _ = mimetypes.guess_type(file_obj.name)

        if mime_type:
            return mime_type

        # Если не удалось определить по имени, анализируем содержимое
        file_obj.seek(0)
        header = file_obj.read(512)
        file_obj.seek(0)

        # Проверяем сигнатуры файлов
        if header.startswith(b"%PDF"):
            return "application/pdf"
        elif header.startswith(b"PK\x03\x04"):
            # Это ZIP архив, может быть DOCX
            return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        elif header.startswith(b"<!DOCTYPE html") or header.startswith(b"<html"):
            return "text/html"

        # По умолчанию считаем текстовым файлом
        return "text/plain"

    def extract_pdf(self, file_obj) -> str:
        """Извлекает текст из PDF файла."""
        text_parts = []

        # Читаем PDF
        pdf_reader = PyPDF2.PdfReader(file_obj)

        # Извлекаем текст из каждой страницы
        for page_num in range(len(pdf_reader.pages)):
            page = pdf_reader.pages[page_num]
            text = page.extract_text()
            if text:
                text_parts.append(text)

        return "\n\n".join(text_parts)

    def extract_docx(self, file_obj) -> str:
        """Извлекает текст из DOCX файла."""
        # Создаем документ из файлового объекта
        doc = docx.Document(file_obj)

        text_parts = []

        # Извлекаем текст из параграфов
        for paragraph in doc.paragraphs:
            if paragraph.text.strip():
                text_parts.append(paragraph.text)

        # Извлекаем текст из таблиц
        for table in doc.tables:
            for row in table.rows:
                row_text = []
                for cell in row.cells:
                    if cell.text.strip():
                        row_text.append(cell.text)
                if row_text:
                    text_parts.append(" | ".join(row_text))

        return "\n\n".join(text_parts)

    def extract_doc(self, file_obj) -> str:
        """
        Извлекает текст из старого формата DOC.

        Это сложнее, поэтому используем fallback на текстовое извлечение.
        """
        # В реальном проекте здесь был бы код для работы с DOC
        # Сейчас используем простое текстовое извлечение
        return self.extract_text(file_obj)

    def extract_text(self, file_obj) -> str:
        """Извлекает текст из текстового файла."""
        # Определяем кодировку
        file_obj.seek(0)
        raw_data = file_obj.read()
        file_obj.seek(0)

        # Пытаемся определить кодировку
        detected = chardet.detect(raw_data)
        encoding = detected["encoding"] or "utf-8"

        try:
            text = raw_data.decode(encoding)
        except UnicodeDecodeError:
            # Fallback на UTF-8 с игнорированием ошибок
            text = raw_data.decode("utf-8", errors="ignore")

        return text

    def extract_html(self, file_obj) -> str:
        """Извлекает текст из HTML файла."""
        html_content = file_obj.read()

        # Определяем кодировку
        if isinstance(html_content, bytes):
            detected = chardet.detect(html_content)
            encoding = detected["encoding"] or "utf-8"
            html_content = html_content.decode(encoding, errors="ignore")

        # Парсим HTML
        soup = BeautifulSoup(html_content, "html.parser")

        # Удаляем скрипты и стили
        for script in soup(["script", "style"]):
            script.decompose()

        # Извлекаем текст
        text = soup.get_text()

        # Очищаем лишние пробелы
        lines = (line.strip() for line in text.splitlines())
        chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
        text = "\n".join(chunk for chunk in chunks if chunk)

        return text

    def extract_markdown(self, file_obj) -> str:
        """Извлекает текст из Markdown файла."""
        # Читаем markdown
        md_content = file_obj.read()

        if isinstance(md_content, bytes):
            md_content = md_content.decode("utf-8", errors="ignore")

        # Конвертируем в HTML
        html = markdown.markdown(md_content)

        # Извлекаем текст из HTML
        soup = BeautifulSoup(html, "html.parser")
        text = soup.get_text()

        return text

    def extract_rtf(self, file_obj) -> str:
        """
        Извлекает текст из RTF файла.

        Упрощенная версия - в реальном проекте нужна полноценная библиотека.
        """
        rtf_content = file_obj.read()

        if isinstance(rtf_content, bytes):
            rtf_content = rtf_content.decode("utf-8", errors="ignore")

        # Простое извлечение текста из RTF
        # Удаляем RTF команды
        text = re.sub(r"\\[a-z]+\d*\s?", "", rtf_content)
        text = re.sub(r"[{}]", "", text)

        return text

    def _clean_text(self, text: str) -> str:
        """
        Очищает и нормализует извлеченный текст.

        Удаляет лишние пробелы, специальные символы и форматирование.
        """
        # Заменяем множественные пробелы на одинарные
        text = re.sub(r"\s+", " ", text)

        # Заменяем множественные переносы строк на двойные
        text = re.sub(r"\n{3,}", "\n\n", text)

        # Удаляем пробелы в начале и конце
        text = text.strip()

        # Удаляем невидимые символы Unicode
        text = "".join(char for char in text if char.isprintable() or char in "\n\t")

        # Нормализуем кавычки
        text = text.replace('"', '"').replace('"', '"')
        text = text.replace(""", "'").replace(""", "'")

        return text

    @staticmethod
    def get_text_stats(text: str) -> Dict[str, Any]:
        """
        Вычисляет статистику текста.

        Returns:
            Словарь со статистикой (количество слов, символов и т.д.)
        """
        # Очищаем текст для подсчета
        clean_text = re.sub(r"\s+", " ", text).strip()

        # Считаем статистику
        stats = {
            "char_count": len(text),
            "char_count_no_spaces": len(text.replace(" ", "").replace("\n", "").replace("\t", "")),
            "word_count": len(clean_text.split()),
            "line_count": text.count("\n") + 1 if text else 0,
            "paragraph_count": len(re.split(r"\n\s*\n", text)),
            "avg_word_length": 0,
            "language": "unknown",
        }

        # Средняя длина слова
        words = clean_text.split()
        if words:
            stats["avg_word_length"] = sum(len(word) for word in words) / len(words)

        # Простое определение языка
        if re.search(r"[а-яА-Я]", text):
            stats["language"] = "russian"
        elif re.search(r"[a-zA-Z]", text):
            stats["language"] = "english"

        return stats
