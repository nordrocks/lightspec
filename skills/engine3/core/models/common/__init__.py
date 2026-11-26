"""Модели слоя common; сервисы подключаются отдельно."""

from .diagnostics import Diagnostic
from .source import Source, source_span, Span


# Явный публичный набор имён для импорта и статической проверки типов.
__all__ = [
    'Source',
    'Span',
    'source_span',
    'Diagnostic',
]
