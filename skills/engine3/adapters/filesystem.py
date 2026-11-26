"""Подключение независимого filetx с прежним каталогом журнала engine3."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING


if TYPE_CHECKING or __package__ == "engine3.adapters":
    from filetx import FileStorage as TransactionStorage
else:
    from ...filetx import FileStorage as TransactionStorage


class FileStorage(TransactionStorage):
    """Файловый адаптер engine3; формат и расположение старых журналов сохранены."""

    def __init__(self, root: str | Path) -> None:
        super().__init__(root, journal_dir=".lightspec")
