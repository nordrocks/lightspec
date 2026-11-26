"""Независимый порт файловых транзакций и ошибки хранения."""

from __future__ import annotations

from typing import Protocol

from .models import FileSnapshot, FileTransaction, WriteReceipt


class StorageError(Exception):
    def __init__(self, code: str, message: str, path: str | None = None):
        super().__init__(message + (f": {path}" if path else ""))
        self.code, self.path = code, path


class StoragePort(Protocol):
    def snapshot(self, scopes: tuple[str, ...]) -> FileSnapshot: ...

    def replay(self, identifier: str, intent: str) -> WriteReceipt | None: ...

    def commit(self, transaction: FileTransaction) -> WriteReceipt: ...

    def recover(self, *, rollback: bool | None = None) -> WriteReceipt: ...
