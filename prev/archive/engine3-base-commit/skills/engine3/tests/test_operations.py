"""Сквозные операции с реальными Registry и временным файловым workspace."""

from pathlib import Path
import tempfile
import unittest

from skills.engine3 import DocumentValidator, WorkspaceBuilder
from skills.engine3.adapters import FileStorage
from skills.engine3.core.models.delta import BaseSnapshot
from skills.engine3.core.models.process import Event, TransitionRequest
from skills.engine3.operations import FileImage, Operations
from skills.engine3.tests.test_formats import FormatTestCase, PROJECT
from skills.engine3.adapters.inputs import load_profile
from skills.engine3.tests import test_process as examples
from skills.filetx.tests.test_storage import Crash, InterruptedStorage


F, A, H, X, P, T = examples.F, examples.A, examples.H, examples.X, examples.P, examples.T
SHA = examples.SHA
ACTIVE = "specs/new/login"
ARCHIVED = "specs/archive/login"


class OperationTests(FormatTestCase):
    doc = examples.ProcessTests.doc
    spec = examples.ProcessTests.spec
    plan = examples.ProcessTests.plan
    report = examples.ProcessTests.report
    contract = examples.ProcessTests.contract

    def setUp(self):
        super().setUp()
        definitions, _ = self.prototypes()
        self.validator = DocumentValidator(self.compiler.compile(definitions).catalog)
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.storage = FileStorage(self.root)
        self.operations = Operations(self.validator, self.storage, profile=load_profile(PROJECT / "skills/profiles/sdd.md", self.validator))
        self.base = BaseSnapshot(WorkspaceBuilder(self.validator).build([]).workspace.views["main"], SHA)

    def put(self, path, value, mode=0o644):
        if hasattr(value, "tree"):
            from skills.engine3 import Serializer
            value = Serializer().document(value.tree).encode("utf-8")
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(value)
        target.chmod(mode)

    def read(self, path):
        return (self.root / path).read_bytes()

    def files(self):
        return {path.relative_to(self.root).as_posix(): path.read_bytes()
                for path in self.root.rglob("*") if path.is_file() and ".lightspec" not in path.parts}

    def seed(self, *, stage="IMPLEMENTED", route="full", delta=True, based_on=()):
        self.put(ACTIVE + "/spec.md", self.spec(stage, route, based_on=based_on))
        self.put(ACTIVE + "/plan.md", self.plan(status="done", implements=(X,) if delta else ()))
        self.put(ACTIVE + "/testrun.md", self.report())
        if delta:
            self.put(ACTIVE + "/delta/api.md", self.contract(added=True))

    def request(self, event, confirmed=True, reopen=False):
        return TransitionRequest(event, confirmed)

    def close(self, identifier="close-login", service=None):
        return (service or self.operations).execute(identifier, "login", self.request(Event.CLOSE), base=self.base)

    def good(self, result, status="committed"):
        self.assertTrue(result.ok, [str(item) for item in result.diagnostics])
        self.assertEqual(result.status, status)
        return result

    def bad(self, result, code):
        self.assertFalse(result.ok)
        self.assertIn(code, {item.code for item in result.diagnostics}, [str(item) for item in result.diagnostics])

    def test_forward_operation_replays_a_receipt_using_the_previous_intent_contract(self):
        import json
        from dataclasses import replace
        self.seed()
        legacy_intent = json.dumps({"feature": "login", "event": "close", "confirmed": True,
            "reopen": None, "base_commit": SHA, "layout": vars(self.operations.layout),
            "reopen_main": None}, sort_keys=True)
        result = self.good(self.operations.prepare("legacy-close", "login", self.request(Event.CLOSE), base=self.base), "prepared")
        self.storage.commit(replace(result.prepared.transaction, intent=legacy_intent))
        before = self.files()
        self.good(self.close("legacy-close"), "replayed")
        self.assertEqual(self.files(), before)

    def test_close_writes_main_archives_every_material_and_sets_closed(self):
        self.seed()
        self.put(ACTIVE + "/review.txt", b"notes")
        self.put(ACTIVE + "/assets/empty.bin", b"")
        self.put(ACTIVE + "/verify.sh", b"#!/bin/sh\nexit 0\n", 0o755)
        self.good(self.close())
        self.assertFalse((self.root / ACTIVE).exists())
        self.assertIn(b"Status: CLOSED", self.read(ARCHIVED + "/spec.md"))
        main = self.read("specs/main/api.md")
        self.assertIn(f"ref:{F}".encode(), main)
        self.assertNotIn(b"Change:", main)
        self.assertIn(b"Change: ADDED", self.read(ARCHIVED + "/delta/api.md"))
        self.assertEqual(self.read(ARCHIVED + "/review.txt"), b"notes")
        self.assertEqual(self.read(ARCHIVED + "/assets/empty.bin"), b"")
        self.assertEqual((self.root / ARCHIVED / "verify.sh").stat().st_mode & 0o777, 0o755)
        self.assertIn(b"[Login](ref:", self.read(ARCHIVED + "/plan.md"))

    def test_same_close_request_replays_without_loading_missing_active_materials(self):
        self.seed()
        self.good(self.close())
        before = self.files()
        self.good(self.close(), "replayed")
        self.assertEqual(self.files(), before)
        self.bad(self.operations.execute("close-login", "other", self.request(Event.CLOSE), base=self.base),
                 "storage.identity_conflict")

    def test_new_close_id_does_not_infer_completion_from_source_or_closed_status(self):
        self.seed()
        self.good(self.close())
        before = self.files()
        self.bad(self.close("another-close"), "process.event")
        self.assertEqual(self.files(), before)

    def test_full_route_updates_only_active_materials_until_close(self):
        self.seed(stage="DRAFT")
        for index, event in enumerate((Event.APPROVE_SPEC, Event.APPROVE_PLAN, Event.COMPLETE, Event.CLOSE)):
            self.good(self.operations.execute(f"event-{index}", "login", self.request(event), base=self.base))
            if event != Event.CLOSE:
                self.assertFalse((self.root / "specs/main/api.md").exists())
                self.assertFalse((self.root / ARCHIVED).exists())
        self.assertIn(b"Status: CLOSED", self.read(ARCHIVED + "/spec.md"))

    def test_quick_without_delta_still_archives_spec_plan_and_manual_report(self):
        self.seed(stage="DRAFT", route="quick", delta=False)
        for index, event in enumerate((Event.APPROVE_PLAN, Event.COMPLETE, Event.CLOSE)):
            self.good(self.operations.execute(f"quick-{index}", "login", self.request(event), base=self.base))
        self.assertFalse((self.root / "specs/main").exists())
        self.assertTrue((self.root / ARCHIVED / "plan.md").is_file())

    def test_preparation_failure_changes_no_managed_file(self):
        self.seed()
        self.put(ACTIVE + "/testrun.md", self.report(result="failed"))
        before = self.files()
        self.bad(self.close(), "profile.equals")
        self.assertEqual(self.files(), before)
        self.assertFalse((self.root / ".lightspec/transaction.json").exists())

    def test_spec_approval_and_return_do_not_parse_unneeded_invalid_materials(self):
        self.seed(stage="DRAFT")
        self.put(ACTIVE + "/plan.md", b"not a plan")
        self.put(ACTIVE + "/testrun.md", b"not a report")
        self.good(self.operations.execute("spec-only", "login", self.request(Event.APPROVE_SPEC), base=self.base))
        self.put(ACTIVE + "/delta/api.md", b"not parseable delta")
        self.good(self.operations.execute("return", "login", self.request(Event.REVISE_SPEC)))
        self.assertIn(b"Status: DRAFT", self.read(ACTIVE + "/spec.md"))
        self.assertEqual(self.read(ACTIVE + "/delta/api.md"), b"not parseable delta")

    def test_external_change_after_prepare_invalidates_entire_write_set(self):
        self.seed()
        result = self.good(self.operations.prepare("prepared", "login", self.request(Event.CLOSE), base=self.base), "prepared")
        self.put(ACTIVE + "/notes.txt", b"new material after preparation")
        before = self.files()
        self.bad(self.operations.commit(result.prepared), "storage.external_change")
        self.assertEqual(self.files(), before)
        self.assertFalse((self.root / ".lightspec/transaction.json").exists())

    def test_interrupted_close_requires_recovery_and_never_reports_success_early(self):
        self.seed()
        service = Operations(self.validator, InterruptedStorage(self.root, 1, journal_dir=".lightspec"))
        with self.assertRaises(Crash):
            self.close(service=service)
        self.assertTrue((self.root / ".lightspec/transaction.json").exists())
        self.bad(self.close(), "storage.recovery_required")
        self.good(self.operations.recover())
        self.assertIn(b"Status: CLOSED", self.read(ARCHIVED + "/spec.md"))
        self.good(self.close(), "replayed")

    def test_rollback_interrupted_close_restores_main_and_all_active_materials(self):
        self.seed()
        before = self.files()
        with self.assertRaises(Crash):
            self.close(service=Operations(self.validator, InterruptedStorage(self.root, 2, journal_dir=".lightspec")))
        self.good(self.operations.recover(rollback=True), "rolled-back")
        self.assertEqual(self.files(), before)
        self.bad(self.close(), "storage.rolled_back")
        self.good(self.close("new-close"))

    def test_reopen_uses_prepared_main_preserves_id_base_and_conflicting_delta(self):
        self.seed()
        self.good(self.close())
        self.put(ARCHIVED + "/delta/api.md", b"conflicting and incomplete delta")
        request = self.request(Event.REVISE_SPEC, reopen=True)
        self.good(self.operations.execute("reopen", "login", request, reopen_main={}))
        self.assertFalse((self.root / ARCHIVED).exists())
        self.assertFalse((self.root / "specs/main/api.md").exists())
        self.assertIn(b"Status: DRAFT", self.read(ACTIVE + "/spec.md"))
        self.assertIn(SHA.encode(), self.read(ACTIVE + "/spec.md"))
        self.assertIn(F.encode(), self.read(ACTIVE + "/spec.md"))
        self.assertEqual(self.read(ACTIVE + "/delta/api.md"), b"conflicting and incomplete delta")
        self.good(self.operations.execute("reopen", "login", request, reopen_main={}), "replayed")

    def test_reopening_requires_main_and_rejects_a_result_that_still_contains_f(self):
        self.seed()
        self.good(self.close())
        request = self.request(Event.REVISE_PLAN, reopen=True)
        before = self.files()
        self.bad(self.operations.execute("no-main", "login", request), "operation.reopen_main")
        self.bad(self.operations.execute("wrong-main", "login", request,
            reopen_main={"api.md": FileImage(self.read("specs/main/api.md"))}), "workspace.reference_missing")
        self.assertEqual(self.files(), before)

    def test_reopen_preparation_checks_destination(self):
        self.seed()
        self.good(self.close())
        self.put(ACTIVE + "/notes.txt", b"occupied")
        self.bad(self.operations.execute("occupied", "login", self.request(Event.REVISE_PLAN, reopen=True),
            reopen_main={}), "operation.active_occupied")
        self.assertEqual(self.read(ACTIVE + "/notes.txt"), b"occupied")

    def test_interrupted_reopen_can_roll_back_to_closed_archive(self):
        self.seed()
        self.good(self.close())
        before = self.files()
        service = Operations(self.validator, InterruptedStorage(self.root, 1, journal_dir=".lightspec"))
        with self.assertRaises(Crash):
            service.execute("reopen", "login", self.request(Event.REVISE_PLAN, reopen=True), reopen_main={})
        self.good(self.operations.recover(rollback=True), "rolled-back")
        self.assertEqual(self.files(), before)

    def test_unknown_utf8_and_bad_paths_fail_before_writing(self):
        self.seed()
        self.put(ACTIVE + "/spec.md", b"\xff")
        self.bad(self.close(), "operation.encoding")
        self.bad(self.operations.execute("bad", "../outside", self.request(Event.CLOSE)), "storage.path")

    def test_archive_destination_with_sidecars_is_not_overwritten(self):
        self.seed()
        self.put(ARCHIVED + "/notes.txt", b"keep")
        before = self.files()
        self.bad(self.close(), "operation.missing_file")
        self.assertEqual(self.files(), before)

    def seed_archive(self, main, delta):
        archived = self.spec("CLOSED", identifier=A)
        self.put("specs/archive/base/spec.md", archived)
        self.put("specs/archive/base/delta/api.md", delta)
        self.put("specs/main/api.md", main)
        built = WorkspaceBuilder(self.validator).build([archived, main])
        self.assertTrue(built.ok, built.diagnostics)
        self.base = BaseSnapshot(built.workspace.views["main"], SHA)

    def test_rename_syncs_live_and_current_refs_without_rewriting_historical_archive(self):
        from skills.engine3 import Serializer
        other_id = "00000000000000ff"
        other = f'''## Other {{id="{other_id}"}}
Source: [base](ref:{A})
Type: operation
Input: [Login](ref:{X})

Операция вызывает login. [Авторская подпись](doc:{H})
'''
        other_delta = other.replace("Source:", f"Change: ADDED\nParent: [API](ref:{H})\nSource:", 1)
        main = self.doc("api.md", Serializer().document(self.contract(A).tree) + other)
        initial = self.doc("api.md", Serializer().document(self.contract(A, True).tree) + other_delta)
        self.seed_archive(main, initial)
        old_archive = self.read("specs/archive/base/delta/api.md")
        self.seed(based_on=(A,))
        delta = f'''## New login {{id="{X}"}}
Change: MODIFIED
Parent: [API](ref:{H})
Previous: [base](ref:{A})
Source: [feature](ref:{F})
Type: operation

Новое поведение.
'''
        self.put(ACTIVE + "/delta/api.md", delta.encode())
        self.good(self.close())
        result = self.read("specs/main/api.md")
        self.assertIn(f"Input: [New login](ref:{X})".encode(), result)
        self.assertIn(f"[Авторская подпись](doc:{H})".encode(), result)
        self.assertIn(f"Source: [Feature](ref:{A})".encode(), result)
        self.assertIn(b"[New login](ref:", self.read(ARCHIVED + "/plan.md"))
        self.assertEqual(self.read("specs/archive/base/delta/api.md"), old_archive)

    def test_reopen_preserves_independent_accepted_feature_and_old_metadata(self):
        from skills.engine3 import Serializer
        remote = examples.Q
        self.seed_archive(self.contract(A), self.contract(A, True))
        self.seed(based_on=(A,))
        local = f'''## Local login {{id="{X}"}}
Change: MODIFIED
Parent: [API](ref:{H})
Previous: [base](ref:{A})
Source: [feature](ref:{F})
Type: operation

Локальная версия.
'''
        self.put(ACTIVE + "/delta/api.md", local.encode())
        self.good(self.close())
        saved_delta = self.read(ARCHIVED + "/delta/api.md")
        accepted = self.spec("CLOSED", identifier=remote, based_on=(A,))
        remote_delta = local.replace("Local login", "Remote login").replace(F, remote).replace("Локальная версия.", "Принятая версия.")
        self.put("specs/archive/remote/spec.md", accepted)
        self.put("specs/archive/remote/delta/api.md", remote_delta.encode())
        remote_main = Serializer().document(self.contract(A).tree).replace(
            f'## Login {{id="{X}"}}\nSource: [feature](ref:{A})',
            f'## Remote login {{id="{X}"}}\nSource: [feature](ref:{remote})').replace("Вход пользователя.", "Принятая версия.")
        self.good(self.operations.execute("reopen", "login", self.request(Event.REVISE_PLAN, reopen=True),
            reopen_main={"api.md": FileImage(remote_main.encode())}))
        self.assertEqual(self.read("specs/main/api.md"), remote_main.encode())
        self.assertEqual(self.read("specs/archive/remote/delta/api.md"), remote_delta.encode())
        self.assertEqual(self.read(ACTIVE + "/delta/api.md"), saved_delta)
        self.assertIn(f"Previous: [Feature](ref:{A})".encode(), self.read(ACTIVE + "/delta/api.md"))
        self.assertIn(f"Based-on: [Feature](ref:{A})".encode(), self.read(ACTIVE + "/spec.md"))
        self.assertIn(b"Status: SPEC_APPROVED", self.read(ACTIVE + "/spec.md"))

    def test_read_loads_separate_feature_view_and_query_context_without_writing(self):
        from skills.engine3 import WorkspaceQueries
        self.seed()
        before = self.files()
        result = self.operations.load("login", base=self.base)
        self.assertTrue(result.ok, result.diagnostics)
        self.assertNotIn(X, result.workspace.views["main"].objects)
        self.assertIn(X, result.workspace.views[F].objects)
        query = WorkspaceQueries(result.workspace, F)
        self.assertIn(X, [hit.object.identifier for hit in query.search("Login").items])
        self.assertEqual(self.files(), before)
        self.good(self.close())
        current = self.operations.load()
        self.assertTrue(current.ok, current.diagnostics)
        self.assertEqual(current.workspace.views["main"].objects[X].source, F)

    def test_read_delta_requires_base_and_pending_journal_blocks_reads(self):
        self.seed()
        self.bad(self.operations.load("login"), "operation.base_required")
        with self.assertRaises(Crash):
            self.close(service=Operations(self.validator, InterruptedStorage(self.root, 1, journal_dir=".lightspec")))
        self.bad(self.operations.load(), "storage.recovery_required")


if __name__ == "__main__":
    unittest.main()
