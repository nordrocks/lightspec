"""Файловые снимки, транзакции и квитанции без доступа к диску."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping


@dataclass(frozen=True)
class FileImage:
    """Точные байты файла и POSIX-биты доступа, без разбора содержимого."""

    content: bytes
    mode: int = 0o644


@dataclass(frozen=True)
class FileSnapshot:
    """Полный состав файлов в scopes; отсутствие файла отличается от пустого."""

    scopes: tuple[str, ...]
    files: Mapping[str, FileImage]


@dataclass(frozen=True)
class FileChange:
    path: str
    before: FileImage | None
    after: FileImage | None


@dataclass(frozen=True)
class FileTransaction:
    """Идентификатор повтора, запрос, прочитанный снимок и очередь изменений.

    Snapshot защищает также неизменяемые зависимости и состав каталогов.
    intent — точное описание запроса, не отпечаток содержимого.
    """

    identifier: str
    intent: str
    snapshot: FileSnapshot
    changes: tuple[FileChange, ...]


@dataclass(frozen=True)
class WriteReceipt:
    """Итог записи; replayed=True означает найденный статус завершения по ID."""

    identifier: str
    status: str  # committed, rolled-back
    replayed: bool = False
