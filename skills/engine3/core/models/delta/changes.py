"""Записи и скомпилированный пакет изменений."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..common.builtins import ChangeKind
from ..common.diagnostics import Diagnostic
from ..syntax.trees import PartSyntax, PropertySyntax
from ..workspace.inputs import DocumentInput


@dataclass(frozen=True)
class DeltaRecord:
    """Одна самостоятельная операция; part сохраняет все исходные служебные поля.

    Поля:
        parent_id — ближайший адресуемый родитель, не физический родитель AST.
        path — относительное размещение в main, не путь папки delta.
        order — порядок входа в общей очереди добавлений и переносов.
        previous — ID предыдущей фичи из Source цели; отсутствует у ADDED.
        format — формат корня; у части выводится по объекту или Parent.
        part — исходное дерево с сырым протоколом delta.
    """

    # ID объекта, к которому относится самостоятельная запись.
    identifier: str
    # Действие над собственной версией объекта.
    change: ChangeKind
    # ID ближайшего адресуемого родителя; None для документа.
    parent_id: str | None
    # ID фичи из Source прежней версии; отсутствует у ADDED.
    previous: str | None
    # Формат документа; у части выводится через цель или Parent.
    format: str | None
    # Путь будущего документа относительно main.
    path: str
    # Исходный AST записи со всеми служебными полями.
    part: PartSyntax[PropertySyntax]
    # Позиция записи в общем пакете; задаёт порядок прибытия объектов.
    order: int


@dataclass(frozen=True)
class DeltaBatch:
    """Проверенная форма набора операций; размещение и версии ещё не разрешены."""

    # ID фичи, которой принадлежит пакет.
    feature: str
    # Исходные документы delta с логическими путями результата.
    documents: tuple[DocumentInput, ...]
    # Проверенные по форме записи в порядке обхода входа.
    records: tuple[DeltaRecord, ...]


@dataclass
class DeltaCompileResult:
    """Набор записей либо batch=None при нарушении матрицы служебной формы."""

    # Пакет при успехе; None при ошибках формы delta.
    batch: DeltaBatch | None
    # Ошибки в порядке обнаружения; пустой список при успехе.
    diagnostics: list[Diagnostic] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.batch is not None and not self.diagnostics
