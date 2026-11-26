"""Platform interface and OS implementations for file transaction storage."""

from abc import ABC, abstractmethod
from contextlib import AbstractContextManager, contextmanager
import os
from pathlib import Path, PurePosixPath
import stat
import tempfile

from .ports import StorageError


class Platform(ABC):
    """Common atomic-write algorithm with OS-specific filesystem primitives."""

    @abstractmethod
    def exclusive_lock(self, path: Path) -> AbstractContextManager[None]: ...

    @abstractmethod
    def fsync_directory(self, path: Path) -> None: ...

    @abstractmethod
    def _set_mode(self, descriptor: int, path: str, mode: int) -> None: ...

    def file_mode(self, mode: int) -> int:
        return stat.S_IMODE(mode)

    def is_link(self, path: Path) -> bool:
        return path.is_symlink()

    def path_key(self, value: str) -> str:
        return value

    def validate_path(self, value: str) -> None:
        pass

    def _remove_temporary(self, path: str) -> None:
        os.unlink(path)

    def atomic_write(self, path: Path, data: bytes, mode: int, staging: Path) -> None:
        descriptor, temporary = tempfile.mkstemp(prefix="write-", dir=staging)

        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(data)
                self._set_mode(stream.fileno(), temporary, mode)
                stream.flush()
                os.fsync(stream.fileno())

            os.replace(temporary, path)
            self.fsync_directory(path.parent)
            self.fsync_directory(staging)
        finally:
            if os.path.exists(temporary):
                self._remove_temporary(temporary)


class PosixPlatform(Platform):
    @contextmanager
    def exclusive_lock(self, path):
        import fcntl

        descriptor = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)

        try:
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                raise StorageError("storage.file_type", "Write lock must be a regular file")

            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise StorageError("storage.busy", "Another workspace operation holds the write lock") from None

            yield
        finally:
            os.close(descriptor)

    def fsync_directory(self, path):
        descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)

        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    def _set_mode(self, descriptor, path, mode):
        os.fchmod(descriptor, mode)


class WindowsPlatform(Platform):
    @contextmanager
    def exclusive_lock(self, path):
        # The caller must serialize operations on a workspace.
        yield

    def fsync_directory(self, path):
        # File contents are fsynced; POSIX power-loss durability is not promised.
        pass

    def file_mode(self, mode):
        # Windows chmod exposes only the read-only attribute, not POSIX bits.
        return 0o644 if mode & stat.S_IWRITE else 0o444

    def _set_mode(self, descriptor, path, mode):
        os.chmod(path, self.file_mode(mode))

    def _remove_temporary(self, path):
        os.chmod(path, 0o600)
        super()._remove_temporary(path)

    def is_link(self, path):
        if path.is_symlink():
            return True

        try:
            info = path.lstat()
        except FileNotFoundError:
            return False

        return bool(getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)

    def path_key(self, value):
        return value.casefold()

    def validate_path(self, value):
        for part in PurePosixPath(value).parts:
            name = part.partition(".")[0].rstrip(" ").upper()
            reserved = (name in {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
                        or len(name) == 4 and name[:3] in {"COM", "LPT"}
                        and name[3] in "123456789¹²³")

            if (any(char in '<>:"|?*' for char in part) or part.endswith((".", " "))
                    or reserved):
                raise StorageError("storage.path", "Invalid Windows path", value)


WINDOWS = os.name == "nt"
DEFAULT_PLATFORM: Platform = WindowsPlatform() if WINDOWS else PosixPlatform()
