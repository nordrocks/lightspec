"""Ошибки входных данных, состояния проекта и диагностика ядра."""

from __future__ import annotations

from typing import Iterable

from ...core.models.common import Diagnostic


class OperationError(Exception):
    """Ошибка прикладного сценария с машинным кодом и необязательным путём.

    code используется в ответе команды, path уточняет проблемный файл.
    Текст исключения предназначен для объяснения причины человеку.
    """

    def __init__(self, code: str, message: str, path: str | None = None) -> None:
        super().__init__(message + (f": {path}" if path else ""))
        self.code, self.path = code, path


class OperationDiagnosticsError(Exception):
    """Передаёт полный набор ошибок ядра через прикладной сценарий.

    diagnostics копируется в список, чтобы сохранить порядок сообщений
    и не зависеть от дальнейших изменений входной коллекции.
    """

    def __init__(self, diagnostics: Iterable[Diagnostic]) -> None:
        self.diagnostics = list(diagnostics)
