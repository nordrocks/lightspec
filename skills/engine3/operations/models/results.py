"""Подготовленные операции и результаты прикладных команд."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ...core.models.common.diagnostics import Diagnostic
from ...core.models.process.transitions import PreparedTransition
from .errors import OperationDiagnosticsError, OperationError


if TYPE_CHECKING:
    from ..ports import FileTransaction, StorageError


def operation_failure(
    identifier: str,
    error: OperationError | OperationDiagnosticsError | StorageError,
) -> OperationResult:
    diagnostics = (error.diagnostics if isinstance(error, OperationDiagnosticsError)
                   else [Diagnostic(error.code, str(error), None)])

    return OperationResult(identifier, "failed", diagnostics=diagnostics)


@dataclass(frozen=True)
class PreparedOperation:
    """Полный набор filetx до записи и контекст его результата.

    transition есть у события стадии; создание материалов обходится без него.
    data — дополнительные поля ответа (например ID и пути созданных материалов),
    а не состояние применения. commit проверяет сохранённый снимок transaction.
    """

    # Снимок и все файловые изменения для единой записи.
    transaction: FileTransaction
    # Переход процесса; отсутствует у создания материалов и delta.
    transition: PreparedTransition | None = None
    # Дополнительные поля ответа команды, не содержимое журнала.
    data: dict[str, object] = field(default_factory=dict)


@dataclass
class OperationResult:
    """Результат одной команды, не свидетельство состояния всего workspace.

    identifier — operation_id либо имя read-only проверки. prepared есть
    у подготовленного/выполненного набора, но не у квитанции replayed.
    ready означает успешную проверку, не записанное согласование человека.
    """

    # Переданный operation_id или имя проверки без записи.
    identifier: str
    # Статус подготовки, записи, повтора, отката либо проверки.
    status: str
    # Подготовленный набор; отсутствует у повтора по квитанции.
    prepared: PreparedOperation | None = None
    # Ошибки в порядке обнаружения.
    diagnostics: list[Diagnostic] = field(default_factory=list)
    # Дополнительные данные ответа: ID, пути, счётчики и действия.
    data: dict[str, object] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.diagnostics and self.status in {
            "prepared", "committed", "replayed", "rolled-back", "ready", "inspected",
        }
