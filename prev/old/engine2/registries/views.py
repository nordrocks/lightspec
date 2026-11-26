"""Вьюхи реестров: конкретные сервисы над Registries.

Каждая вьюха — обёртка над скомпилированными данными с механикой поиска
(ссылки в тексте, матчинг путей, значения enum'ов). Состояние производное:
сервисы безопасно переиспользовать.
"""

from __future__ import annotations

import re

from ..core.syntax import DELTA_FILE, FILE
from .compile import Registries
from .entities import Entity, EntityDelta, EntityRole, Location, Ref
from .idents import Identifier


class IdentifiersView:
    """Идентификаторы и ссылки: поиск по правилам, составные, ссылки в тексте."""

    def __init__(self, registries: Registries) -> None:
        self._by_name = registries.idents.by_name
        self._ref_format = self._build_ref_format(registries.entities.by_name)
        # Перед видом — не буква, цифра, `_`, `-`, `.`, `/`, `:`. Идентификатор —
        # самый длинный по правилу. Компилируется один раз на экземпляр.
        self._text_refs: list[tuple[str, re.Pattern[str]]] = []

        for kind, names in self._ref_format.items():
            patterns = "|".join(f"(?:{self._by_name[n].rx})" for n in names)
            rx = re.compile(r"(?<![\w:/.-])" + kind + r":(" + patterns + r")")
            self._text_refs.append((kind, rx))

    @staticmethod
    def _build_ref_format(by_name: dict) -> dict[str, tuple[str, ...]]:
        result: dict[str, list[str]] = {}

        for e in by_name.values():
            if e.ref:
                result.setdefault(e.ref.kind, []).append(e.ref.ident)

        return {k: tuple(dict.fromkeys(v)) for k, v in result.items()}

    @property
    def by_name(self) -> dict[str, Identifier]:
        return self._by_name

    @property
    def ref_format(self) -> dict[str, tuple[str, ...]]:
        return self._ref_format

    @property
    def rx(self) -> dict[str, str]:
        """Имя идентификатора → regex: для компиляции паттернов (Form.task)."""
        return {name: ident.rx for name, ident in self._by_name.items()}

    def is_ident(self, ident: Identifier, value: str) -> bool:
        return re.fullmatch(ident.rx, value) is not None

    def components(self, ident: Identifier, value: str) -> dict[str, str]:
        out = {ident.name: value}

        if ident.capturing:
            m = re.fullmatch(ident.capturing, value)

            if m:
                out.update(zip(ident.names, m.groups()))

        return out

    def find_refs(self, text: str) -> list[Ref]:
        found: list[tuple[int, Ref]] = []

        for kind, rx in self._text_refs:
            for m in rx.finditer(text):
                found.append((m.start(), Ref(kind, m.group(1))))

        return [ref for _, ref in sorted(found, key=lambda x: x[0])]

    def prop_idents(self, value: str | None) -> list[str]:
        out = []

        for item in self.split_list(value):
            kind, sep, ident = item.partition(":")
            out.append(ident if sep and kind in self._ref_format else item)

        return out


class EntitiesView:
    """Сущности и виды ссылок: таблица entities.md как данные."""

    def __init__(self, registries: Registries) -> None:
        self._by_name = registries.entities.by_name

    @property
    def by_name(self) -> dict[str, Entity]:
        return self._by_name

    @property
    def main(self) -> list[Entity]:
        return [e for e in self._by_name.values() if e.pattern is not None]

    @property
    def feature_files(self) -> dict[str, str]:
        return {e.path.rsplit("/", 1)[-1]: e.name
                for e in self._by_name.values() if e.role == EntityRole.FEATURE_FILE}

    @property
    def ref_format(self) -> dict[str, tuple[str, ...]]:
        result: dict[str, list[str]] = {}

        for e in self._by_name.values():
            if e.ref:
                result.setdefault(e.ref.kind, []).append(e.ref.ident)

        return {k: tuple(dict.fromkeys(v)) for k, v in result.items()}

    @property
    def kind_entities(self) -> dict[str, tuple[str, ...]]:
        result: dict[str, list[str]] = {}

        for e in self._by_name.values():
            if e.ref:
                result.setdefault(e.ref.kind, []).append(e.name)

        return {k: tuple(v) for k, v in result.items()}

    @property
    def roles(self) -> dict[str, str]:
        return {e.name: e.role for e in self._by_name.values()}

    @property
    def delta(self) -> dict[str, str]:
        return {e.name: e.delta for e in self._by_name.values() if e.delta}


class PathsView:
    """Пути файлов: матчинг относительно specs/ и main/, идентификаторы из путей."""

    def __init__(self, entities: EntitiesView, idents: IdentifiersView) -> None:
        self._entities = entities
        self._idents = idents

    def main_entity(self, main_rel: str) -> str | None:
        """Сущность файла по пути от main/."""
        for e in self._entities.main:
            if e.pattern is not None and e.pattern.fullmatch(main_rel):
                return e.name

        return None

    def main_bind(self, main_rel: str) -> dict[str, str]:
        """Идентификаторы пути от main/."""
        for e in self._entities.main:
            if e.pattern is None:
                continue

            m = e.pattern.fullmatch(main_rel)

            if m:
                return {k.replace("_", "-"): v for k, v in m.groupdict().items() if v is not None}

        return {}

    def locate(self, rel: str) -> Location | None:
        """Путь от specs/ → место файла. None — путь не по правилам."""
        if rel.startswith("main/"):
            entity = self.main_entity(rel[5:])

            return Location(rel, entity, FILE, rel[5:]) if entity else None

        feature_rx = self._idents.by_name["feature-id"].rx
        feature_rel = re.fullmatch(rf"(?:new|archive)/({feature_rx})/(.+)", rel)

        if not feature_rel:
            return None

        feature, rest = feature_rel.groups()

        if rest in self._entities.feature_files:
            return Location(rel, self._entities.feature_files[rest], FILE, feature=feature)

        if rest.startswith("delta/"):
            entity = self.main_entity(rest[6:])

            if entity:
                whole = self._entities.delta.get(entity) == EntityDelta.WHOLE.value

                return Location(rel, entity, FILE if whole else DELTA_FILE, rest[6:], feature)

        return None

    def bind(self, loc: Location) -> dict[str, str]:
        """Идентификаторы из пути файла: с ними сверяются заголовки."""
        if loc.main_rel is not None:
            return self.main_bind(loc.main_rel)

        return {"feature-id": loc.feature} if loc.feature else {}


class SchemasView:
    """Схемы форматов: Schema по сущности, типы свойств, enum-значения."""

    def __init__(self, registries: Registries) -> None:
        self._by_entity = registries.schemas.by_entity
        self._names = registries.schemas.names
        self._ref_props = registries.schemas.ref_props

    def load(self, entity: str):
        """Схема сущности. Нет схемы — KeyError (сущность не известна реестру)."""
        return self._by_entity[entity]

    @property
    def names(self):
        return self._names

    @property
    def ref_props(self) -> dict[str, tuple[str, ...]]:
        return self._ref_props

    def values(self, name: str) -> tuple[str, ...] | None:
        """Значения enum-свойства. Не enum — ``None``."""
        checker = self._names.get(name)

        if checker is None or checker.kind != "enum":
            return None

        return checker.values
