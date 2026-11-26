"""Логические пути engine3 вне его служебной области .lightspec."""

from pathlib import PurePosixPath

from .ports import StorageError, file_relative_path


def relative_path(value: str) -> str:
    file_relative_path(value)
    if PurePosixPath(value).parts[0] == ".lightspec":
        raise StorageError("storage.path", "Invalid relative path", value)
    return value
