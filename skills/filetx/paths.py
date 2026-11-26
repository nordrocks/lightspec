"""Общая проверка нормальных относительных POSIX-путей."""

from pathlib import PurePosixPath

from .ports import StorageError


def relative_path(value: str) -> str:
    """Непустой относительный путь без обхода каталогов и управляющих символов."""
    if (not isinstance(value, str) or not value or "\\" in value
            or any(ord(char) < 32 or ord(char) == 127 for char in value)):
        raise StorageError("storage.path", "Invalid relative path", str(value))

    path = PurePosixPath(value)

    if path.is_absolute() or str(path) != value or ".." in path.parts or value == ".":
        raise StorageError("storage.path", "Invalid relative path", value)

    return value
