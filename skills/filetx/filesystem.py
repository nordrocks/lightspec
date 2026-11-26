"""Файловый порт: журнал копий, повтор и восстановление.

Одна атомарная замена относится к одному файлу. Согласованность всей
операции обеспечивает журнал: успех сообщается лишь после проверки всего
результата. Файлы не хешируются и не заменяются при сторонних правках.
"""

from __future__ import annotations

from contextlib import contextmanager
import json
from pathlib import Path, PurePosixPath
import re
import stat
from types import MappingProxyType

from .platform import DEFAULT_PLATFORM, Platform
from .models import (
    FileChange, FileImage, FileSnapshot, FileTransaction, WriteReceipt,
)
from .ports import StorageError
from .paths import relative_path
from .serialization import image_input, image_json, read_json


class FileStorage:
    """Служебный каталог задаёт journal_dir, по умолчанию .filetx внутри root.

    На POSIX операции берут одну неблокирующую блокировку; на Windows
    вызывающая сторона обеспечивает последовательное выполнение.
    Snapshot проверяет все прочитанные файлы и полный состав scopes.
    После публикации журнала любые новые записи требуют recover.
    """

    def __init__(self, root: str | Path, *, journal_dir: str = ".filetx",
                 platform: Platform | None = None):
        self.platform = DEFAULT_PLATFORM if platform is None else platform
        self.root = Path(root).resolve(strict=True)

        if not self.root.is_dir():
            raise StorageError("storage.root", "Workspace root must be a directory")

        self.journal_dir = relative_path(journal_dir)
        self.platform.validate_path(self.journal_dir)

    def _relative_path(self, value):
        relative_path(value)
        self.platform.validate_path(value)

        key, journal = self.platform.path_key(value), self.platform.path_key(self.journal_dir)

        # Под context приложение может хранить локальные файлы в той же
        # транзакции. Остальная область принадлежит самому журналу.
        overlaps = key == journal or key.startswith(journal + "/") or journal.startswith(key + "/")
        if overlaps and not key.startswith(journal + "/context/"):
            raise StorageError("storage.path", "Managed path overlaps the journal area", value)

        return value

    def _path(self, value):
        self._relative_path(value)
        result = self.root

        for part in PurePosixPath(value).parts:
            result = result / part

            if self.platform.is_link(result):
                raise StorageError("storage.symlink", "Symbolic links are not managed files", value)

        return result

    def _metadata(self, name):
        result = self.root

        for part in (*PurePosixPath(self.journal_dir).parts, *PurePosixPath(name).parts):
            result = result / part

            if self.platform.is_link(result):
                raise StorageError("storage.symlink", "Symbolic link in journal area", str(result))

        return result

    @contextmanager
    def _locked(self):
        try:
            lock = self._metadata("write.lock")
            self._mkdir(lock.parent)

            with self.platform.exclusive_lock(lock):
                yield
        except OSError as error:
            raise StorageError("storage.io", str(error), getattr(error, "filename", None)) from error

    def _fsync_directory(self, path):
        self.platform.fsync_directory(path)

    def _mkdir(self, path):
        if path.exists():
            if not path.is_dir():
                raise StorageError("storage.directory", "Expected a directory", str(path))

            return

        self._mkdir(path.parent)

        try:
            path.mkdir()
        except FileExistsError:
            if path.is_dir():
                return

            raise

        self._fsync_directory(path.parent)

    def _atomic(self, path, data, mode=0o600):
        self._mkdir(path.parent)
        # Временные копии вне пользовательских scopes: жёсткий сбой до
        # replace не должен оставлять там «сторонний» файл и мешать recovery.
        staging = self._metadata("staging")
        self._mkdir(staging)
        self.platform.atomic_write(path, data, mode, staging)

    def _read_image(self, value):
        path = self._path(value)

        try:
            info = path.stat()
        except FileNotFoundError:
            return None

        if not stat.S_ISREG(info.st_mode):
            raise StorageError("storage.file_type", "Expected a regular file", value)

        return FileImage(path.read_bytes(), self.platform.file_mode(info.st_mode))

    def _same_image(self, left, right):
        if left is None or right is None:
            return left is right

        return (left.content == right.content
                and self.platform.file_mode(left.mode) == self.platform.file_mode(right.mode))

    def _scan(self, scopes):
        files = {}

        def visit(value):
            path = self._path(value)

            if not path.exists():
                return

            if path.is_dir():
                for entry in sorted(path.iterdir()):
                    visit(entry.relative_to(self.root).as_posix())
            else:
                files[value] = self._read_image(value)

        for scope in scopes:
            visit(scope)

        return files

    @staticmethod
    def _identifier(identifier):
        if not isinstance(identifier, str) or re.fullmatch(r"[A-Za-z0-9_-]{1,100}", identifier) is None:
            raise StorageError("storage.identifier", "Operation ID must contain 1–100 letters, digits, '-' or '_'")

    def _validate(self, transaction):
        self._identifier(transaction.identifier)

        if not isinstance(transaction.intent, str):
            raise StorageError("storage.intent", "Operation intent must be text")

        scopes = transaction.snapshot.scopes

        scope_keys = tuple(self.platform.path_key(scope) for scope in scopes)

        if not scopes or len(set(scope_keys)) != len(scopes):
            raise StorageError("storage.scopes", "Distinct snapshot scopes are required")

        for scope in scopes:
            self._relative_path(scope)

            key = self.platform.path_key(scope)

            if any(other != key and key.startswith(other + "/") for other in scope_keys):
                raise StorageError("storage.scopes", "Snapshot scopes must not overlap")

        def validate_file(path, image):
            self._relative_path(path)

            key = self.platform.path_key(path)

            if not any(key == scope or key.startswith(scope + "/") for scope in scope_keys):
                raise StorageError("storage.scope", "File lies outside the guarded scopes", path)

            if image is not None and (not isinstance(image.content, bytes) or type(image.mode) is not int
                                      or not 0 <= image.mode <= 0o777):
                raise StorageError("storage.image", "Invalid file image", path)

        for path, image in transaction.snapshot.files.items():
            validate_file(path, image)

            if image is None:
                raise StorageError("storage.image", "Snapshot contains only existing files", path)

        seen = set()

        for change in transaction.changes:
            validate_file(change.path, change.before)
            validate_file(change.path, change.after)

            if change.path in seen or change.before != transaction.snapshot.files.get(change.path):
                raise StorageError("storage.change", "Duplicate change or inconsistent before image", change.path)

            seen.add(change.path)

        names = set(transaction.snapshot.files) | seen
        keys = {self.platform.path_key(path) for path in names}

        if len(keys) != len(names):
            raise StorageError("storage.path_overlap", "Managed file paths refer to the same Windows name")

        for path in names:
            if any(self.platform.path_key(parent.as_posix()) in keys
                   for parent in PurePosixPath(path).parents if parent.as_posix() != "."):
                raise StorageError("storage.path_overlap", "A managed file cannot also be a parent directory", path)

    def _ensure_idle(self):
        if self._metadata("transaction.json").exists():
            raise StorageError("storage.recovery_required", "An unfinished operation requires recovery")

    def snapshot(self, scopes: tuple[str, ...]) -> FileSnapshot:
        with self._locked():
            self._ensure_idle()

            return self.read_tree(scopes)

    def read_tree(self, scopes: tuple[str, ...]) -> FileSnapshot:
        """Read an external export without metadata writes or transaction locking.

        Managed workspaces use snapshot instead; this method assumes an
        immutable input tree supplied by the caller.
        """
        probe = FileTransaction("snapshot", "", FileSnapshot(scopes, {}), ())
        self._validate(probe)

        return FileSnapshot(scopes, MappingProxyType(self._scan(scopes)))

    def _record(self, transaction, status="pending", direction="forward"):
        return {"version": 1, "id": transaction.identifier, "intent": transaction.intent,
                "status": status, "direction": direction, "scopes": list(transaction.snapshot.scopes),
                "files": {path: image_json(image) for path, image in transaction.snapshot.files.items()},
                "changes": [{"path": item.path, "before": image_json(item.before),
                             "after": image_json(item.after)} for item in transaction.changes]}

    def _save(self, path, record):
        self._atomic(path, json.dumps(record, ensure_ascii=True, sort_keys=True).encode("utf-8") + b"\n")

    def _load(self, path):
        try:
            if not stat.S_ISREG(path.stat().st_mode):
                raise StorageError("storage.corrupt_journal", "Journal must be a regular file", str(path))

            record = read_json(path.read_bytes())

            if (record["version"] != 1 or record["status"] not in {"pending", "committed", "rolled-back"}
                    or record["direction"] not in {"forward", "rollback"}):
                raise ValueError("Unsupported journal state")

            transaction = FileTransaction(record["id"], record["intent"],
                FileSnapshot(tuple(record["scopes"]), {key: image_input(value) for key, value in record["files"].items()}),
                tuple(FileChange(item["path"], image_input(item["before"]), image_input(item["after"])) for item in record["changes"]))
            self._validate(transaction)

            return record, transaction
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise StorageError("storage.corrupt_journal", "Invalid operation journal; preserved for inspection", str(path)) from error

    @staticmethod
    def _final(transaction, rollback=False):
        files = dict(transaction.snapshot.files)

        if not rollback:
            for change in transaction.changes:
                if change.after is None:
                    files.pop(change.path, None)
                else:
                    files[change.path] = change.after

        return files

    def _exact(self, transaction, files):
        actual = self._scan(transaction.snapshot.scopes)

        for path in sorted(actual.keys() | files.keys()):
            if not self._same_image(actual.get(path), files.get(path)):
                raise StorageError("storage.external_change", "File presence, content or mode differs from the prepared operation", path)

    def _recoverable(self, transaction):
        actual = self._scan(transaction.snapshot.scopes)
        changes = {item.path: item for item in transaction.changes}

        for path in sorted(actual.keys() | transaction.snapshot.files.keys() | changes.keys()):
            item = changes.get(path)
            allowed = (item.before, item.after) if item else (transaction.snapshot.files.get(path),)

            if not any(self._same_image(actual.get(path), image) for image in allowed):
                raise StorageError("storage.external_change", "File differs from both saved versions; journal preserved", path)

    def _write_image(self, value, image):
        """Один шаг записи; выделен также для воспроизведения сбоев в тестах."""
        path = self._path(value)

        if image is not None:
            self._atomic(path, image.content, image.mode)
        elif path.exists():
            path.unlink()
            self._fsync_directory(path.parent)
            parent = path.parent

            while parent != self.root:
                try:
                    parent.rmdir()
                except OSError:
                    break  # Непустые каталоги и сторонние файлы сохраняются.

                self._fsync_directory(parent.parent)
                parent = parent.parent

    def _finish(self, record, transaction):
        receipt = self._metadata(f"receipts/{transaction.identifier}.json")
        self._save(receipt, {"status": record["status"]})
        journal = self._metadata("transaction.json")
        journal.unlink()
        self._fsync_directory(journal.parent)

        return WriteReceipt(transaction.identifier, record["status"])

    def _run(self, record, transaction):
        rollback = record["direction"] == "rollback"
        self._recoverable(transaction)
        changes = reversed(transaction.changes) if rollback else transaction.changes

        for item in changes:
            target, previous = (item.before, item.after) if rollback else (item.after, item.before)
            observed = self._read_image(item.path)

            if self._same_image(observed, target):
                continue

            if not self._same_image(observed, previous):
                raise StorageError("storage.external_change", "File changed before its write step", item.path)

            self._write_image(item.path, target)

        self._exact(transaction, self._final(transaction, rollback))
        record["status"] = "rolled-back" if rollback else "committed"
        self._save(self._metadata("transaction.json"), record)

        return self._finish(record, transaction)

    def _receipt_status(self, path, identifier):
        try:
            if not stat.S_ISREG(path.stat().st_mode):
                raise ValueError("Receipt must be a regular file")

            record = read_json(path.read_bytes())
            legacy = set(record) != {"status"}

            if legacy:
                record, transaction = self._load(path)

                if transaction.identifier != identifier:
                    raise ValueError("Receipt ID differs from its filename")

            status = record["status"]

            if status not in {"committed", "rolled-back"}:
                raise ValueError("Invalid receipt status")
        except (ValueError, KeyError, TypeError, AttributeError, StorageError) as error:
            raise StorageError("storage.corrupt_receipt", "Invalid operation receipt; preserved for inspection", str(path)) from error

        if legacy:
            self._save(path, {"status": status})

        return status

    def _replay(self, identifier):
        self._identifier(identifier)
        path = self._metadata(f"receipts/{identifier}.json")

        if not path.exists():
            return None

        if self._receipt_status(path, identifier) == "rolled-back":
            raise StorageError("storage.rolled_back", "This operation was rolled back; use a new operation ID")

        return WriteReceipt(identifier, "committed", True)

    def replay(self, identifier: str, intent: str) -> WriteReceipt | None:
        """Check the saved status by ID; intent is retained for API compatibility."""
        with self._locked():
            self._ensure_idle()

            return self._replay(identifier)

    def commit(self, transaction: FileTransaction) -> WriteReceipt:
        with self._locked():
            self._ensure_idle()
            self._validate(transaction)
            replayed = self._replay(transaction.identifier)

            if replayed is not None:
                return replayed

            self._exact(transaction, transaction.snapshot.files)

            for item in transaction.changes:
                # Отвергнуть занятую каталогом цель до публикации журнала.
                self._read_image(item.path)

            record = self._record(transaction)
            self._save(self._metadata("transaction.json"), record)

            return self._run(record, transaction)

    def recover(self, *, rollback: bool | None = None) -> WriteReceipt:
        with self._locked():
            path = self._metadata("transaction.json")

            if not path.exists():
                raise StorageError("storage.no_pending", "No unfinished operation was found")

            record, transaction = self._load(path)

            if record["status"] != "pending":
                self._exact(transaction, self._final(transaction, record["status"] == "rolled-back"))

                return self._finish(record, transaction)

            if rollback is not None:
                record["direction"] = "rollback" if rollback else "forward"
                self._save(path, record)

            return self._run(record, transaction)
