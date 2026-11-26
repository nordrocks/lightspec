"""Сущности, виды ссылок и привязка идентификаторов: formats/entities.md.

Якорь таблицы — сущность, от неё: машинная роль (Role), вид ссылки (Ref),
идентификатор имени узла (Id), путь, формат, поведение в дельте (Delta). Виды ссылок
и entity → id компилируются из тех же строк. Роли — литералы грамматики самой таблицы.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

from .format_decl import FormatReader, FormatError
from .idents import Identifier, Identifiers
from .table import TableKind
from .templates import template_rx
from .utils import backtick

# Колонки таблицы Entities.
COL_ENTITY = "Entity"
COL_ROLE = "Role"
COL_REF = "Ref"
COL_IDENT = "Id"
COL_PATH = "Path"
COL_FORMAT = "Format"
COL_DELTA = "Delta"


class EntityDelta(str, Enum):
    """Значения колонки Delta: что является частью в delta/."""

    WHOLE = "file"
    PARTS = "parts"


class EntityRole(str, Enum):
    """Машинные роли: какие колонки обязательны — из роли, не заполнено — ошибка."""

    MAIN = "main"
    FEATURE_FILE = "feature-file"
    FOLDER = "folder"
    ANCHOR = "anchor"
    FORMAT = "format"
    CONCEPT = "concept"

    @classmethod
    def _required(cls, role: str) -> tuple[str, ...]:
        return {
            "main": (COL_PATH, COL_FORMAT, COL_DELTA),
            "feature-file": (COL_PATH, COL_FORMAT),
            "folder": (COL_PATH,),
            "anchor": (),
            "format": (COL_FORMAT,),
            "concept": (),
        }[role]

    def required(self, where: str, path: str, fmt: str, delta: str) -> None:
        """Проверка: обязательные колонки заполнены."""
        _map: dict[str, str] = {COL_PATH: path, COL_FORMAT: fmt, COL_DELTA: delta}

        for col in self._required(self.value):
            if not _map[col]:
                raise FormatError(f"{where}: у {self.value} — пусто в «{col}»")


ROLES = tuple(EntityRole)


@dataclass(frozen=True)
class Ref:
    """Ссылка: вид и идентификатор. `req:auth-007`."""

    kind: str
    ident: str

    def __str__(self) -> str:
        return f"{self.kind}:{self.ident}"


@dataclass(frozen=True)
class Entity:
    """Строка таблицы entities.md."""

    name: str
    role: EntityRole
    ref: Ref | None
    path: str
    format: str
    delta: str
    pattern: "re.Pattern[str] | None" = None


@dataclass(frozen=True)
class Entities:
    """Скомпилированный реестр сущностей (данные, не сервис)."""

    by_name: dict[str, Entity]  # entity → Entity


@dataclass(frozen=True)
class Location:
    """Место файла: путь от specs/, сущность, стартовый символ грамматики."""

    rel: str
    entity: str
    start: str                   # стартовый символ: file или delta-file
    main_rel: str | None = None  # путь от main/: у файлов main и delta
    feature: str | None = None   # ID фичи: у файлов фичи


class EntitiesCompiler:
    """Компилирует сущности и виды ссылок из formats/entities.md.

    Зависимости — через конструктор: FormatReader (источник) и Identifiers (реестр id).
    """

    def __init__(self, reader: FormatReader, idents: Identifiers) -> None:
        self._reader = reader
        self._idents = idents

    def compile(self) -> Entities:
        # Локальный контекст компиляции — не мутирует состояние экземпляра.
        by_name: dict[str, Entity] = {}
        seen: set[str] = set()

        # 1. Читаем таблицу.
        table = self._reader.table(TableKind.ENTITIES)

        for i, row in enumerate(table):
            where = f"{self._reader.label}, строка {i + 1}"
            entity = row.get(COL_ENTITY)
            role_str = row.get(COL_ROLE)
            ref = row.get(COL_REF)
            ident = row.get(COL_IDENT)
            path = backtick(row.get(COL_PATH))
            fmt = row.get(COL_FORMAT)
            delta = row.get(COL_DELTA)

            # Валидация сущности.
            if not entity:
                raise FormatError(f"{where}: пустой «{COL_ENTITY}»")

            if entity in seen:
                raise FormatError(f"{where}: сущность «{entity}» повторяется")

            seen.add(entity)

            # Роль — enum, строка из markdown → EntityRole.
            try:
                role = EntityRole(role_str)
            except ValueError:
                raise FormatError(f"{where}: роль «{role_str}» не из {', '.join(r.value for r in ROLES)}")

            # Валидация вида ссылки и идентификатора.
            ref_obj: Ref | None = None

            if ref:
                if not ident:
                    raise FormatError(f"{where}: у вида «{ref}:» пустой «{COL_IDENT}»")

                if not re.fullmatch(r"[a-z]+", ref):
                    raise FormatError(f"{where}: вид ссылки — `feature:`, а не «{ref}»")

                if ident not in self._idents.by_name:
                    raise FormatError(f"{where}: идентификатора `<{ident}>` нет в formats/idents.md")

                ref_obj = Ref(ref, ident)

            elif ident:
                raise FormatError(f"{where}: «{COL_IDENT}» без «{COL_REF}»")

            # Обязательные колонки по роли.
            role.required(where, path, fmt, delta)

            # Роли без Path/Format — записываем и переходим к следующей.
            if role not in (EntityRole.MAIN, EntityRole.FEATURE_FILE):
                by_name[entity] = Entity(entity, role, ref_obj, path, fmt, delta)
                continue

            # Compile path pattern.
            compiled_pattern = self._compile_path(where, role, path, delta)

            by_name[entity] = Entity(entity, role, ref_obj, path, fmt, delta, compiled_pattern)

        # 2. Сборка результата.
        return Entities(by_name=by_name)

    def _compile_path(
        self, where: str, role: EntityRole, path: str, delta: str,
    ) -> "re.Pattern[str] | None":
        """Compile path pattern: main и feature-file → regex из шаблона."""
        if role == EntityRole.MAIN:
            if delta not in (EntityDelta.PARTS.value, EntityDelta.WHOLE.value):
                raise FormatError(f"{where}: «{COL_DELTA}» у main — `parts` или `file`")

        rx = template_rx(path, self._path_group(where)).rx

        return re.compile(rx)

    def _path_group(self, where: str) -> Callable[[str], str]:
        """Вставка для `<placeholder>` пути: именованная группа идентификатора."""
        used: set[str] = set()

        def group(name: str) -> str:
            if name not in self._idents.by_name:
                raise FormatError(f"{where}: идентификатора `<{name}>` нет в formats/idents.md")

            if name in used:
                raise FormatError(f"{where}: `<{name}>` в пути дважды")

            used.add(name)

            return f"(?P<{name.replace('-', '_')}>{self._idents.by_name[name].rx})"

        return group
