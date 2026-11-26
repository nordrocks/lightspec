"""Read unchanged version 1 journals saved before the filetx extraction."""

import base64
import json
from pathlib import Path
import tempfile
import unittest

from skills.filetx import FileImage, FileStorage
from skills.filetx import platform

FIXTURES = Path(__file__).with_name("fixtures")


class LegacyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.pending = json.loads((FIXTURES / "legacy-pending.json").read_text())
        self.receipt = json.loads((FIXTURES / "legacy-receipt.json").read_text())

    def materialize(self, files):
        for name, image in files.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(base64.b64decode(image["data"]))
            path.chmod(image["mode"])

    def expected(self, files):
        return {name: FileImage(base64.b64decode(image["data"]), platform.DEFAULT_PLATFORM.file_mode(image["mode"]))
                for name, image in files.items()}

    def final_files(self):
        files = dict(self.pending["files"])

        for change in self.pending["changes"]:
            if change["after"] is None:
                files.pop(change["path"], None)
            else:
                files[change["path"]] = change["after"]

        return files

    def write_metadata(self, name, value):
        path = self.root / ".lightspec" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value))

    def test_complete_legacy_pending_journal_and_save_minimal_receipt(self):
        self.materialize(self.pending["files"])
        first = self.pending["changes"][0]
        self.materialize({first["path"]: first["after"]})
        self.write_metadata("transaction.json", self.pending)
        storage = FileStorage(self.root, journal_dir=".lightspec")
        self.assertEqual(storage.recover().status, "committed")
        self.assertEqual(dict(storage.snapshot(("data",)).files), self.expected(self.final_files()))
        saved = json.loads((self.root / ".lightspec/receipts/legacy-v1.json").read_text())
        self.assertEqual(saved, {"status": "committed"})
        self.assertTrue(storage.replay("legacy-v1", self.pending["intent"]).replayed)

    def test_rollback_legacy_pending_journal(self):
        self.materialize(self.pending["files"])
        first = self.pending["changes"][0]
        self.materialize({first["path"]: first["after"]})
        self.write_metadata("transaction.json", self.pending)
        storage = FileStorage(self.root, journal_dir=".lightspec")
        self.assertEqual(storage.recover(rollback=True).status, "rolled-back")
        self.assertEqual(dict(storage.snapshot(("data",)).files), self.expected(self.pending["files"]))
        self.assertEqual(json.loads((self.root / ".lightspec/receipts/legacy-v1.json").read_bytes()),
                         {"status": "rolled-back"})

    def test_replay_compacts_legacy_receipt_without_reading_managed_files(self):
        self.write_metadata("receipts/legacy-v1.json", self.receipt)
        storage = FileStorage(self.root, journal_dir=".lightspec")
        receipt = storage.replay("legacy-v1", "any intent")
        self.assertTrue(receipt.replayed)
        self.assertEqual(json.loads((self.root / ".lightspec/receipts/legacy-v1.json").read_bytes()),
                         {"status": "committed"})
        self.assertFalse((self.root / ".lightspec/transaction.json").exists())


if __name__ == "__main__":
    unittest.main()
