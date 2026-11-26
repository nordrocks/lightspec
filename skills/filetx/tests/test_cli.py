"""Public JSON contract and standalone installation without document engines."""

import base64
from copy import deepcopy
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from skills.filetx import FileStorage
from skills.filetx import platform
from skills.filetx.cli import main
from skills.filetx.tests.test_storage import Crash, InterruptedStorage

PACKAGE = Path(__file__).resolve().parents[1]


def image(data, mode=0o644):
    return {"data": base64.b64encode(data).decode("ascii"), "mode": mode}


class CLITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "data").mkdir()
        (self.root / "data/old").write_bytes(b"old\r\n")

    def cli(self, *args, payload=None, raw=None, ok=True, journal=".filetx"):
        output = io.StringIO()
        source = raw if raw is not None else json.dumps(payload)
        code = main(["--root", str(self.root), "--journal-dir", journal, *args],
                    stdin=io.StringIO(source), stdout=output)
        value = json.loads(output.getvalue())
        self.assertEqual(value["version"], 1)
        self.assertEqual(value["ok"], ok, value)
        self.assertEqual(code, 0 if ok else 1, value)

        return value.get("data") if ok else value["error"]

    def transaction(self):
        snapshot = self.cli("snapshot", "--scope", "data")

        return {"version": 1, "id": "binary-write", "intent": "opaque request", "snapshot": snapshot,
                "changes": [{"path": "data/old", "before": snapshot["files"]["data/old"], "after": None},
                            {"path": "data/new", "before": None, "after": image(b"\x00\xff\r\n", 0o755)}]}

    def test_snapshot_apply_and_replay_preserve_bytes_modes_and_presence(self):
        tx = self.transaction()
        self.assertEqual(tx["snapshot"]["files"]["data/old"], image(b"old\r\n"))
        receipt = self.cli("apply", "--input", "-", payload=tx)
        self.assertEqual(receipt, {"id": tx["id"], "status": "committed", "replayed": False})
        self.assertFalse((self.root / "data/old").exists())
        self.assertEqual((self.root / "data/new").read_bytes(), b"\x00\xff\r\n")
        self.assertEqual(platform.DEFAULT_PLATFORM.file_mode((self.root / "data/new").stat().st_mode), platform.DEFAULT_PLATFORM.file_mode(0o755))
        self.assertTrue(self.cli("apply", "--input", "-", payload=tx)["replayed"])
        replay = {key: tx[key] for key in ("version", "id", "intent")}
        self.assertTrue(self.cli("replay", "--input", "-", payload=replay)["replayed"])
        (self.root / "data/new").write_bytes(b"later")
        replay["intent"] = "another intent"
        self.assertTrue(self.cli("replay", "--input", "-", payload=replay)["replayed"])
        self.assertTrue(self.cli("apply", "--input", "-", payload=tx)["replayed"])
        self.assertEqual((self.root / "data/new").read_bytes(), b"later")
        self.assertEqual(json.loads((self.root / ".filetx/receipts/binary-write.json").read_bytes()),
                         {"status": "committed"})

    def test_replay_of_unknown_request_returns_null(self):
        self.assertIsNone(self.cli("replay", "--input", "-", payload={
            "version": 1, "id": "unknown", "intent": "request"}))

    def test_versions_and_malformed_payloads_fail_without_document_writes(self):
        tx = self.transaction()
        cases = []

        for version in (None, True, 2, "1"):
            value = deepcopy(tx)
            value["version"] = version
            cases.append((value, "input.version"))

        for change in ("bad-base64", "bad-mode", "missing-field", "extra-field", "null-snapshot-image", "non-string-scope", "non-array-changes"):
            value = deepcopy(tx)

            if change == "bad-base64":
                value["changes"][1]["after"]["data"] = "!!"
            elif change == "bad-mode":
                value["changes"][1]["after"]["mode"] = True
            elif change == "missing-field":
                value.pop("intent")
            elif change == "extra-field":
                value["unexpected"] = 1
            elif change == "null-snapshot-image":
                value["snapshot"]["files"]["data/old"] = None
            elif change == "non-string-scope":
                value["snapshot"]["scopes"] = [False]
            else:
                value["changes"] = {}

            cases.append((value, "input.invalid"))

        for value, code in cases:
            with self.subTest(value=value):
                self.assertEqual(self.cli("apply", "--input", "-", payload=value, ok=False)["code"], code)
                self.assertEqual((self.root / "data/old").read_bytes(), b"old\r\n")
                self.assertFalse((self.root / "data/new").exists())
                self.assertFalse((self.root / ".filetx/transaction.json").exists())

        for raw in ('{"version":1,"version":1}', '{', '[]',
                    '{"version":1,"snapshot":{"files":{"data/a":{"data":"","data":""}}}}'):
            self.assertIn(self.cli("apply", "--input", "-", raw=raw, ok=False)["code"], {"input.json", "input.invalid"})

    def test_input_file_and_external_dependency_guard(self):
        tx = self.transaction()
        source = self.root / "request.json"
        source.write_text(json.dumps(tx))
        (self.root / "data/unexpected").write_bytes(b"outside")
        error = self.cli("apply", "--input", str(source), ok=False)
        self.assertEqual(error["code"], "storage.external_change")
        self.assertEqual((self.root / "data/old").read_bytes(), b"old\r\n")
        self.assertFalse((self.root / ".filetx/transaction.json").exists())

    def test_recovery_can_complete_or_rollback_a_library_transaction(self):
        from skills.filetx.codec import transaction_input
        original_root = self.root

        for rollback in (False, True):
            with self.subTest(rollback=rollback):
                self.root = original_root / str(rollback)
                (self.root / "data").mkdir(parents=True)
                (self.root / "data/old").write_bytes(b"old\r\n")
                tx = self.transaction()

                with self.assertRaises(Crash):
                    InterruptedStorage(self.root, 1).commit(transaction_input(tx))

                flag = "--rollback" if rollback else "--complete"
                receipt = self.cli("recover", flag)
                self.assertEqual(receipt["status"], "rolled-back" if rollback else "committed")

                if rollback:
                    self.assertEqual((self.root / "data/old").read_bytes(), b"old\r\n")
                    self.assertFalse((self.root / "data/new").exists())
                else:
                    self.assertFalse((self.root / "data/old").exists())
                    self.assertEqual((self.root / "data/new").read_bytes(), b"\x00\xff\r\n")

        self.root = original_root

    def test_lock_and_argument_errors_are_json(self):
        if not platform.WINDOWS:
            journal = self.root / ".filetx"
            journal.mkdir()

            with FileStorage(self.root).platform.exclusive_lock(journal / "write.lock"):
                self.assertEqual(self.cli("snapshot", "--scope", "data", ok=False)["code"], "storage.busy")

        self.assertEqual(self.cli("recover", "--complete", "--rollback", ok=False)["code"], "input.arguments")
        self.assertEqual(self.cli("recover", ok=False)["code"], "storage.no_pending")

    def test_custom_nested_journal_is_excluded(self):
        self.cli("snapshot", "--scope", "data", journal="service/journal")
        self.assertEqual((self.root / "service/journal/write.lock").is_file(), not platform.WINDOWS)

        for scope in ("service", "service/journal", "service/journal/receipts"):
            self.assertEqual(self.cli("snapshot", "--scope", scope, journal="service/journal", ok=False)["code"], "storage.path")

        self.assertEqual(self.cli("snapshot", "--scope", "data", journal="../outside", ok=False)["code"], "storage.path")

    @unittest.skipIf(platform.WINDOWS, "Creating symlinks may require Windows privileges")
    def test_symlink_in_custom_journal_path_is_rejected(self):
        (self.root / "linked").symlink_to(self.root / "data", target_is_directory=True)
        self.assertEqual(self.cli("snapshot", "--scope", "data", journal="linked/journal", ok=False)["code"], "storage.symlink")

    def test_only_the_selected_journal_directory_is_reserved(self):
        # Generic storage has no knowledge of another application's metadata name.
        (self.root / ".lightspec").mkdir()
        (self.root / ".lightspec/file").write_bytes(b"plain file")
        snapshot = self.cli("snapshot", "--scope", ".lightspec")
        self.assertEqual(snapshot["files"][".lightspec/file"], image(b"plain file"))

    def test_standalone_installation_runs_library_tests_and_both_cli_entrypoints(self):
        installed = self.root / "installed"
        target = installed / "skills/filetx"
        shutil.copytree(PACKAGE, target, ignore=shutil.ignore_patterns("__pycache__"))

        for command in ([sys.executable, str(target)], [sys.executable, "-m", "skills.filetx"]):
            process = subprocess.run([*command, "--root", str(self.root), "snapshot", "--scope", "data"],
                cwd=installed, capture_output=True, text=True, timeout=10)
            self.assertEqual(process.returncode, 0, process.stderr)
            self.assertTrue(json.loads(process.stdout)["ok"])

        check = subprocess.run([sys.executable, "-c",
            "import sys; import skills.filetx; assert not any('engine3' in n for n in sys.modules)"],
            cwd=installed, capture_output=True, text=True, timeout=10)
        self.assertEqual(check.returncode, 0, check.stderr)
        tests = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(target / "tests"), "-p", "test_storage.py"],
            cwd=installed, capture_output=True, text=True, timeout=20)
        self.assertEqual(tests.returncode, 0, tests.stderr)


if __name__ == "__main__":
    unittest.main()
