"""Логические пути engine3 вне его служебной области .lightspec."""

from pathlib import PurePosixPath

from .models.errors import OperationError
from .ports import file_relative_path, StorageError

TARGETS_ROOT = ".lightspec/context/targets"


def relative_path(value: str) -> str:
    file_relative_path(value)

    if PurePosixPath(value).parts[0] == ".lightspec":
        raise StorageError("storage.path", "Invalid relative path", value)

    return value


def component_name(name: str) -> str:
    relative_path(name)

    if "/" in name:
        raise OperationError("operation.name", "A feature or material name must be one path component", name)

    return name
