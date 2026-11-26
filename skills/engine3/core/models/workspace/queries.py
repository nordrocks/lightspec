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

    # Выбранный рабочий объект.
    object: ObjectNode
    # Его собственное дерево без независимых потомков с ID.
    content: PartSyntax[PropertySyntax]
    # Непосредственные независимые дети.
    children: tuple[ObjectNode, ...]
    # Markdown собственной версии для вывода и поиска.
    text: str
    # Является ли объект удалённым в выбранном состоянии.
    removed: bool = False


@dataclass(frozen=True)
class SearchHit:
    """Найденный объект, готовая ссылка на него и короткий фрагмент совпадения."""

    # Найденный живой объект.
    object: ObjectNode
    # Готовая ref-ссылка на найденный объект.
    reference: ReferenceSyntax
    # Короткий фрагмент собственного текста вокруг совпадения.
    snippet: str


@dataclass(frozen=True)
class SearchPage:
    """Страница поиска; next_offset продолжает тот же запрос и фильтры."""

    # Результаты текущей страницы в стабильном порядке.
    items: tuple[SearchHit, ...]
    # Смещение следующей страницы; None, если результаты закончились.
    next_offset: int | None = None


@dataclass(frozen=True)
class ContextCursor:
    """Продолжение выбранного обхода графа, привязанное к конкретному снимку.

    Порядок объектов уже вычислен BFS с устранением повторов; offset задаёт
    следующую порцию. Это внутренний Python-контракт, не формат токена CLI.
    """

    # То же состояние, для которого начат обход.
    view: WorkspaceView
    # Полный порядок обхода, вычисленный при первом запросе.
    identifiers: tuple[str, ...]
    # Связи выбранного обхода.
    relations: tuple[Relation, ...]
    # Позиция следующего объекта в identifiers.
    offset: int
    # Разрешена ли выдача удалённых узлов.
    include_removed: bool = False


@dataclass(frozen=True)
class ContextPage:
    """Порция контекста с явным продолжением при ограничении объёма.

    Если один объект больше бюджета, он не обрезается: required_characters
    сообщает нужный размер, а курсор остаётся на этом объекте.
    """

    # Целые объекты, поместившиеся в бюджет страницы.
    objects: tuple[ObjectContent, ...]
    # Связи объектов этой страницы.
    relations: tuple[Relation, ...]
    # Продолжение обхода; None при завершении.
    cursor: ContextCursor | None = None
    # Бюджет для следующего целого объекта, если он не поместился.
    required_characters: int | None = None

    @property
    def incomplete(self) -> bool:
        return self.cursor is not None
