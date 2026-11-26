"""Windows policy exercised on any host; POSIX behavior uses real locks."""

import builtins
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from skills.filetx import FileChange, FileImage, FileStorage, FileTransaction, StorageError
from skills.filetx import platform
from skills.filetx.tests.test_storage import Crash, InterruptedStorage


class WindowsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.platform = platform.WindowsPlatform()
        self.storage = FileStorage(self.root, platform=self.platform)

    def test_windows_lock_is_noop_and_does_not_create_a_lock_file(self):
        lock = self.root / "not-created/write.lock"

        with self.platform.exclusive_lock(lock), self.platform.exclusive_lock(lock):
            self.assertFalse(lock.parent.exists())

    def test_write_replay_and_recovery_without_posix_apis(self):
        original_import = builtins.__import__

        def portable_import(name, *args, **kwargs):
            if name == "fcntl":
                raise AssertionError("Windows must not import fcntl")

            return original_import(name, *args, **kwargs)

        with (patch("builtins.__import__", side_effect=portable_import),
              patch.object(platform.os, "fchmod", create=True, side_effect=AssertionError("POSIX fchmod"))):
            snapshot = self.storage.snapshot(("data",))
            tx = FileTransaction("windows", "create", snapshot, (
                FileChange("data/a", None, FileImage(b"one", 0o755)),
                FileChange("data/b", None, FileImage(b"two")),
            ))

            with self.assertRaises(Crash):
                InterruptedStorage(self.root, 1, platform=self.platform).commit(tx)

            self.assertFalse((self.root / ".filetx/write.lock").exists())
            self.assertEqual(self.storage.recover().status, "committed")
            self.assertTrue(self.storage.commit(tx).replayed)
            self.assertEqual(dict(self.storage.snapshot(("data",)).files), {
                "data/a": FileImage(b"one"), "data/b": FileImage(b"two"),
            })
            (self.root / "data/a").write_bytes(b"external")

            self.assertTrue(self.storage.replay(tx.identifier, tx.intent).replayed)
            self.assertEqual((self.root / "data/a").read_bytes(), b"external")

    def test_windows_rollback_restores_original_contents(self):
        (self.root / "data").mkdir()
        (self.root / "data/a").write_bytes(b"before")
        snapshot = self.storage.snapshot(("data",))
        tx = FileTransaction("rollback", "replace", snapshot, (
            FileChange("data/a", snapshot.files["data/a"], FileImage(b"after", 0o755)),
            FileChange("data/b", None, FileImage(b"new")),
        ))

        with self.assertRaises(Crash):
            InterruptedStorage(self.root, 1, platform=self.platform).commit(tx)

        self.assertEqual(self.storage.recover(rollback=True).status, "rolled-back")
        self.assertEqual(dict(self.storage.snapshot(("data",)).files), dict(snapshot.files))

    def test_directory_sync_is_noop_on_windows(self):
        with patch.object(platform.os, "open", side_effect=AssertionError("Directory open")):
            self.platform.fsync_directory(self.root)

    def test_unsafe_windows_paths_and_journal_aliases_are_rejected(self):
        for path in ("C:outside", "C:/outside", "data/file:stream", "data/NUL.txt",
                     "data/CON", "data/end.", "data/end ", "data/a?b", ".FILETX"):
            with self.subTest(path=path), self.assertRaises(StorageError) as caught:
                self.storage.snapshot((path,))

            self.assertEqual(caught.exception.code, "storage.path")

    def test_case_aliases_cannot_be_scopes_or_distinct_files(self):
        with self.assertRaises(StorageError) as caught:
            self.storage.snapshot(("data", "DATA/sub"))

        self.assertEqual(caught.exception.code, "storage.scopes")
        snapshot = self.storage.snapshot(("data",))
        tx = FileTransaction("alias", "create", snapshot, (
            FileChange("data/a", None, FileImage(b"one")),
            FileChange("data/A", None, FileImage(b"two")),
        ))

        with self.assertRaises(StorageError) as caught:
            self.storage.commit(tx)

        self.assertEqual(caught.exception.code, "storage.path_overlap")
        self.assertFalse((self.root / ".filetx/transaction.json").exists())


if __name__ == "__main__":
    unittest.main()
