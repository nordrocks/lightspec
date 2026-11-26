"""Прикладные сценарии и их данные; хранилище подключается внешним портом."""

from __future__ import annotations

from .authoring import AuthoringOperations
from .models.errors import OperationDiagnosticsError, OperationError
from .models.layout import WorkspaceLayout
from .models.requests import (
    AddDeltaInput, DeltaChangeInput, ModifyDeltaInput, MoveDeltaInput, RemoveDeltaInput,
)
from .models.results import OperationResult, PreparedOperation
from .ports import FileChange, FileImage, FileSnapshot, FileTransaction, StorageError, StoragePort
from .service import WorkspaceOperations


# Явный публичный набор имён для импорта и статической проверки типов.
__all__ = [
    'WorkspaceLayout',
    'DeltaChangeInput',
    'AddDeltaInput',
    'ModifyDeltaInput',
    'MoveDeltaInput',
    'RemoveDeltaInput',
    'OperationError',
    'OperationDiagnosticsError',
    'OperationResult',
    'PreparedOperation',
    'FileChange',
    'FileImage',
    'FileSnapshot',
    'FileTransaction',
    'StorageError',
    'StoragePort',
    'WorkspaceOperations',
    'AuthoringOperations',
]
