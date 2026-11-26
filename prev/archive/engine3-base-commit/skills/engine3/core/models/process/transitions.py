"""Запросы, свидетельства и подготовленные переходы без файловой записи."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..common.diagnostics import Diagnostic
from ..delta.changes import DeltaBatch
from ..delta.history import FeatureHistory
from ..delta.state import BaseSnapshot
from ..workspace.inputs import DocumentInput
from ..workspace.state import WorkspaceView
from .stages import Event, Route, Stage


@dataclass(frozen=True)
class TransitionRequest:
    """Подтверждение относится только к этому событию для текущих материалов."""

    event: Event
    confirmed: bool = False


@dataclass(frozen=True)
class StageEvidence:
    """Документы знаний main без spec; completed содержит spec и архивные delta.

    base подготовлена агентом по Base-commit. Plan/testrun добавляются лишь
    в предполагаемый результат: они могут ссылаться на новые/удаляемые цели.
    Ненужные для текущей стадии материалы не проверяются.
    """

    main: tuple[DocumentInput, ...] = ()
    completed: tuple[FeatureHistory, ...] = ()
    delta: tuple[DocumentInput, ...] = ()
    base: BaseSnapshot | None = None
    plan: DocumentInput | None = None
    testrun: DocumentInput | None = None


@dataclass(frozen=True)
class PreparedTransition:
    """Проверенный проект перехода, а не выполненное закрытие/архивирование.

    spec — отдельное дерево с новым Status/Route. view содержит проверенный
    пакет до смены статуса. Действия close/reopen операция обязана сохранить
    через журнал вместе со spec; одного присваивания Status недостаточно.
    """

    feature: str
    request: TransitionRequest
    before: Stage
    after: Stage
    route: Route
    spec: DocumentInput
    action: str  # update, close, reopen
    view: WorkspaceView | None = None
    batch: DeltaBatch | None = None


@dataclass
class TransitionResult:
    transition: PreparedTransition | None
    diagnostics: list[Diagnostic] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.transition is not None and not self.diagnostics
