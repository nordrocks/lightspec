"""Сквозные операции с реальными Registry и временным файловым workspace."""

from skills.engine3.core.models.common.builtins import Route, Stage

from pathlib import Path
import tempfile
import unittest

from skills.engine3.adapters.assembly import assemble_workspace
from skills.engine3 import DocumentValidator, WorkspaceBuilder
from skills.engine3.adapters import FileStorage
from skills.engine3.core.models.process import Event, TransitionRequest
from skills.engine3.operations import FileImage
from skills.engine3.tests.test_formats import FormatTestCase, PROJECT
from skills.engine3.adapters.inputs import load_profile
from skills.engine3.tests import test_process as examples
from skills.filetx.tests.test_storage import Crash, InterruptedStorage


F, A, H, X, P, T = examples.F, examples.A, examples.H, examples.X, examples.P, examples.T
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
        self.operations = assemble_workspace(self.validator, self.storage)[0]

    def test_authoring_receives_dependencies_without_the_workspace_operations_facade(self):
        from skills.engine3.operations import AuthoringOperations

        authoring = AuthoringOperations(self.validator, self.operations.files, self.operations.composer,
                                       self.operations.process.configuration)
        issued = authoring.identifiers(2)

        self.assertEqual(len(set(issued)), 2)
        self.assertEqual(self.files(), {})

    def test_injected_composer_files_and_render_function_are_used_for_close(self):
        from unittest.mock import Mock
        from skills.engine3.core.process import ProcessStateMachine, ProcessStageChecker
        from skills.engine3.operations import WorkspaceOperations

        self.seed()
        composer = Mock(wraps=self.operations.composer)
        render = Mock(wraps=self.operations.render)
        files = self.operations.files
        files.open = Mock(wraps=files.open)
        process = ProcessStateMachine(self.validator, self.operations.process.profile,
                                      checker=ProcessStageChecker(self.validator, composer))
        service = WorkspaceOperations(self.validator, files, process, composer, render=render)
        self.good(self.close(service=service))

        self.assertTrue(files.open.called)
        self.assertTrue(composer.compose.called)
        self.assertTrue(composer.attach.called)
        self.assertTrue(render.called)
        self.assertIn(b"Status: CLOSED", self.read(ARCHIVED + "/spec.md"))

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

    def seed(self, *, stage=Stage.IMPLEMENTED, route=Route.FULL, delta=True):
        self.put(ACTIVE + "/spec.md", self.spec(stage, route))
        self.put(ACTIVE + "/plan.md", self.plan(status="done", implements=(X,) if delta else ()))
        self.put(ACTIVE + "/testrun.md", self.report())

        if delta:
            self.put(ACTIVE + "/delta/api.md", self.contract(added=True))

    def request(self, event, confirmed=True):
        return TransitionRequest(event, confirmed)

    def close(self, identifier="close-login", service=None):
        return (service or self.operations).execute(identifier, "login", self.request(Event.CLOSE))

    def good(self, result, status="committed"):
        self.assertTrue(result.ok, [str(item) for item in result.diagnostics])
        self.assertEqual(result.status, status)

        return result

    def bad(self, result, code):
        self.assertFalse(result.ok)
        self.assertIn(code, {item.code for item in result.diagnostics}, [str(item) for item in result.diagnostics])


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
        self.good(self.operations.execute("close-login", "other", self.request(Event.CLOSE)), "replayed")
        self.assertEqual(self.files(), before)

    def test_new_close_id_does_not_infer_completion_from_source_or_closed_status(self):
        self.seed()
        self.good(self.close())
        before = self.files()
        self.bad(self.close("another-close"), "process.event")
        self.assertEqual(self.files(), before)

    def test_full_route_updates_only_active_materials_until_close(self):
        self.seed(stage=Stage.DRAFT)

        for index, event in enumerate((Event.APPROVE_SPEC, Event.APPROVE_PLAN, Event.COMPLETE, Event.CLOSE)):
            self.good(self.operations.execute(f"event-{index}", "login", self.request(event)))

            if event != Event.CLOSE:
                self.assertFalse((self.root / "specs/main/api.md").exists())
                self.assertFalse((self.root / ARCHIVED).exists())

        self.assertIn(b"Status: CLOSED", self.read(ARCHIVED + "/spec.md"))

    def test_quick_without_delta_still_archives_spec_plan_and_manual_report(self):
        self.seed(stage=Stage.DRAFT, route=Route.QUICK, delta=False)

        for index, event in enumerate((Event.APPROVE_PLAN, Event.COMPLETE, Event.CLOSE)):
            self.good(self.operations.execute(f"quick-{index}", "login", self.request(event)))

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
        self.seed(stage=Stage.DRAFT)
        self.put(ACTIVE + "/plan.md", b"not a plan")
        self.put(ACTIVE + "/testrun.md", b"not a report")
        self.good(self.operations.execute("spec-only", "login", self.request(Event.APPROVE_SPEC)))
        self.put(ACTIVE + "/delta/api.md", b"not parseable delta")
        self.good(self.operations.execute("return", "login", self.request(Event.REVISE_SPEC)))
        self.assertIn(b"Status: DRAFT", self.read(ACTIVE + "/spec.md"))
        self.assertEqual(self.read(ACTIVE + "/delta/api.md"), b"not parseable delta")

    def test_external_change_after_prepare_invalidates_entire_write_set(self):
        self.seed()
        result = self.good(self.operations.prepare("prepared", "login", self.request(Event.CLOSE)), "prepared")
        self.put(ACTIVE + "/notes.txt", b"new material after preparation")
        before = self.files()
        self.bad(self.operations.commit(result.prepared), "storage.external_change")
        self.assertEqual(self.files(), before)
        self.assertFalse((self.root / ".lightspec/transaction.json").exists())

    def test_interrupted_close_requires_recovery_and_never_reports_success_early(self):
        self.seed()
        service = assemble_workspace(self.validator, InterruptedStorage(self.root, 1, journal_dir=".lightspec"))[0]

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
            self.close(service=assemble_workspace(self.validator, InterruptedStorage(self.root, 2, journal_dir=".lightspec"))[0])

        self.good(self.operations.recover(rollback=True), "rolled-back")
        self.assertEqual(self.files(), before)
        self.bad(self.close(), "storage.rolled_back")
        self.good(self.close("new-close"))

    def test_reopen_preserves_working_main_id_and_conflicting_delta(self):
        self.seed()
        self.good(self.close())
        self.put(ARCHIVED + "/delta/api.md", b"conflicting and incomplete delta")
        main = self.read("specs/main/api.md")
        request = self.request(Event.REVISE_SPEC)
        self.good(self.operations.execute("reopen", "login", request))
        self.assertFalse((self.root / ARCHIVED).exists())
        self.assertEqual(self.read("specs/main/api.md"), main)
        self.assertIn(b"Status: DRAFT", self.read(ACTIVE + "/spec.md"))
        self.assertNotIn(b"Base-commit:", self.read(ACTIVE + "/spec.md"))
        self.assertIn(F.encode(), self.read(ACTIVE + "/spec.md"))
        self.assertEqual(self.read(ACTIVE + "/delta/api.md"), b"conflicting and incomplete delta")
        self.good(self.operations.execute("reopen", "login", request), "replayed")

    def test_reopening_does_not_parse_or_replace_conflicted_working_main(self):
        self.seed()
        self.good(self.close())
        request = self.request(Event.REVISE_PLAN)
        self.put("specs/main/api.md", b"<<<<<<< HEAD\nconflict\n=======\nother\n>>>>>>> develop\n")
        before = self.read("specs/main/api.md")
        self.good(self.operations.execute("reopen", "login", request))
        self.assertEqual(self.read("specs/main/api.md"), before)

    def test_reopen_preparation_checks_destination(self):
        self.seed()
        self.good(self.close())
        self.put(ACTIVE + "/notes.txt", b"occupied")
        self.bad(self.operations.execute("occupied", "login", self.request(Event.REVISE_PLAN)), "operation.active_occupied")
        self.assertEqual(self.read(ACTIVE + "/notes.txt"), b"occupied")

    def test_interrupted_reopen_can_roll_back_to_closed_archive(self):
        self.seed()
        self.good(self.close())
        before = self.files()
        service = assemble_workspace(self.validator, InterruptedStorage(self.root, 1, journal_dir=".lightspec"))[0]

        with self.assertRaises(Crash):
            service.execute("reopen", "login", self.request(Event.REVISE_PLAN))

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
        archived = self.spec(Stage.CLOSED, identifier=A)
        self.put("specs/archive/base/spec.md", archived)
        self.put("specs/archive/base/delta/api.md", delta)
        self.put("specs/main/api.md", main)
        built = WorkspaceBuilder(self.validator).build([archived, main])
        self.assertTrue(built.ok, built.diagnostics)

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
        self.seed()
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
        self.assertIn(f"[API](doc:{H})".encode(), result)
        self.assertIn(f"Source: [Feature](ref:{A})".encode(), result)
        self.assertIn(b"[New login](ref:", self.read(ARCHIVED + "/plan.md"))
        self.assertEqual(self.read("specs/archive/base/delta/api.md"), old_archive)
        loaded = self.operations.load()
        self.assertTrue(loaded.ok, loaded.diagnostics)
        self.assertEqual(loaded.workspace.views["main"].objects[other_id].source, A)

    def test_reopen_preserves_independent_accepted_feature_and_old_metadata(self):
        from skills.engine3 import Serializer
        remote = examples.Q
        self.seed_archive(self.contract(A), self.contract(A, True))
        self.seed()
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
        accepted = self.spec(Stage.CLOSED, identifier=remote)
        remote_delta = local.replace("Local login", "Remote login").replace(F, remote).replace("Локальная версия.", "Принятая версия.")
        self.put("specs/archive/remote/spec.md", accepted)
        self.put("specs/archive/remote/delta/api.md", remote_delta.encode())
        working_main = self.read("specs/main/api.md")
        self.good(self.operations.execute("reopen", "login", self.request(Event.REVISE_PLAN)))
        self.assertEqual(self.read("specs/main/api.md"), working_main)
        self.assertEqual(self.read("specs/archive/remote/delta/api.md"), remote_delta.encode())
        self.assertEqual(self.read(ACTIVE + "/delta/api.md"), saved_delta)
        self.assertIn(f"Previous: [Feature](ref:{A})".encode(), self.read(ACTIVE + "/delta/api.md"))
        self.assertNotIn(b"Based-on:", self.read(ACTIVE + "/spec.md"))
        self.assertIn(b"Status: SPEC_APPROVED", self.read(ACTIVE + "/spec.md"))

    def test_read_loads_separate_feature_view_and_query_context_without_writing(self):
        from skills.engine3 import WorkspaceQueries
        self.seed()
        before = self.files()
        result = self.operations.load("login")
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

    def test_read_delta_needs_only_current_main_and_pending_journal_blocks_reads(self):
        self.seed()
        self.assertTrue(self.operations.load("login").ok)

        with self.assertRaises(Crash):
            self.close(service=assemble_workspace(self.validator, InterruptedStorage(self.root, 1, journal_dir=".lightspec"))[0])

        self.bad(self.operations.load(), "storage.recovery_required")

    def target_service(self, target, storage=None):
        return assemble_workspace(self.validator, storage or self.storage,
                          profile=self.operations.process.profile, target_main=target)[0]

    def modified_delta(self, previous=A, body="Reviewed behavior."):
        return f'''## Login {{id="{X}"}}
Change: MODIFIED
Parent: [API](ref:{H})
Previous: [previous](ref:{previous})
Source: [feature](ref:{F})
Type: operation

{body}
'''.encode()

    def test_main_requires_accepted_result_and_has_no_standalone_write_api(self):
        self.assertFalse(hasattr(self.operations, "rebuild"))
        self.assertFalse(hasattr(self.operations, "prepare_rebuild"))
        self.seed(stage=Stage.DRAFT)
        before = self.files()
        self.bad(self.close(), "process.event")
        self.assertEqual(self.files(), before)
        self.seed()
        before = self.files()
        self.bad(self.operations.execute("unconfirmed", "login", TransitionRequest(Event.CLOSE)),
                 "process.confirmation")
        self.assertEqual(self.files(), before)

    def test_close_previews_are_deterministic_and_leave_main_unchanged(self):
        self.seed()
        service = self.target_service({})
        before = self.files()
        preview = self.good(service.prepare("preview", "login", self.request(Event.CLOSE)), "prepared")
        again = self.good(service.prepare("preview", "login", self.request(Event.CLOSE)), "prepared")
        self.assertEqual(preview.prepared.transaction.changes, again.prepared.transaction.changes)
        self.assertEqual(self.files(), before)
        self.assertIn(X, service.load("login").workspace.views[F].objects)
        self.assertEqual(self.files(), before)
        self.good(self.close("accepted", service))
        result = self.files()
        self.good(self.close("accepted", service), "replayed")
        self.assertEqual(self.files(), result)
        self.assertFalse((self.root / ACTIVE).exists())
        self.assertIn(b"Status: CLOSED", self.read(ARCHIVED + "/spec.md"))
        self.assertEqual(self.read("specs/main/api.md").count(f'id="{X}"'.encode()), 1)

    def test_close_uses_only_t_for_content_modes_sidecars_and_independent_changes(self):
        from skills.engine3 import Serializer
        self.seed_archive(self.contract(A), self.contract(A, True))
        self.seed()
        self.put(ACTIVE + "/delta/api.md", self.modified_delta())
        independent = Serializer().document(self.contract(A).tree).replace(H, "0000000000000011").replace(X, "0000000000000012")
        independent = independent.replace("# API", "# Independent").replace("Вход пользователя.", "Remote change.").replace("[feature]", "[Feature]")
        target = {"api.md": FileImage(self.read("specs/main/api.md")),
                  "independent.md": FileImage(independent.encode(), 0o640),
                  "verify.bin": FileImage(b"\xff\x00remote", 0o755)}
        self.put("specs/main/api.md", b"<<<<<<< HEAD\ninvalid\n=======\nother\n>>>>>>> develop\n", 0o600)
        self.put("specs/main/stale.md", b"unparseable old result")
        self.put("specs/main/verify.bin", b"local bytes", 0o600)
        service = self.target_service(target)
        self.good(service.execute("close-target", "login", self.request(Event.CLOSE)))
        self.assertIn(b"Reviewed behavior.", self.read("specs/main/api.md"))
        self.assertEqual(self.read("specs/main/independent.md"), independent.encode())
        self.assertEqual(self.read("specs/main/verify.bin"), b"\xff\x00remote")
        self.assertEqual((self.root / "specs/main/independent.md").stat().st_mode & 0o777, 0o640)
        self.assertEqual((self.root / "specs/main/verify.bin").stat().st_mode & 0o777, 0o755)
        self.assertEqual((self.root / "specs/main/api.md").stat().st_mode & 0o777, 0o644)
        self.assertFalse((self.root / "specs/main/stale.md").exists())

    def test_close_reopen_and_close_use_same_t_without_duplicate_additions(self):
        self.seed()
        service = self.target_service({})
        self.good(self.close(service=service))
        original = self.read("specs/main/api.md")
        self.good(self.operations.execute("reopen", "login", self.request(Event.REVISE_IMPLEMENTATION)))
        self.assertEqual(self.read("specs/main/api.md"), original)
        path = ACTIVE + "/delta/api.md"
        self.put(path, self.read(path).replace("Вход пользователя.".encode(), b"Updated after review."))
        self.assertEqual(self.read("specs/main/api.md"), original)
        self.good(service.execute("complete-again", "login", self.request(Event.COMPLETE)))
        self.good(self.close("close-again", service))
        self.assertEqual(self.read("specs/main/api.md").count(f'id="{X}"'.encode()), 1)
        self.assertIn(b"Updated after review.", self.read("specs/main/api.md"))
        self.bad(service.execute("accepted", "login", self.request(Event.CLOSE)), "process.event")

    def test_explicit_t_preview_and_queries_do_not_replace_conflict_markers(self):
        self.seed()
        self.put("specs/main/api.md", b"<<<<<<< HEAD\nconflict\n=======\nremote\n>>>>>>> develop\n")
        before = self.files()
        service = self.target_service({})
        self.good(service.prepare("preview-close", "login", self.request(Event.CLOSE)), "prepared")
        loaded = service.load("login")
        self.assertTrue(loaded.ok, loaded.diagnostics)
        self.assertIn(X, loaded.workspace.views[F].objects)
        self.assertEqual(self.files(), before)

    def test_close_rebuilds_from_updated_t_despite_conflicts_and_preserves_new_sibling(self):
        from skills.engine3 import Serializer
        remote = examples.Q
        sibling = "0000000000000019"
        self.seed_archive(self.contract(A), self.contract(A, True))
        self.seed()
        self.put(ACTIVE + "/delta/api.md", self.modified_delta())
        initial = {"api.md": FileImage(self.read("specs/main/api.md"))}
        self.good(self.close("initial", self.target_service(initial)))
        self.good(self.operations.execute("reopen-updated", "login", self.request(Event.REVISE_IMPLEMENTATION)))
        self.put("specs/archive/remote/spec.md", self.spec(Stage.CLOSED, identifier=remote))
        updated = Serializer().document(self.contract(A).tree) + f'''\n## Remote sibling {{id="{sibling}"}}
Source: [Feature](ref:{remote})
Type: operation

Independent change accepted in develop.
'''
        self.put("specs/main/api.md", b"<<<<<<< HEAD\nold result\n=======\nnew develop\n>>>>>>> develop\n")
        service = self.target_service({"api.md": FileImage(updated.encode())})
        self.good(service.execute("complete-updated", "login", self.request(Event.COMPLETE)))
        self.good(self.close("updated-close", service))
        main = self.read("specs/main/api.md")
        self.assertNotIn(b"<<<<<<<", main)
        self.assertIn(b"Reviewed behavior.", main)
        self.assertIn(b"Independent change accepted in develop.", main)
        loaded = self.operations.load()
        self.assertTrue(loaded.ok, loaded.diagnostics)
        objects = loaded.workspace.views["main"].objects
        self.assertEqual(objects[X].source, F)
        self.assertEqual(objects[H].source, A)
        self.assertEqual(objects[sibling].source, remote)
        self.good(self.close("updated-close", service), "replayed")

    def test_failed_close_leaves_working_bytes_and_materials_untouched(self):
        self.seed_archive(self.contract(A), self.contract(A, True))
        self.seed()
        self.put(ACTIVE + "/delta/api.md", self.modified_delta(previous=examples.Q))
        target = {"api.md": FileImage(self.read("specs/main/api.md"))}
        self.put("specs/main/api.md", b"<<<<<<< HEAD\nconflict\n=======\nremote\n>>>>>>> develop\n")
        before = self.files()
        self.bad(self.target_service(target).execute("bad-previous", "login", self.request(Event.CLOSE)), "delta.previous")
        self.assertEqual(self.files(), before)
        self.bad(self.target_service({"api.md": FileImage(b"not markdown")}).execute("bad-t", "login", self.request(Event.CLOSE)), "parse.expected_token")
        self.assertEqual(self.files(), before)
        self.assertFalse((self.root / ".lightspec/transaction.json").exists())

    def test_agent_can_remove_already_satisfied_record_preserving_t_source_and_wording(self):
        from skills.engine3 import Serializer
        self.seed_archive(self.contract(A), self.contract(A, True))
        self.seed()
        self.put(ACTIVE + "/delta/api.md", self.modified_delta(previous=A, body="Our wording."))
        self.put("specs/archive/remote/spec.md", self.spec(Stage.CLOSED, identifier=examples.Q))
        target_body = Serializer().document(self.contract(examples.Q).tree).replace("Вход пользователя.", "Same intent, remote wording.")
        target = {"api.md": FileImage(target_body.encode())}
        before = self.files()
        service = self.target_service(target)
        self.bad(service.execute("needs-review", "login", self.request(Event.CLOSE)), "delta.previous")
        self.assertEqual(self.files(), before)
        (self.root / ACTIVE / "delta/api.md").unlink()
        self.good(service.execute("reviewed", "login", self.request(Event.CLOSE)))
        loaded = self.operations.load()
        self.assertTrue(loaded.ok, loaded.diagnostics)
        self.assertEqual(loaded.workspace.views["main"].objects[X].source, examples.Q)
        self.assertIn(b"Same intent, remote wording.", self.read("specs/main/api.md"))
        self.assertNotIn(b"Our wording.", self.read("specs/main/api.md"))

    def test_close_keeps_standard_raw_delta_application_even_for_identical_content(self):
        self.seed_archive(self.contract(A), self.contract(A, True))
        self.seed()
        self.put(ACTIVE + "/delta/api.md", self.modified_delta(body="Вход пользователя."))
        service = self.target_service({"api.md": FileImage(self.read("specs/main/api.md"))})
        original = self.read(ACTIVE + "/delta/api.md")
        self.good(service.execute("raw", "login", self.request(Event.CLOSE)))
        loaded = self.operations.load()
        self.assertEqual(loaded.workspace.views["main"].objects[X].source, F)
        self.assertEqual(self.read(ARCHIVED + "/delta/api.md"),
                         original.replace(b"[previous]", b"[Feature]").replace(b"[feature]", b"[Feature]"))

    def test_close_receipt_replays_before_loading_delta(self):
        from unittest.mock import patch
        self.seed()
        service = self.target_service({"sidecar": FileImage(b"stable")})
        self.good(service.execute("close-receipt", "login", self.request(Event.CLOSE)))
        before = self.files()

        with patch.object(service.files, "open", side_effect=AssertionError("Must replay before parsing")):
            self.good(service.execute("close-receipt", "login", self.request(Event.CLOSE)), "replayed")

        for target in ({"sidecar": FileImage(b"changed")}, {"sidecar": FileImage(b"stable", 0o755)}):
            self.good(self.target_service(target).execute("close-receipt", "login", self.request(Event.CLOSE)), "replayed")

        self.assertEqual(self.files(), before)
        self.put(ARCHIVED + "/delta/api.md", b"now invalid")
        self.good(service.execute("close-receipt", "login", self.request(Event.CLOSE)), "replayed")
        self.assertEqual(self.read(ARCHIVED + "/delta/api.md"), b"now invalid")

    def test_close_snapshot_protects_delta_dependencies_before_commit(self):
        self.seed()
        service = self.target_service({})
        prepared = self.good(service.prepare("prepare", "login", self.request(Event.CLOSE)), "prepared")
        self.put(ACTIVE + "/delta/other.md", b"new dependency")
        before = self.files()
        self.bad(service.commit(prepared.prepared), "storage.external_change")
        self.assertEqual(self.files(), before)

    def test_interrupted_close_recovers_and_can_roll_back_to_conflicted_bytes(self):
        self.seed()
        conflict = b"<<<<<<< HEAD\nconflict\n=======\nremote\n>>>>>>> develop\n"
        self.put("specs/main/api.md", conflict)
        before = self.files()

        for rollback in (True, False):
            with self.subTest(rollback=rollback):
                operation_id = "close-conflicts-" + str(rollback)
                service = self.target_service({}, InterruptedStorage(self.root, 1, journal_dir=".lightspec"))

                with self.assertRaises(Crash):
                    service.execute(operation_id, "login", self.request(Event.CLOSE))

                self.bad(self.target_service({}).execute("blocked", "login", self.request(Event.CLOSE)), "storage.recovery_required")
                self.good(self.operations.recover(rollback=rollback), "rolled-back" if rollback else "committed")

                if rollback:
                    self.assertEqual(self.files(), before)
                else:
                    self.assertNotIn(b"<<<<<<<", self.read("specs/main/api.md"))

    def test_workspace_check_reads_actual_main_with_active_sources_and_ignores_pending_materials(self):
        from unittest.mock import patch
        self.seed()
        self.good(self.close())
        self.good(self.operations.execute("reopen-pending", "login", self.request(Event.REVISE_IMPLEMENTATION)))
        self.put(ACTIVE + "/delta/api.md", b"invalid pending delta")
        self.put(ACTIVE + "/plan.md", b"invalid pending plan")
        self.put(ACTIVE + "/testrun.md", b"invalid pending report")
        before = self.files()

        with patch.object(self.operations.composer, "compose", side_effect=AssertionError("Must not apply delta")):
            result = self.good(self.operations.validate_workspace(), "ready")

        self.assertEqual(result.data, {"workspace": True, "documents": 1, "objects": 2})
        self.assertIsNone(result.prepared)
        self.assertEqual(self.files(), before)

    def test_workspace_check_detects_duplicate_ids_and_ignores_external_t(self):
        self.seed_archive(self.contract(A), self.contract(A, True))
        original = self.read("specs/main/api.md")
        self.put("specs/main/duplicate.md", original)
        before = self.files()
        self.bad(self.target_service({}).validate_workspace(), "workspace.duplicate_id")
        self.assertEqual(self.files(), before)

    def test_workspace_check_detects_broken_links_wrong_target_types_registry_and_syntax(self):
        self.seed_archive(self.contract(A), self.contract(A, True))
        original = self.read("specs/main/api.md").decode()

        for text, code in [
            (original.replace("Type: operation", "Type: operation\nInput: [gone](ref:0000000000000019)"), "workspace.reference_missing"),
            (original.replace("Type: operation", f"Type: operation\nInput: [wrong type](ref:{A})"), "workspace.reference_type"),
            (original + '\n[missing](doc:0000000000000019)\n', "workspace.navigation_missing"),
            (original + f'\n[not a document](doc:{X})\n', "workspace.navigation_type"),
            (original.replace("Type: operation", "Type: invalid"), "doc.enum_value"),
            ("<<<<<<< HEAD\nconflict\n=======\nother\n>>>>>>> develop\n", "parse.expected_token"),
        ]:
            with self.subTest(code=code):
                self.put("specs/main/api.md", text.encode())
                before = self.files()
                self.bad(self.operations.validate_workspace(), code)
                self.assertEqual(self.files(), before)

    def test_full_serialization_rewrites_structural_formatting_preserving_tree_modes_and_source(self):
        self.seed_archive(self.contract(A), self.contract(A, True))
        self.seed(delta=False)
        text = f'''#   API {{id="{H}", type=contract}}
Source:   [Feature](ref:{A})

Описание API.

##   Login {{id="{X}"}}
Source:   [Feature](ref:{A})
Type:   operation

Вход пользователя.'''
        original = ('\ufeff' + text.replace('\n', '\r\n')).encode()
        service = self.target_service({"api.md": FileImage(original, 0o640)})
        self.good(service.execute("canonical", "login", self.request(Event.CLOSE)))
        result = self.read("specs/main/api.md")
        self.assertNotEqual(result, original)
        self.assertTrue(result.startswith(f'\ufeff# API {{type=contract, id="{H}"}}\r\n'.encode()))
        self.assertIn(b'Type: operation\r\n', result)
        self.assertFalse(result.endswith(b'\n'))
        self.assertEqual((self.root / "specs/main/api.md").stat().st_mode & 0o777, 0o640)
        self.assertTrue(self.operations.load().ok)
        self.assertEqual(self.operations.load().workspace.views["main"].objects[X].source, A)

    def test_document_rename_updates_doc_labels_in_other_documents_without_changing_their_sources(self):
        from skills.engine3 import Serializer
        self.seed_archive(self.contract(A), self.contract(A, True))
        self.seed()
        other = Serializer().document(self.contract(A).tree).replace(H, "0000000000000011").replace(X, "0000000000000012")
        other = other.replace("Вход пользователя.", f'See [old [nested] label](doc:{H}). `literal [old](doc:{H})`')
        self.put("specs/main/other.md", other.encode())
        self.put(ACTIVE + "/delta/api.md", f'''# Renamed API {{type=contract, id="{H}"}}
Change: MODIFIED
Previous: [base](ref:{A})
Source: [feature](ref:{F})

Описание API.
'''.encode())
        target = {"api.md": FileImage(self.read("specs/main/api.md")), "other.md": FileImage(self.read("specs/main/other.md"))}
        service = self.target_service(target)
        self.good(service.execute("rename", "login", self.request(Event.CLOSE)))
        text = self.read("specs/main/other.md").decode()
        self.assertIn(f'[Renamed API](doc:{H})', text)
        self.assertIn(f'`literal [old](doc:{H})`', text)
        view = self.operations.load().workspace.views["main"]
        self.assertEqual(view.objects["0000000000000012"].source, A)
        self.assertEqual(view.objects[X].source, A)
        self.assertEqual(view.objects[H].source, F)


if __name__ == "__main__":
    unittest.main()
