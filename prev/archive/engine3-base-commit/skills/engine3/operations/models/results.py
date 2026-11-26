"""Подготовленные операции и результаты прикладных команд."""

from __future__ import annotations

from dataclasses import dataclass, field

from ...core.models.common.diagnostics import Diagnostic
from ...core.models.process.transitions import PreparedTransition
from ..ports import FileTransaction


@dataclass(frozen=True)
class PreparedOperation:
    transaction: FileTransaction
    transition: PreparedTransition


@dataclass
class OperationResult:
    identifier: str
    status: str
    prepared: PreparedOperation | None = None
    diagnostics: list[Diagnostic] = field(default_factory=list)
    data: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.diagnostics and self.status in {"prepared", "committed", "replayed", "rolled-back", "ready"}
