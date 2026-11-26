"""Записи и скомпилированный пакет изменений."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..common.diagnostics import Diagnostic
from ..syntax.trees import PartSyntax, PropertySyntax
from ..workspace.inputs import ChangeKind, DocumentInput


@dataclass(frozen=True)
class DeltaRecord:
    """Одна самостоятельная операция; part сохраняет все исходные служебные поля.

    Физический родитель AST не заменяет parent_id. path — относительное
    размещение в main, не путь папки delta. order сохраняет порядок входа
    для общей очереди добавлений и переносов.
    """

    identifier: str
    change: ChangeKind
    parent_id: str | None
    previous: str | None
    format: str | None
    path: str
    part: PartSyntax[PropertySyntax]
    order: int


@dataclass(frozen=True)
class DeltaBatch:
    """Проверенная форма набора операций; размещение и версии ещё не разрешены."""

    feature: str
    documents: tuple[DocumentInput, ...]
    records: tuple[DeltaRecord, ...]


@dataclass
class DeltaCompileResult:
    """Набор записей либо batch=None при нарушении матрицы служебной формы."""

    batch: DeltaBatch | None
    diagnostics: list[Diagnostic] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.batch is not None and not self.diagnostics
