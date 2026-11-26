"""Форма файла: синтаксис (core.syntax), затем схема сущности (semantics.py).
Сообщения — с местом в файле.

Файл с ошибкой синтаксиса по схеме не проверяется.
"""

from __future__ import annotations

import re

from ..core.syntax import Document, Part
from ..registries.ports import IdentifiersPort, SchemasPort
from ..registries.props import SEE_SYNTAX
from .semantics import Semantics

SEE_PLAN = " → formats/plan.md"


class Form:
    """Форма файла: синтаксис и семантика. Сервисы — в конструкторе.

    task — заголовок задачи и её отметка: `[x]` — выполнена (formats/plan.md, «Задача»).
    """

    def __init__(self, schemas: SchemasPort, idents: IdentifiersPort, semantics: Semantics) -> None:
        self._schemas = schemas
        self._semantics = semantics
        self.task = re.compile(rf"^\[([ x])\] Task ({idents.rx['number']}): .+$")
        self.tasks_block = "Tasks"

    def syntax(self, where: str, doc: Document, lines: bool = True) -> list[str]:
        """Ошибки разбора. lines — место строкой файла, иначе частью: файл main может
        быть собран в памяти.
        """
        if lines:
            return [f"{where}:{p.line + 1}: {p.message}{SEE_SYNTAX}" for p in doc.problems]

        return [f"{where}, {doc.where(p.line)}: {p.message}{SEE_SYNTAX}" for p in doc.problems]

    def check(self, where: str, doc: Document, entity: str, bind: dict[str, str], lines: bool = True) -> list[str]:
        """Синтаксис, а без его ошибок — схема сущности."""
        if doc.problems:
            return self.syntax(where, doc, lines)

        return self._semantics.check(doc, self._schemas.load(entity), bind, where)

    def tasks(self, doc: Document) -> list[Part]:
        block = next((b for b in doc.blocks if b.title == self.tasks_block), None)

        return block.sections if block else []
