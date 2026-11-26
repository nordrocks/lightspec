"""Граница файловых транзакций: контракт и модели внешнего пакета filetx."""

from __future__ import annotations

from typing import TYPE_CHECKING


if TYPE_CHECKING or __package__ == "engine3.operations":
    from filetx import (
        FileChange, FileImage, FileSnapshot, FileTransaction, WriteReceipt,
        StorageError, StoragePort, relative_path as file_relative_path,
    )
else:
    from ...filetx import (
        FileChange, FileImage, FileSnapshot, FileTransaction, WriteReceipt,
        StorageError, StoragePort, relative_path as file_relative_path,
    )


# Явный публичный набор имён для импорта и статической проверки типов.
__all__ = [
    'FileChange',
    'FileImage',
    'FileSnapshot',
    'FileTransaction',
    'WriteReceipt',
    'StorageError',
    'StoragePort',
    'file_relative_path',
]
