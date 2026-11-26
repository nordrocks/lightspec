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

    # Машинный код ошибки с префиксом этапа.
    code: str
    # Объяснение причины для человека.
    message: str
    # Основное место ошибки; None для ошибки без исходного текста.
    span: Span | None
    # Связанные места: первое объявление, ожидаемая схема или цель.
    related: tuple[Span, ...] = ()

    def __str__(self) -> str:
        if self.span is None:
            return f"{self.code}: {self.message}"

        line, column = self.span.location

        return f"{self.span.source.name}:{line}:{column}: {self.code}: {self.message}"
