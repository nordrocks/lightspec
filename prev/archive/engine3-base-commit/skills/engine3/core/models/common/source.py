"""Исходный текст и позиции без зависимостей от разбора и сервисов."""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, field
import re


@dataclass(frozen=True)
class Source:
    """Исходный текст и его оформление, без чтения файла и нормализации строк.

    name — подпись для диагностики, а не путь для автоматического открытия.
    Начальный BOM отделяется от text, но запоминается для обратной записи.
    Смещения считаются в символах Python str; табуляция занимает одну позицию.
    """

    name: str
    text: str
    bom: bool = False
    line_starts: tuple[int, ...] = field(init=False, repr=False)
    newline: str = field(init=False)
    final_newline: bool = field(init=False)

    def __post_init__(self) -> None:
        text = self.text
        if text.startswith("\ufeff"):
            text = text[1:]
            object.__setattr__(self, "text", text)
            object.__setattr__(self, "bom", True)
        breaks = list(re.finditer(r"\r\n|\r|\n", text))
        object.__setattr__(self, "line_starts", (0, *(m.end() for m in breaks)))
        object.__setattr__(self, "newline", breaks[0].group() if breaks else "\n")
        object.__setattr__(self, "final_newline", text.endswith(("\r", "\n")))

    def __deepcopy__(self, memo):
        """Не копировать неизменяемый исходник при построении отдельного AST результата."""
        return self

    @classmethod
    def from_bytes(cls, name: str, data: bytes) -> Source:
        """Декодировать UTF-8; неверная кодировка вызывает UnicodeDecodeError."""
        return cls(name, data.decode("utf-8"))

    def location(self, offset: int) -> tuple[int, int]:
        """Получить (строку, столбец) с единицы; offset может указывать на EOF."""
        if not 0 <= offset <= len(self.text):
            raise ValueError("Source offset is out of bounds")
        line = bisect_right(self.line_starts, offset) - 1
        return line + 1, offset - self.line_starts[line] + 1

    def span(self, start: int = 0, end: int | None = None) -> Span:
        """Создать диапазон [start, end); по умолчанию охватить весь источник."""
        return Span(self, start, len(self.text) if end is None else end)


@dataclass(frozen=True)
class Span:
    """Полуоткрытый диапазон исходника с абсолютными смещениями.

    Например, Source("x", "abc").span(1, 3).text == "bc".
    Диапазон внутри Registry сохраняет тот же Source, поэтому ошибки
    вложенной декларации указывают на строки внешнего Markdown-файла.
    """

    source: Source
    start: int
    end: int

    def __post_init__(self) -> None:
        if not 0 <= self.start <= self.end <= len(self.source.text):
            raise ValueError("Source span is out of bounds")

    def __deepcopy__(self, memo):
        """Сохранить связь с тем же исходником при копировании изменяемых узлов дерева."""
        return self

    @property
    def text(self) -> str:
        return self.source.text[self.start:self.end]

    @property
    def location(self) -> tuple[int, int]:
        """Координаты начала диапазона в полном исходнике."""
        return self.source.location(self.start)


def source_span(source: Source | Span) -> Span:
    """Привести полный источник и уже выделенный фрагмент к одному входу."""
    return source.span() if isinstance(source, Source) else source
