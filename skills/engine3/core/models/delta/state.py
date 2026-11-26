"""Собственные версии объектов при apply(T, D) и проверенный результат."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

from ..common.builtins import ChangeKind
from ..common.diagnostics import Diagnostic
from ..formats.schemas import PartSchema
from ..syntax.trees import PartSyntax, PropertySyntax
from ..workspace.state import ObjectNode, Workspace
from .changes import DeltaBatch


@dataclass(frozen=True)
class ObjectVersion:
    """Собственная версия без вложенных ID: данные, тип, Parent и размещение.

    Поля:
        content — собственное дерево без независимых потомков с ID.
        parent_id — ближайший адресуемый родитель.
        path — путь документа в main.
        source — ID фичи происхождения версии, не хеш или ревизия.
        order — порядок сборки, не история версий.
        change — операция текущего применения, включая каскад REMOVED.

    Старые объекты сохраняют относительный порядок.
    Новые объекты приходят в порядке записей delta.
    """

    # Неизменяемая идентичность собственной версии.
    identifier: str
    # Формат знаний, которому принадлежит объект.
    format: str
    # Объявление адресуемой части в схеме.
    schema: PartSchema
    # Собственное дерево без независимых потомков с ID.
    content: PartSyntax[PropertySyntax]
    # Ближайший адресуемый родитель; None для документа.
    parent_id: str | None
    # Текущий путь документа относительно main.
    path: str
    # ID фичи происхождения собственной версии, не ревизия или хеш.
    source: str | None
    # Ранг сборки среди соседей; не номер версии.
    order: int
    # Отметка текущего применения; None для незатронутого объекта.
    change: ChangeKind | None = None


@dataclass
class DeltaResult:
    """Отдельный проверенный результат с единым индексом рабочих узлов.

    Служебные данные остаются в batch, main-проекция не меняет исходную delta.
    При ошибке workspace=None, исходный Workspace полностью сохраняется.
    """

    # Полностью проверенное состояние либо None при ошибке.
    workspace: Workspace | None
    # Пакет, из которого получен результат; может отсутствовать при отказе.
    batch: DeltaBatch | None = None
    # Ошибки в порядке обнаружения; пустой список при успехе.
    diagnostics: list[Diagnostic] = field(default_factory=list)

    @property
    def removed(self) -> Mapping[str, ObjectNode]:
        if self.workspace is None or self.batch is None:
            return {}

        return self.workspace.views[self.batch.feature].removed

    @property
    def ok(self) -> bool:
        return self.workspace is not None and not self.diagnostics
