"""Входные документы и свидетельства идентичности для Workspace."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

from ..common.source import Span
from ..common.builtins import ChangeKind
from ..syntax.trees import DocumentSyntax, PartSyntax, PropertySyntax


@dataclass(frozen=True)
class DocumentInput:
    """Полное дерево и логическое расположение; path не открывается как файл.

    В views передаются полные документы; сырое дерево delta передаётся
    отдельно через HistoryInput. Материализацию результата выполнит слой delta.
    Одно дерево можно использовать в нескольких
    состояниях, если оно не менялось. После сборки индексов AST считается
    доступным только для чтения; при правке требуется пересборка Workspace.
    """

    path: str
    tree: DocumentSyntax
    # Явные исходные узлы для проекции, построенной самим ядром. Это не
    # эвристика по пути/содержимому: собственные данные общего узла проверяются.
    origins: Mapping[str, PartSyntax[PropertySyntax]] = field(default_factory=dict)


@dataclass(frozen=True)
class IdentityDeclaration:
    """Свидетельство истории для индекса идентичности, а не команда применения delta.

    feature — ID фичи записи, previous — источник исходной версии для
    MODIFIED/MOVE/REMOVED. ADDED обозначает создание. Из raw delta эти данные
    извлекаются отдельно, без полной проверки матрицы и применения изменений.
    path/span сохраняют место свидетельства для диагностики коллизий.
    """

    identifier: str
    change: ChangeKind
    feature: str
    previous: str | None = None
    path: str = ""
    span: Span | None = None


@dataclass(frozen=True)
class HistoryInput:
    """Разобранная активная/архивная delta и ID содержащей её фичи.

    Для индекса извлекаются только свидетельства идентичности. Полная
    проверка операций, Parent, базы и применение дерева — следующий этап.
    Дерево хранится в Workspace, но не подмешивается в действующие объекты.
    """

    feature: str
    document: DocumentInput
