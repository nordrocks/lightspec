"""Читалка машинных таблиц одного skills-дока: Parser и файл — в конструкторе,
документ парсится сразу. Таблицы — именованные подразделы «Registry» форматов,
идентификаторы, сущности, enum'ы; ручных копий в коде нет.

Конвенция data-файла: «## Registry» — таблица для движка, «## Примечания» —
проза для людей. Ошибка источника — FormatError: это ошибка фреймворка,
а не файла в specs/.
"""

from __future__ import annotations

import re
from pathlib import Path

from ..core.syntax import Parser
from .table import Table, TableKind, TableError

REGISTRY = "Registry"  # раздел с таблицей в data-файлах
CODE = re.compile(r"`([^`]+)`")            # код в ячейке


class FormatError(Exception):
    """Ошибка фреймворка в data-файлах skills/ (форматах, правилах), не файла specs/."""


class FormatReader:
    """Читает один skills-файл (idents.md, entities.md) и извлекает машинную таблицу из
    ``## Registry``.
    """

    def __init__(self, parser: Parser, path: Path, label: str | None = None) -> None:
        self.path = path
        self.label = label or path.name
        doc = parser.parse(path.read_text(encoding="utf-8"))

        if doc.problems:
            p = doc.problems[0]

            raise FormatError(f"{path.name}:{p.line + 1}: {p.message}")

        self._doc = doc

    def table(self, kind: TableKind) -> Table:
        """Единственная таблица указанного вида из ``## Registry``."""
        registry = self._part(REGISTRY)
        sections = [section for section in registry.sections if section.title == kind.value]

        if not sections:
            raise FormatError(f"{self.label}, «{registry.title}»: нет подраздела «{kind.value}»")

        if len(sections) > 1:
            raise FormatError(f"{self.label}, «{registry.title}»: подраздел «{kind.value}» повторяется")

        try:
            return Table.from_lines(sections[0].body_text())
        except TableError as error:
            raise FormatError(f"{self.label}, «{kind.value}»: {error}") from error

    def _find(self, title: str):
        """Часть документа по заголовку или None: шапка, блок или его раздел."""
        doc = self._doc

        if doc.header is not None and doc.header.title == title:
            return doc.header

        for b in doc.blocks:
            if b.title == title:
                return b

            found = next((s for s in b.sections if s.title == title), None)

            if found is not None:
                return found

        return None

    def _part(self, title: str):
        """Часть документа по заголовку: шапка, блок или его раздел. Нет — FormatError."""
        found = self._find(title)

        if found is None:
            raise FormatError(f"{self.label}: нет части «{title}»")

        return found
