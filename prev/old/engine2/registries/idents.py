"""Идентификаторы: formats/idents.md. Примитивы `key` и `number` захардкожены,
остальные — из таблицы: ссылка на другой идентификатор или регулярное выражение.

Примеры данных:
    `key` → `[a-z0-9]+(-[a-z0-9]+)*`                  (примитив, захардкожен)
    `number` → `[0-9]{3,}`                             (примитив, захардкожен)
    `<req-id>` → `<key>-<number>`                       (составной: key + number)
    `<feature-id>` → `<number>-<key>`                   (составной: number + key)
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .format_decl import FormatReader, FormatError
from .table import TableKind
from .templates import PLACEHOLDER
from .utils import groupsafe

# Колонки таблицы Identifiers.
COL_IDENTIFIER = "Identifier"
COL_RULE = "Rule"


@dataclass(frozen=True)
class Identifier:
    """Один идентификатор: groupsafe regex + (опционально) capturing для сплитинга."""

    name: str
    rx: str                   # groupsafe — для is_ident
    capturing: str | None = None   # capturing — для components
    names: tuple[str, ...] = ()   # имена групп


@dataclass(frozen=True)
class Identifiers:
    """Скомпилированный реестр идентификаторов (данные, не сервис)."""

    by_name: dict[str, Identifier]


class IdentifiersCompiler:
    """Компилирует идентификаторы из formats/idents.md. FormatReader — в конструкторе.

    `key` и `number` — захардкоженные примитивы, не читаются из таблицы.
    """

    # Захардкоженные примитивы.
    _HARDCODED: dict[str, str] = {
        "key": r"[a-z0-9]+(?:-[a-z0-9]+)*",
        "number": r"[0-9]{3,}",
    }

    def __init__(self, reader: FormatReader) -> None:
        self._reader = reader

    def compile(self) -> Identifiers:
        # Локальный контекст компиляции — не мутирует состояние экземпляра.
        by_name: dict[str, Identifier] = {}
        todo: dict[str, str] = {}     # составные правила, ещё не разрешённые
        busy: set[str] = set()         # стек рекурсии для обнаружения циклов

        # 1. Загружаем захардкоженные примитивы.
        for name, rx in self._HARDCODED.items():
            by_name[name] = Identifier(name, rx)

        # 2. Читаем таблицу — примитивы и todo.
        table = self._reader.table(TableKind.IDENTIFIERS)

        for i, row in enumerate(table):
            where = f"{self._reader.label}, строка {i + 1}"
            name = self._ident_name(row.get(COL_IDENTIFIER), where)

            if name in self._HARDCODED:
                raise FormatError(f"{where}: «{name}» — захардкоженный примитив, не задаётся в таблице")

            rule = row.get(COL_RULE).strip("`")

            if not rule:
                raise FormatError(f"{where}: пустое «Правило»")

            if PLACEHOLDER.search(rule):
                todo[name] = rule
            elif re.fullmatch(r"[^^<>]+", rule):
                by_name[name] = Identifier(name, groupsafe(rule))
            else:
                raise FormatError(f"{where}: «{name}» — не примитив и не ссылка на идентификаторы")

        # 3. Вложенные функции — рекурсивное разрешение через замыкание.

        def resolve(name: str) -> str:
            """Идентификатор по имени: мемоизация, цикл — ошибка."""
            if name in by_name:
                return by_name[name].rx

            if name not in todo:
                raise FormatError(f"{self._reader.label}, «{name}»: идентификатора нет в таблице")

            if name in busy:
                raise FormatError(f"{self._reader.label}: цикл в правилах у `<{name}>`")

            busy.add(name)

            capturing, names = _expand(todo[name], capture=True, first=True)
            by_name[name] = Identifier(name, groupsafe(capturing), capturing, names)

            busy.discard(name)

            return by_name[name].rx

        def _expand(rule: str, capture: bool, first: bool) -> tuple[str, list[str]]:
            """Правило → (capturing_regex, names).

            При `capture=True` первый placeholder — `(...)`, остальные — `(?:...)`.
            """
            out: list[str] = []
            names: list[str] = []
            pos = 0

            for placeholder in PLACEHOLDER.finditer(rule):
                out.append(re.escape(rule[pos:placeholder.start()]))
                name = placeholder.group(1)

                if capture and first:
                    out.append(f"({resolve(name)})")
                    first = False
                else:
                    out.append(f"(?:{resolve(name)})")

                names.append(name)
                pos = placeholder.end()

            out.append(re.escape(rule[pos:]))

            return "".join(out), names

        # 4. Разрешаем составные правила.
        for name in todo:
            resolve(name)

        return Identifiers(by_name=by_name)

    @staticmethod
    def _ident_name(cell: str, where: str) -> str:
        m = re.fullmatch(r"`<([^<>]+)>`", cell.strip())

        if not m:
            raise FormatError(f"{where}: идентификатор — «`<имя>`», а не «{cell}»")

        return m.group(1)
