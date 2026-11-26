"""Общая диагностика с исходными и связанными позициями."""

from __future__ import annotations

from dataclasses import dataclass

from .source import Span


@dataclass(frozen=True)
class Diagnostic:
    """Одна ошибка: стабильный код, сообщение и необязательная позиция.

    related указывает, например, на первое объявление при повторе имени.
    span=None допустим для созданного программно узла без исходного текста.
    Префиксы lex./parse./schema./doc./create. обозначают этап проверки.
    """

    code: str
    message: str
    span: Span | None
    related: tuple[Span, ...] = ()

    def __str__(self) -> str:
        if self.span is None:
            return f"{self.code}: {self.message}"
        line, column = self.span.location
        return f"{self.span.source.name}:{line}:{column}: {self.code}: {self.message}"
