"""Типы значений и схемы форматов из таблиц ``Registry``.

Допустимые значения enum перечисляются прямо в ``enum(…)`` свойства. Ошибка
источника — FormatError из format_decl.py.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import NamedTuple

from .entities import Entities
from .format_decl import CODE, FormatReader, FormatError
from .idents import Identifiers
from .table import TableKind
from .templates import PLACEHOLDER, template_rx


@dataclass(frozen=True)
class Checker:
    """Тип значения свойства — литерал грамматики из колонки Type: declarations."""

    kind: str                                  # text | path | ref | list | enum
    kinds: tuple[str, ...] = ()                # ref(kind) / ref_list(kind, …)
    values: tuple[str, ...] = ()               # enum(values)

    @property
    def ref_kinds(self) -> tuple[str, ...]:
        return self.kinds


@dataclass(frozen=True)
class PropDecl:
    """Свойство части в «Registry»: обязательность применима только при выполненных
    Depends.
    """

    name: str
    type: Checker
    required: bool
    depends: tuple[tuple[str, tuple[str, ...]], ...] = ()  # (свойство, значения); AND между парами


@dataclass
class Template:
    """Шаблон заголовка: `## <req-id>: <название>`."""

    text: str
    level: int
    rx: "re.Pattern[str]"
    idents: list[str]  # идентификатор каждой группы, "" — любой текст
    named: bool        # начинается с идентификатора: он — имя части

    def match(self, title: str) -> list[tuple[str, str]] | None:
        """[(идентификатор, значение)] заголовка. None — заголовок не по шаблону."""
        m = self.rx.fullmatch(title)

        if m is None:
            return None

        return [(i, v) for i, v in zip(self.idents, m.groups()) if i]


@dataclass
class Row:
    """Строка заголовка «Registry» или строка её свойства/раздела — один класс."""

    label: str
    templates: list[Template]
    required: bool
    only_sections: bool
    index: int
    depends: tuple[tuple[str, tuple[str, ...]], ...] = ()   # разделы: из колонки Depends
    props: list[PropDecl] = field(default_factory=list)
    sections: list[Row] = field(default_factory=list)

    @property
    def level(self) -> int:
        return self.templates[0].level

    @property
    def text(self) -> str:
        return " или ".join(f"`{t.text}`" for t in self.templates)

    @property
    def repeat(self) -> bool:
        return any(t.idents for t in self.templates)

    def match(self, title: str) -> tuple[Template, list[tuple[str, str]]] | None:
        for t in self.templates:
            found = t.match(title)

            if found is not None:
                return t, found

        return None

    def name(self, title: str) -> str:
        """Имя части: идентификатор, с которого начинается шаблон, иначе заголовок
        целиком.
        """
        found = self.match(title)

        if found and found[0].named and found[1]:
            return found[1][0][1]

        return title


@dataclass
class Schema:
    format: str
    header: Row | None
    blocks: list[Row]

    def rows(self) -> list[Row]:
        out = [self.header] if self.header else []

        for b in self.blocks:
            out += [b, *b.sections]

        return out

    def block_row(self, title: str) -> Row | None:
        return next((r for r in self.blocks if r.match(title)), None)

    def block_name(self, title: str) -> str:
        row = self.block_row(title)

        return row.name(title) if row else title


ONLY_SECTIONS = "only sections"


@dataclass(frozen=True)
class Schemas:
    """Скомпилированные схемы (данные, не сервис). by_entity — по сущности."""

    by_entity: dict[str, Schema]
    names: dict[str, Checker]        # имя свойства → тип: одно имя — один тип во всех форматах
    owners: dict[str, str]           # имя → первый владелец: formats/plan.md, «Task»
    ref_props: dict[str, tuple[str, ...]]


class Decl(NamedTuple):
    """Свойство с контекстом объявления: имя, тип, владелец, файл формата."""

    name: str
    checker: Checker
    owner: str
    file_name: str


def _checker(cell: str, where: str) -> Checker:
    """Литерал типа: text | path | ref(kind) | ref_list(kind, …) | enum(values)."""
    text = cell.strip().strip("`").strip()

    # ref_list(kind1, kind2, …) — список ссылок на один из видов
    m = re.fullmatch(r"ref_list\(([^)]*)\)", text)

    if m:
        kinds_ = tuple(k.strip() for k in m.group(1).split(",") if k.strip())

        if not kinds_:
            raise FormatError(f"{where}: «{cell}» — пустой ref_list()")

        return Checker("ref_list", kinds=kinds_)

    # ref(kind) — одна ссылка на вид
    m = re.fullmatch(r"ref\(([^)]*)\)", text)

    if m:
        kinds_ = tuple(k.strip() for k in m.group(1).split(",") if k.strip())

        if not kinds_:
            raise FormatError(f"{where}: «{cell}» — пустой ref()")

        return Checker("ref", kinds=kinds_)

    m = re.fullmatch(r"enum\(([^)]*)\)", text)

    if m:
        values = tuple(v.strip() for v in m.group(1).split(",") if v.strip())

        if not values:
            raise FormatError(f"{where}: «{cell}» — пустой enum()")

        return Checker("enum", values=values)

    if text in ("text", "path"):
        return Checker(text)

    raise FormatError(f"{where}: тип «{cell}» — не литерал: text, path, ref(…), ref_list(…), enum(…)")


def _required(cell: str, where: str) -> bool:
    if cell == "yes":
        return True

    if cell == "no" or cell.startswith("if "):
        return False

    raise FormatError(f"{where}: «Required» — `yes`, `no` или `if <условие>`, а не «{cell}»")


def _depends(cell: str, where: str) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """Колонка Depends: `Type: operation, event`; пары через `;` — AND, значения — OR."""
    text = cell.strip().strip("`").strip()

    if text in ("", "—"):
        return ()

    out = []

    for cond in text.split(";"):
        prop, sep, values = cond.partition(":")

        if not sep or not prop.strip():
            raise FormatError(f"{where}: «{cell}» — Depends: `Свойство: значения[; …]`")

        vals = tuple(v.strip() for v in values.split(",") if v.strip())

        if not vals:
            raise FormatError(f"{where}: «{cell}» — у Depends пустые значения")

        out.append((prop.strip(), vals))

    return tuple(out)


class SchemasCompiler:
    """Компилирует схемы форматов из их ``Registry``.

    Зависимости — через конструктор: FormatReader каждого файла формата,
    Identifiers и Entities (шаблоны заголовков и пути форматов).
    """

    def __init__(self, readers: dict[str, FormatReader], idents: Identifiers,
                 entities: Entities) -> None:
        self._readers = readers
        self._idents = idents
        self._entities = entities

    def compile(self) -> Schemas:
        by_entity: dict[str, Schema] = {}
        names: dict[str, Checker] = {}
        owners: dict[str, str] = {}
        declared: list[Decl] = []

        for entity, file_name in {e.name: e.format for e in self._entities.by_name.values() if e.format}.items():
            reader = self._readers[file_name]

            parts = reader.table(TableKind.PARTS)

            header, blocks = self._structure(reader)
            by_entity[entity] = Schema(file_name, header, blocks)

            for row in by_entity[entity].rows():
                if row is None:
                    continue

                owner = f"formats/{file_name}, «{row.label}»"

                for prop in row.props:
                    declared.append(Decl(prop.name, prop.type, owner, file_name))

        for decl in declared:
            if decl.name in names and names[decl.name] != decl.checker:
                raise FormatError(f"{decl.owner}: «{decl.name}:» — тип не совпадает с «{owners[decl.name]}»")

            names.setdefault(decl.name, decl.checker)
            owners.setdefault(decl.name, decl.owner)

        ref_props: dict[str, tuple[str, ...]] = {}

        for name, checker in names.items():
            if checker.kind in ("ref", "ref_list"):
                ref_props[name] = checker.kinds

        return Schemas(by_entity, names, owners, ref_props)

    def _template(self, text: str, where: str) -> Template:
        m = re.fullmatch(r"(#{1,3}) (.+)", text)

        if not m:
            raise FormatError(f"{where}: шаблон «{text}» — не заголовок `#`–`###`")

        body = m.group(2)
        rx, names = template_rx(
            body, lambda name: f"({self._idents.by_name[name].rx})" if name in self._idents.by_name else None)
        first = PLACEHOLDER.search(body)  # первый слева: не обязан начинать шаблон

        return Template(text, len(m.group(1)), re.compile(rx), names,
                        bool(first) and first.group(1) in self._idents.by_name)

    def _structure(self, reader: FormatReader) -> tuple[Row | None, list[Row]]:

        parts = reader.table(TableKind.PARTS)
        properties = reader.table(TableKind.PROPERTIES)

        if "Heading" not in parts.columns:
            raise FormatError(f"{reader.label}, «Registry», «Parts»: нет колонки «Heading»")

        by_label: dict[str, Row] = {}
        header: Row | None = None
        blocks: list[Row] = []

        for i, cells in enumerate(parts):
            where = f"{reader.label}, «Registry», строка {i + 1}"
            templates = [self._template(t, where) for t in CODE.findall(cells.get("Heading"))]
            part_row = Row(cells.get("Part"), templates, _required(cells.get("Required"), where),
                       cells.get("Note").startswith(ONLY_SECTIONS), i,
                       _depends(cells.get("Depends"), where))

            if not templates or len({t.level for t in templates}) > 1:
                raise FormatError(f"{where}: в «Heading» нет шаблона или у вариантов разный уровень")

            by_label[part_row.label] = part_row

            if part_row.level == 1:
                header = part_row
            elif part_row.level == 2:
                blocks.append(part_row)
            elif blocks:
                blocks[-1].sections.append(part_row)
            else:
                raise FormatError(f"{where}: раздел `###` до первого блока `##`")

        for i, cells in enumerate(properties):
            where = f"{reader.label}, «Registry», свойства, строка {i + 1}"
            label, prop = cells.get("Part"), cells.get("Property")

            if not prop or cells.get("Type") in ("",):
                continue  # свойство без типа — документация, машинного чекера нет

            if label not in by_label:
                raise FormatError(f"{where}: части «{label}» нет в таблице частей")

            m = re.fullmatch(r"`([^`]+):`", prop)

            if not m:
                raise FormatError(f"{where}: свойство «{prop}» — не `<Имя>:`")

            by_label[label].props.append(
                PropDecl(m.group(1), _checker(cells.get("Type"), where),
                         _required(cells.get("Required"), where),
                         _depends(cells.get("Depends"), where)))

        return header, blocks
