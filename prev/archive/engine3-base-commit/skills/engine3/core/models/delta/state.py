"""Исходная база, рабочие версии объектов и результат применения."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

from ..common.diagnostics import Diagnostic
from ..common.builtins import ChangeKind
from ..formats.schemas import PartSchema
from ..syntax.trees import PartSyntax, PropertySyntax
from ..workspace.state import ObjectNode, Workspace, WorkspaceView
from .changes import DeltaBatch


@dataclass(frozen=True)
class BaseSnapshot:
    """Точная исходная база и полный SHA, подготовленные агентом средствами Git.

    Движок сверяет SHA с Base-commit spec; соответствие деревьев реальному
    коммиту обеспечивает вызывающая сторона. Git ядром не вызывается.
    """

    view: WorkspaceView
    commit: str


@dataclass(frozen=True)
class ObjectVersion:
    """Собственная версия без вложенных ID: данные, тип, Parent и размещение.

    order нужен для сборки текущего результата, но не сравнения истории.
    change хранит операцию текущего применения, включая каскад REMOVED.
    deleted_by сохраняет прежний протокол завершённой истории до шага 4.
    """

    identifier: str
    format: str
    schema: PartSchema
    content: PartSyntax[PropertySyntax]
    parent_id: str | None
    path: str
    source: str | None
    order: int
    deleted_by: str | None = None
    change: ChangeKind | None = None


@dataclass
class DeltaResult:
    """Отдельный проверенный результат с единым индексом рабочих узлов.

    Служебные данные остаются в batch, main-проекция не меняет исходную delta.
    При ошибке workspace=None, исходный Workspace полностью сохраняется.
    """

    workspace: Workspace | None
    batch: DeltaBatch | None = None
    diagnostics: list[Diagnostic] = field(default_factory=list)

    @property
    def removed(self) -> Mapping[str, ObjectNode]:
        if self.workspace is None or self.batch is None:
            return {}
        return self.workspace.views[self.batch.feature].removed

    @property
    def ok(self) -> bool:
        return self.workspace is not None and not self.diagnostics
