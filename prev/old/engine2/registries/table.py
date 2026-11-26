"""Безопасная неизменяемая модель Markdown-таблицы для registry-документов.

Одна часть — одна таблица: конструктор из строк поднимает ошибку, если строк
с таблицами больше одной.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import Enum

_CELL = re.compile(r"(?<!\\)\|")
_SEPARATOR = re.compile(r"^:?-{3,}:?$")


class TableError(ValueError):
    """Таблица Markdown не соответствует машинному контракту."""


class TableKind(Enum):
    """Именованные машинные таблицы внутри ``## Registry``."""

    PARTS = "Parts"
    PROPERTIES = "Properties"
    IDENTIFIERS = "Identifiers"
    ENTITIES = "Entities"


_DASH = "—"


@dataclass(frozen=True)
class TableRow:
    """Неизменяемая строка таблицы с доступом по колонке или позиции."""

    cells: tuple[str, ...]
    _index: dict[str, int] = field(repr=False, compare=False)

    def __getitem__(self, key: str | int) -> str:
        return self.cells[key] if isinstance(key, int) else self.cells[self._index[key]]

    def get(self, column: str, default: str = "") -> str:
        """Ячейка по имени колонки; неизвестная колонка возвращает ``default``.

        Значение обнуляется, если содержит «—» (em-dash). Результат.strip().
        """
        index = self._index.get(column)

        if index is None:
            return default

        value = self.cells[index]

        if value == _DASH:
            return ""

        return value.strip()


@dataclass(frozen=True)
class Table:
    """Неизменяемая валидная Markdown-таблица без строки заголовка и разделителя."""

    columns: tuple[str, ...]
    rows: tuple[TableRow, ...]

    def __len__(self) -> int:
        return len(self.rows)

    def __iter__(self) -> Iterator[TableRow]:
        return iter(self.rows)

    @classmethod
    def from_lines(cls, lines: list[str]) -> "Table":
        """Одна таблица из строк markdown: заголовок, разделитель, данные.

        Поднимает ``TableError``, если строк с таблицами больше одной или меньше одной.
        """
        blocks: list[list[str]] = []
        current: list[str] = []

        for line in lines:
            if line.startswith("|"):
                current.append(line)
            elif current:
                blocks.append(current)
                current = []

        if current:
            blocks.append(current)

        if not blocks:
            raise TableError("нет таблицы")

        if len(blocks) > 1:
            raise TableError(f"ожидается одна таблица, найдено {len(blocks)}")

        return cls._parse(blocks[0])

    @classmethod
    def _parse(cls, lines: list[str]) -> "Table":
        if len(lines) < 3:
            raise TableError("в таблице нужны заголовок, разделитель и хотя бы одна строка")

        rows = [cls._cells(line) for line in lines]
        columns = tuple(rows[0])

        if not all(columns):
            raise TableError("у таблицы пустое имя колонки")

        if len(set(columns)) != len(columns):
            raise TableError("у таблицы повторяется имя колонки")

        if len(rows[1]) != len(columns) or not all(_SEPARATOR.fullmatch(cell) for cell in rows[1]):
            raise TableError("вторая строка таблицы — разделитель `|---|`")

        index = {name: no for no, name in enumerate(columns)}
        data: list[TableRow] = []

        for no, cells in enumerate(rows[2:], start=3):
            if len(cells) != len(columns):
                raise TableError(f"строка {no}: {len(cells)} ячеек, ожидается {len(columns)}")

            data.append(TableRow(tuple(cells), index))

        return cls(columns, tuple(data))

    @staticmethod
    def _cells(line: str) -> list[str]:
        stripped = line.strip()

        if not stripped.endswith("|"):
            raise TableError("строка таблицы должна оканчиваться на `|`")

        return [cell.strip().replace("\\|", "|") for cell in _CELL.split(stripped)[1:-1]]
