"""Запросы, свидетельства и подготовленные переходы без файловой записи."""

from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Mapping

from ..common.diagnostics import Diagnostic
from ..delta.changes import DeltaBatch
from ..workspace.inputs import DocumentInput, IdentityDeclaration
from ..workspace.state import WorkspaceView
from .stages import Event, Route, Stage


@dataclass(frozen=True)
class ProcessConfiguration:
    """Общие имена управляющих свойств и ошибки их проверки по Registry."""

    # Назначение поля → имя свойства в схемах; карта защищена от изменения.
    names: Mapping[str, str]
    # Ошибки конфигурации, запрещающие запуск процесса и создания материалов.
    diagnostics: tuple[Diagnostic, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "names", MappingProxyType(dict(self.names)))
        object.__setattr__(self, "diagnostics", tuple(self.diagnostics))


@dataclass(frozen=True)
class TransitionRequest:
    """Подтверждение относится только к этому событию для текущих материалов."""

    # Событие, запрошенное для текущей стадии фичи.
    event: Event
    # Подтверждение текущего перехода и текущих материалов.
    confirmed: bool = False


@dataclass(frozen=True)
class StageEvidence:
    """Документы знаний T без spec; completed содержит метаданные завершённых spec.

    Поля:
        main — выбранный T до включения фичи, не старый результат delta.
        completed — метаданные завершённых spec.
        declarations — занятые ID и независимые создания без исполнения архива.
        delta — сырые операции текущей фичи.
        plan/testrun — материалы только предполагаемого результата.

    Plan/testrun находятся в одной папке со spec и могут ссылаться на новые и удаляемые цели.
    Ненужные для текущей стадии материалы не проверяются.
    """

    # Вход T до применения текущей фичи.
    main: tuple[DocumentInput, ...] = ()
    # Метаданные spec завершённых фич для разрешения Source.
    completed: tuple[DocumentInput, ...] = ()
    # Свидетельства занятости ID без повторного применения архива.
    declarations: tuple[IdentityDeclaration, ...] = ()
    # Сырые изменения только текущей фичи.
    delta: tuple[DocumentInput, ...] = ()
    # План текущей фичи, если он нужен этому переходу.
    plan: DocumentInput | None = None
    # Результаты проверок, если они нужны этому переходу.
    testrun: DocumentInput | None = None


@dataclass(frozen=True)
class PreparedTransition:
    """Проверенный проект перехода, а не выполненное закрытие/архивирование.

    Поля:
        spec — отдельное дерево с новым Status/Route.
        view — проверенный результат до смены статуса.
        batch — проверенный пакет delta.
        action — update, close или reopen для слоя файловых операций.

    У возвратов view/batch могут отсутствовать:
    исправляемая delta ещё не обязана применяться.

    Действия close/reopen сохраняются через журнал вместе со spec.
    Одного присваивания Status недостаточно.
    """

    # ID фичи, для которой проверен переход.
    feature: str
    # Исходное событие и его подтверждение.
    request: TransitionRequest
    # Стадия до изменения.
    before: Stage
    # Предполагаемая стадия после записи операции.
    after: Stage
    # Маршрут после перехода, включая расширение quick в full.
    route: Route
    # Отдельное дерево spec с обновлёнными полями процесса.
    spec: DocumentInput
    # Действие слоя записи: update, close или reopen.
    action: str
    # Проверенный результат фичи; может отсутствовать у возврата.
    view: WorkspaceView | None = None
    # Проверенный пакет delta; может отсутствовать у возврата.
    batch: DeltaBatch | None = None


@dataclass
class TransitionResult:
    """Подготовленный переход либо диагностика без изменения исходного spec."""

    # Проект перехода либо None при отказе.
    transition: PreparedTransition | None
    # Ошибки в порядке обнаружения; пустой список при успехе.
    diagnostics: list[Diagnostic] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.transition is not None and not self.diagnostics
