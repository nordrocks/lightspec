"""Реальные файлы, сбои между шагами, конкуренция и восстановление копий."""

from dataclasses import replace
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from skills.filetx import FileStorage
from skills.filetx import FileChange, FileImage, FileTransaction, StorageError


class Crash(BaseException):
    pass


class InterruptedStorage(FileStorage):
    def __init__(self, root, after, **kwargs):
        super().__init__(root, **kwargs)
        self.remaining = after

    def _write_image(self, path, image):
        if self.remaining == 0:
            raise Crash()
        super()._write_image(path, image)
        self.remaining -= 1
        if self.remaining == 0:
            raise Crash()


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.storage = FileStorage(self.root)
        self.put("data/old.md", b"old\r\n")
        self.put("data/deleted.md", b"delete me")
        self.put("data/read-only-dependency.md", b"context")

    def put(self, name, content, mode=0o644):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        path.chmod(mode)

    def transaction(self, identifier="operation"):
        snapshot = self.storage.snapshot(("data",))
        return FileTransaction(identifier, "close feature", snapshot, (
            FileChange("data/old.md", snapshot.files["data/old.md"], FileImage(b"new\x00bytes", 0o755)),
            FileChange("data/new.md", None, FileImage(b"added")),
            FileChange("data/deleted.md", snapshot.files["data/deleted.md"], None)))

    def final(self):
        self.assertEqual((self.root / "data/old.md").read_bytes(), b"new\x00bytes")
        self.assertEqual((self.root / "data/old.md").stat().st_mode & 0o777, 0o755)
        self.assertEqual((self.root / "data/new.md").read_bytes(), b"added")
        self.assertFalse((self.root / "data/deleted.md").exists())
        self.assertEqual((self.root / "data/read-only-dependency.md").read_bytes(), b"context")

    def error(self, code, function, *args, **kwargs):
        with self.assertRaises(StorageError) as caught:
            function(*args, **kwargs)
        self.assertEqual(caught.exception.code, code, str(caught.exception))

    def test_create_replace_delete_modes_and_safe_repeat(self):
        transaction = self.transaction()
        receipt = self.storage.commit(transaction)
        self.assertEqual(receipt.status, "committed")
        self.assertFalse(receipt.replayed)
        self.final()
        self.assertTrue(self.storage.commit(transaction).replayed)
        self.assertTrue(self.storage.replay(transaction.identifier, transaction.intent).replayed)
        self.assertFalse((self.root / ".filetx/transaction.json").exists())

    def test_empty_file_differs_from_missing_file(self):
        snapshot = self.storage.snapshot(("empty",))
        transaction = FileTransaction("empty", "create", snapshot, (FileChange("empty/file", None, FileImage(b"")),))
        self.storage.commit(transaction)
        self.assertTrue((self.root / "empty/file").is_file())

    def test_crashes_before_and_after_every_file_step_can_complete(self):
        transaction = self.transaction()
        for after in range(4):
            with self.subTest(after=after), tempfile.TemporaryDirectory() as directory:
                target = Path(directory)
                for name, image in transaction.snapshot.files.items():
                    path = target / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(image.content)
                    path.chmod(image.mode)
                interrupted = InterruptedStorage(target, after)
                with self.assertRaises(Crash):
                    interrupted.commit(transaction)
                normal = FileStorage(target)
                self.error("storage.recovery_required", normal.commit, transaction)
                self.error("storage.recovery_required", normal.snapshot, ("data",))
                self.assertEqual(normal.recover().status, "committed")
                self.assertEqual(dict(normal.snapshot(("data",)).files), normal._final(transaction))

    def test_rollback_restores_every_previous_file_and_mode(self):
        transaction = self.transaction()
        with self.assertRaises(Crash):
            InterruptedStorage(self.root, 2).commit(transaction)
        receipt = self.storage.recover(rollback=True)
        self.assertEqual(receipt.status, "rolled-back")
        self.assertEqual(dict(self.storage.snapshot(("data",)).files), dict(transaction.snapshot.files))
        self.error("storage.rolled_back", self.storage.commit, transaction)

    def test_interrupted_rollback_resumes_rollback_by_default(self):
        transaction = self.transaction()
        with self.assertRaises(Crash):
            InterruptedStorage(self.root, 2).commit(transaction)
        with self.assertRaises(Crash):
            InterruptedStorage(self.root, 1).recover(rollback=True)
        self.assertEqual(self.storage.recover().status, "rolled-back")
        self.assertEqual(dict(self.storage.snapshot(("data",)).files), dict(transaction.snapshot.files))

    def test_external_edit_blocks_complete_and_rollback_without_overwriting_it(self):
        transaction = self.transaction()
        with self.assertRaises(Crash):
            InterruptedStorage(self.root, 1).commit(transaction)
        self.put("data/old.md", b"outside edit")
        for rollback in (False, True):
            self.error("storage.external_change", self.storage.recover, rollback=rollback)
            self.assertEqual((self.root / "data/old.md").read_bytes(), b"outside edit")
            self.assertTrue((self.root / ".filetx/transaction.json").exists())
        # Агент может отдельно разрешить конфликт; копии и журнал сохранены.
        self.put("data/old.md", b"new\x00bytes", 0o755)
        self.storage.recover(rollback=False)
        self.final()

    def test_dependency_edit_addition_and_missing_file_invalidate_preparation(self):
        for path, value in [("data/read-only-dependency.md", b"changed"), ("data/extra", b"new")]:
            transaction = self.transaction()
            self.put(path, value)
            self.error("storage.external_change", self.storage.commit, transaction)
            self.assertEqual((self.root / "data/old.md").read_bytes(), b"old\r\n")
            self.assertFalse((self.root / ".filetx/transaction.json").exists())
        transaction = self.transaction()
        (self.root / "data/deleted.md").unlink()
        self.error("storage.external_change", self.storage.commit, transaction)

    def test_recovery_checks_unwritten_dependencies_and_unexpected_files(self):
        transaction = self.transaction()
        with self.assertRaises(Crash):
            InterruptedStorage(self.root, 1).commit(transaction)
        self.put("data/unexpected", b"keep")
        self.error("storage.external_change", self.storage.recover)
        self.assertFalse((self.root / "data/new.md").exists())
        self.assertEqual((self.root / "data/unexpected").read_bytes(), b"keep")

    def test_write_lock_excludes_other_handles(self):
        transaction = self.transaction()
        with self.storage._locked():
            contender = FileStorage(self.root)
            self.error("storage.busy", contender.snapshot, ("data",))
            self.error("storage.busy", contender.commit, transaction)
            self.error("storage.busy", contender.recover)
        self.storage.commit(transaction)
        self.final()

    def test_journal_after_commit_marker_finishes_without_reapplying_or_rollback(self):
        class BeforeReceipt(FileStorage):
            def _finish(self, record, transaction):
                raise Crash()
        transaction = self.transaction()
        with self.assertRaises(Crash):
            BeforeReceipt(self.root).commit(transaction)
        self.final()
        self.assertEqual(self.storage.recover(rollback=True).status, "committed")
        self.assertTrue(self.storage.replay(transaction.identifier, transaction.intent).replayed)

    def test_journal_preparation_failure_does_not_change_documents(self):
        class BeforeJournal(FileStorage):
            def _save(self, path, record):
                raise Crash()
        transaction = self.transaction()
        with self.assertRaises(Crash):
            BeforeJournal(self.root).commit(transaction)
        self.assertEqual(dict(self.storage.snapshot(("data",)).files), dict(transaction.snapshot.files))

    def test_same_id_cannot_mean_another_request_or_change_set(self):
        transaction = self.transaction()
        self.storage.commit(transaction)
        self.error("storage.identity_conflict", self.storage.replay, transaction.identifier, "another intent")
        self.error("storage.identity_conflict", self.storage.commit, replace(transaction, changes=()))

    def test_replay_checks_final_files_and_does_not_reapply_old_content(self):
        transaction = self.transaction()
        self.storage.commit(transaction)
        self.put("data/new.md", b"later edit")
        self.error("storage.external_change", self.storage.replay, transaction.identifier, transaction.intent)
        self.assertEqual((self.root / "data/new.md").read_bytes(), b"later edit")

    def test_invalid_paths_scopes_changes_and_symlinks_are_rejected(self):
        transaction = self.transaction()
        for name in ("../outside", "/outside", "data/../outside", ".filetx/override", "data//bad", "data/./bad"):
            with self.subTest(name=name):
                change = FileChange(name, None, FileImage(b"unsafe"))
                self.error("storage.path", self.storage.commit, replace(transaction, changes=(change,)))
        self.error("storage.scopes", self.storage.snapshot, ("data", "data/nested"))
        (self.root / "data/link").symlink_to(self.root / "data/old.md")
        self.error("storage.symlink", self.storage.snapshot, ("data",))

    def test_symlink_in_service_directory_is_not_followed(self):
        # Заменяем только тестовую служебную папку до первого вызова адаптера.
        (self.root / ".filetx").symlink_to(self.root / "data", target_is_directory=True)
        self.error("storage.symlink", self.storage.snapshot, ("data",))

    def test_corrupt_journal_is_preserved_and_never_treated_as_success(self):
        self.storage.snapshot(("data",))
        journal = self.root / ".filetx/transaction.json"
        journal.write_bytes(b'{"version": 1, "version": 2}')
        self.error("storage.corrupt_journal", self.storage.recover)
        self.assertEqual(journal.read_bytes(), b'{"version": 1, "version": 2}')

    def test_no_pending_operation_is_explicit(self):
        self.error("storage.no_pending", self.storage.recover)

    def test_directory_at_file_destination_is_rejected_before_journal(self):
        transaction = self.transaction()
        (self.root / "data/new.md").mkdir()
        self.error("storage.file_type", self.storage.commit, transaction)
        self.assertFalse((self.root / ".filetx/transaction.json").exists())
        self.assertEqual((self.root / "data/old.md").read_bytes(), b"old\r\n")

    def test_hard_process_exit_releases_lock_and_staged_copies_do_not_pollute_scope(self):
        code = '''
import os, sys, tempfile
from pathlib import Path
from skills.filetx import FileStorage
from skills.filetx import FileChange, FileImage, FileTransaction
class Killed(FileStorage):
    def _atomic(self, path, data, mode=0o600):
        if sys.argv[2] == 'staging' and path == self.root / 'data/old.md':
            staging = self._metadata('staging')
            self._mkdir(staging)
            descriptor, name = tempfile.mkstemp(dir=staging)
            os.write(descriptor, data)
            os.fsync(descriptor)
            os._exit(92)
        super()._atomic(path, data, mode)
    def _write_image(self, path, image):
        super()._write_image(path, image)
        os._exit(91)
storage = Killed(sys.argv[1])
snapshot = storage.snapshot(('data',))
storage.commit(FileTransaction('killed', 'replace', snapshot, (
    FileChange('data/old.md', snapshot.files['data/old.md'], FileImage(b'after kill')),)))
'''
        for phase, exit_code in (("step", 91), ("staging", 92)):
            with self.subTest(phase=phase), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                (root / "data").mkdir()
                (root / "data/old.md").write_bytes(b"before kill")
                process = subprocess.run([sys.executable, "-c", code, str(root), phase],
                    cwd=Path(__file__).resolve().parents[3], capture_output=True, timeout=10)
                self.assertEqual(process.returncode, exit_code, process.stderr.decode())
                normal = FileStorage(root)
                self.assertEqual(normal.recover().status, "committed")
                self.assertEqual((root / "data/old.md").read_bytes(), b"after kill")
                self.assertEqual(set(normal.snapshot(("data",)).files), {"data/old.md"})


if __name__ == "__main__":
    unittest.main()
