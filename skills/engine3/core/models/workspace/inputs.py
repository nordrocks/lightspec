"""Входные документы и свидетельства идентичности для Workspace."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

from ..common.builtins import ChangeKind
from ..common.source import Span
from ..syntax.trees import DocumentSyntax, PartSyntax, PropertySyntax


@dataclass(frozen=True)
class DocumentInput:
    """Полное дерево и логическое расположение; path не открывается как файл.

    В views передаются полные документы; сырое дерево delta передаётся
    отдельно через DeltaInput. Материализацию результата выполнит слой delta.
    Одно дерево можно использовать в нескольких
    состояниях, если оно не менялось. После сборки индексов AST считается
    доступным только для чтения; при правке требуется пересборка Workspace.
    """

    # Логический путь в собираемом состоянии; файл по нему не открывается.
    path: str
    # Полное дерево документа, используемое только для чтения.
    tree: DocumentSyntax
    # Явные исходные узлы для проекции, построенной самим ядром. Это не
    # эвристика по пути/содержимому: собственные данные общего узла проверяются.
    origins: Mapping[str, PartSyntax[PropertySyntax]] = field(default_factory=dict)


@dataclass(frozen=True)
class IdentityDeclaration:
    """Адресованный ID и вид операции для учёта занятости, а не команда применения.

    feature — ID фичи записи. Только ADDED считается независимым созданием;
    остальные записи также занимают ID. Raw delta читается без применения
    операций и без проверки исторических цепочек.
    path/span сохраняют место свидетельства для диагностики коллизий.
    """

    # ID, который занимает место в общем пространстве проекта.
    identifier: str
    # Вид записи; только ADDED доказывает независимое создание.
    change: ChangeKind
    # ID фичи, которой принадлежит свидетельство.
    feature: str
    # Путь свидетельства для диагностики; пустой, если неизвестен.
    path: str = ""
    # Диапазон исходного текста; None у узла без исходной записи.
    span: Span | None = None


@dataclass(frozen=True)
class DeltaInput:
    """Разобранная активная/архивная delta и ID содержащей её фичи.

    Для индекса извлекаются только свидетельства идентичности. Полная
    проверка активных операций и применение дерева — следующий этап.
    Дерево хранится в Workspace, но не подмешивается в действующие объекты.
    """

    # ID фичи, содержащей этот файл delta.
    feature: str
    # Разобранный файл; здесь операции ещё не применяются.
    document: DocumentInput
