"""Результаты запросов и продолжения ограниченной выдачи."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, TypeAlias

from ..syntax.trees import PartSyntax, PropertySyntax
from ..syntax.values import ReferenceSyntax
from .state import ObjectNode, Relation, WorkspaceView


Direction: TypeAlias = Literal["outgoing", "incoming", "both"]


@dataclass(frozen=True)
class ObjectContent:
    """Представление собственной версии: часть без вложенных независимых объектов.

    content — проекция AST для выдачи, children перечисляет ближайшие вложенные
    объекты с ID отдельно. Узлы свойств/тела исходника не изменяются.
    text — готовое Markdown-представление этой проекции.
    removed=True означает явно запрошенный анализ удаляемого объекта.
    """

    object: ObjectNode
    content: PartSyntax[PropertySyntax]
    children: tuple[ObjectNode, ...]
    text: str
    removed: bool = False


@dataclass(frozen=True)
class SearchHit:
    """Найденный объект, готовая ссылка на него и короткий фрагмент совпадения."""

    object: ObjectNode
    reference: ReferenceSyntax
    snippet: str


@dataclass(frozen=True)
class SearchPage:
    """Страница поиска; next_offset продолжает тот же запрос и фильтры."""

    items: tuple[SearchHit, ...]
    next_offset: int | None = None


@dataclass(frozen=True)
class ContextCursor:
    """Продолжение выбранного обхода графа, привязанное к конкретному снимку.

    Порядок объектов уже вычислен BFS с устранением повторов; offset задаёт
    следующую порцию. Это внутренний Python-контракт, не формат токена CLI.
    """

    view: WorkspaceView
    identifiers: tuple[str, ...]
    relations: tuple[Relation, ...]
    offset: int
    include_removed: bool = False


@dataclass(frozen=True)
class ContextPage:
    """Порция контекста с явным продолжением при ограничении объёма.

    Если один объект больше бюджета, он не обрезается: required_characters
    сообщает нужный размер, а курсор остаётся на этом объекте.
    """

    objects: tuple[ObjectContent, ...]
    relations: tuple[Relation, ...]
    cursor: ContextCursor | None = None
    required_characters: int | None = None

    @property
    def incomplete(self) -> bool:
        return self.cursor is not None
