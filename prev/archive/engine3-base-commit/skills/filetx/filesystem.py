"""POSIX-файловый порт: durable-журнал копий, flock и повтор/восстановление.

Одна атомарная замена относится к одному файлу. Согласованность всей
операции обеспечивает журнал: успех сообщается лишь после проверки всего
результата. Файлы не хешируются и не заменяются при сторонних правках.
"""

from __future__ import annotations

import base64
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import tempfile
from types import MappingProxyType

from .models import (
    FileChange, FileImage, FileSnapshot, FileTransaction, WriteReceipt,
)
from .ports import StorageError
from .paths import relative_path


class FileStorage:
    """Служебный каталог задаёт journal_dir, по умолчанию .filetx внутри root.

    snapshot/replay/commit/recover берут одну неблокирующую блокировку.
    Snapshot проверяет все прочитанные файлы и полный состав scopes.
    После публикации журнала любые новые записи требуют recover.
    """

    def __init__(self, root: str | Path, *, journal_dir: str = ".filetx"):
        self.root = Path(root).resolve(strict=True)
        if not self.root.is_dir():
            raise StorageError("storage.root", "Workspace root must be a directory")

        self.journal_dir = relative_path(journal_dir)

    def _relative_path(self, value):
        relative_path(value)
        if (value == self.journal_dir or value.startswith(self.journal_dir + "/")
                or self.journal_dir.startswith(value + "/")):
            raise StorageError("storage.path", "Managed path overlaps the journal area", value)
        return value

    def _path(self, value):
        self._relative_path(value)
        result = self.root
        for part in PurePosixPath(value).parts:
            result = result / part
            if result.is_symlink():
                raise StorageError("storage.symlink", "Symbolic links are not managed files", value)
        return result

    def _metadata(self, name):
        result = self.root
        for part in (*PurePosixPath(self.journal_dir).parts, *PurePosixPath(name).parts):
            result = result / part
            if result.is_symlink():
                raise StorageError("storage.symlink", "Symbolic link in journal area", str(result))
        return result

    @contextmanager
    def _locked(self):
        descriptor = None
        try:
            lock = self._metadata("write.lock")
            self._mkdir(lock.parent)
            descriptor = os.open(lock, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                raise StorageError("storage.file_type", "Write lock must be a regular file")
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise StorageError("storage.busy", "Another workspace operation holds the write lock") from None
            yield
        except OSError as error:
            raise StorageError("storage.io", str(error), getattr(error, "filename", None)) from error
        finally:
            if descriptor is not None:
                os.close(descriptor)

    @staticmethod
    def _fsync_directory(path):
        descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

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
        descriptor, temporary = tempfile.mkstemp(prefix="write-", dir=staging)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(data)
                os.fchmod(stream.fileno(), mode)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)
            self._fsync_directory(path.parent)
            self._fsync_directory(staging)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def _read_image(self, value):
        path = self._path(value)
        try:
            info = path.stat()
        except FileNotFoundError:
            return None
        if not stat.S_ISREG(info.st_mode):
            raise StorageError("storage.file_type", "Expected a regular file", value)
        return FileImage(path.read_bytes(), stat.S_IMODE(info.st_mode))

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
        if not scopes or len(set(scopes)) != len(scopes):
            raise StorageError("storage.scopes", "Distinct snapshot scopes are required")
        for scope in scopes:
            self._relative_path(scope)
            if any(other != scope and scope.startswith(other + "/") for other in scopes):
                raise StorageError("storage.scopes", "Snapshot scopes must not overlap")

        def validate_file(path, image):
            self._relative_path(path)
            if not any(path == scope or path.startswith(scope + "/") for scope in scopes):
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
        for path in names:
            if any(parent.as_posix() in names for parent in PurePosixPath(path).parents if parent.as_posix() != "."):
                raise StorageError("storage.path_overlap", "A managed file cannot also be a parent directory", path)

    def _ensure_idle(self):
        if self._metadata("transaction.json").exists():
            raise StorageError("storage.recovery_required", "An unfinished operation requires recovery")

    def snapshot(self, scopes: tuple[str, ...]) -> FileSnapshot:
        with self._locked():
            self._ensure_idle()
            probe = FileTransaction("snapshot", "", FileSnapshot(scopes, {}), ())
            self._validate(probe)
            return FileSnapshot(scopes, MappingProxyType(self._scan(scopes)))

    @staticmethod
    def _image_json(image):
        return None if image is None else {"data": base64.b64encode(image.content).decode("ascii"), "mode": image.mode}

    def _record(self, transaction, status="pending", direction="forward"):
        return {"version": 1, "id": transaction.identifier, "intent": transaction.intent,
                "status": status, "direction": direction, "scopes": list(transaction.snapshot.scopes),
                "files": {path: self._image_json(image) for path, image in transaction.snapshot.files.items()},
                "changes": [{"path": item.path, "before": self._image_json(item.before),
                             "after": self._image_json(item.after)} for item in transaction.changes]}

    def _save(self, path, record):
        self._atomic(path, json.dumps(record, ensure_ascii=True, sort_keys=True).encode("utf-8") + b"\n")

    def _load(self, path):
        def image(value):
            return None if value is None else FileImage(base64.b64decode(value["data"], validate=True), value["mode"])

        def unique(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError("Duplicate journal key")
                result[key] = value
            return result

        try:
            if not stat.S_ISREG(path.stat().st_mode):
                raise StorageError("storage.corrupt_journal", "Journal must be a regular file", str(path))
            record = json.loads(path.read_bytes(), object_pairs_hook=unique)
            if (record["version"] != 1 or record["status"] not in {"pending", "committed", "rolled-back"}
                    or record["direction"] not in {"forward", "rollback"}):
                raise ValueError("Unsupported journal state")
            transaction = FileTransaction(record["id"], record["intent"],
                FileSnapshot(tuple(record["scopes"]), {key: image(value) for key, value in record["files"].items()}),
                tuple(FileChange(item["path"], image(item["before"]), image(item["after"])) for item in record["changes"]))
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
            if actual.get(path) != files.get(path):
                raise StorageError("storage.external_change", "File presence, content or mode differs from the prepared operation", path)

    def _recoverable(self, transaction):
        actual = self._scan(transaction.snapshot.scopes)
        changes = {item.path: item for item in transaction.changes}
        for path in sorted(actual.keys() | transaction.snapshot.files.keys() | changes.keys()):
            item = changes.get(path)
            allowed = (item.before, item.after) if item else (transaction.snapshot.files.get(path),)
            if actual.get(path) not in allowed:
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
        self._save(receipt, record)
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
            if observed == target:
                continue
            if observed != previous:
                raise StorageError("storage.external_change", "File changed before its write step", item.path)
            self._write_image(item.path, target)
        self._exact(transaction, self._final(transaction, rollback))
        record["status"] = "rolled-back" if rollback else "committed"
        self._save(self._metadata("transaction.json"), record)
        return self._finish(record, transaction)

    def _replay(self, identifier, intent):
        self._identifier(identifier)
        path = self._metadata(f"receipts/{identifier}.json")
        if not path.exists():
            return None
        record, transaction = self._load(path)
        if transaction.identifier != identifier or transaction.intent != intent:
            raise StorageError("storage.identity_conflict", "Operation ID was used for another request")
        if record["status"] != "committed":
            raise StorageError("storage.rolled_back", "This operation was rolled back; use a new operation ID")
        self._exact(transaction, self._final(transaction))
        return WriteReceipt(identifier, "committed", True)

    def replay(self, identifier: str, intent: str) -> WriteReceipt | None:
        with self._locked():
            self._ensure_idle()
            return self._replay(identifier, intent)

    def commit(self, transaction: FileTransaction) -> WriteReceipt:
        with self._locked():
            self._ensure_idle()
            self._validate(transaction)
            replayed = self._replay(transaction.identifier, transaction.intent)
            if replayed is not None:
                _, previous = self._load(self._metadata(f"receipts/{transaction.identifier}.json"))
                if previous != transaction:
                    raise StorageError("storage.identity_conflict", "Operation ID was used for another prepared change set")
                return replayed
            self._exact(transaction, transaction.snapshot.files)
            for item in transaction.changes:
                self._read_image(item.path)  # Отвергнуть занятую каталогом цель до публикации журнала.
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
