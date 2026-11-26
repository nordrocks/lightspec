"""Real working Registries and a full cycle through the public CLI."""

import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from skills.engine3.adapters.cli import main
from skills.engine3.adapters.inputs import load_catalog
from skills.engine3 import Lexer, Parser, Source
from skills.engine3.core.models.syntax import CodeBlockSyntax
from skills.engine3.operations import FileChange, FileImage, FileTransaction
from skills.filetx.tests.test_storage import Crash, InterruptedStorage


PROJECT = Path(__file__).resolve().parents[3]
FORMATS = PROJECT / "skills/formats"
SHA = "a" * 40
SPEC = {"label": "Header", "title": "Login", "children": [
    {"label": "Context", "body": "Вход требует второго фактора."},
    {"label": "Scope", "body": "Изменить открытие сессии."}]}


class CLITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "project"
        self.base = Path(self.temp.name) / "base"
        self.root.mkdir()
        self.base.mkdir()
        self.counter = 0
        self.commit = SHA

    def run_cli(self, *args, payload=None, ok=True):
        output = io.StringIO()
        code = main(["--root", str(self.root), *args], stdin=io.StringIO(json.dumps(payload)), stdout=output)
        value = json.loads(output.getvalue())
        self.assertEqual(code, 0 if ok else 1, output.getvalue())
        self.assertEqual(value["ok"], ok, value)
        return value

    def base_args(self):
        return ["--base-root", str(self.base), "--base-commit", self.commit]

    def write_args(self):
        self.counter += 1
        return ["--operation-id", f"operation-{self.counter}"]

    def files(self):
        return {path.relative_to(self.root).as_posix(): path.read_bytes() for path in self.root.rglob("*")
                if path.is_file() and ".lightspec" not in path.parts}

    def new(self, route="full"):
        return self.run_cli("new", "login", "--route", route, "--input", "-", *self.write_args(), *self.base_args(), payload=SPEC)

    def add_contract(self, title="login"):
        return self.run_cli("delta", "login", "--input", "-", *self.write_args(), *self.base_args(), payload=[{
            "change": "ADDED", "path": "_contracts/api.md", "format": "contract", "data": {
                "label": "Header", "title": "API", "body": "Public API.", "children": [{
                    "label": "Element", "title": title, "body": "Открывает сессию.",
                    "properties": {"Type": {"symbol": "operation"}}}]}}])

    def plan(self, target=None):
        props = {"Status": {"symbol": "pending"}, "Expected": "Сессия открыта.", "Review": "Проверить вручную."}
        if target:
            props["Implements"] = {"ref": target, "label": "login"}
        return self.run_cli("create", "login", "plan", "--input", "-", *self.write_args(), *self.base_args(), payload={
            "label": "Header", "title": "Implementation", "children": [
                {"label": "TechnicalSolution", "body": "Изменить обработчик входа."},
                {"label": "Tasks", "children": [{"label": "Task", "title": "Implement login", "body": "Обновить обработчик и проверить вход.", "properties": props}]}]})

    def transition(self, event, confirmed=False, ok=True):
        return self.run_cli("transition", "login", event, *self.write_args(), *self.base_args(),
                            *(["--confirmed"] if confirmed else []), ok=ok)

    def report(self, task):
        path = self.root / "specs/new/login/plan.md"
        path.write_bytes(path.read_bytes().replace(b"Status: pending", b"Status: done"))
        return self.run_cli("create", "login", "testrun", "--input", "-", *self.write_args(), *self.base_args(), payload={
            "label": "Header", "title": "Checks", "children": [{"label": "Check", "title": "Manual review",
                "properties": {"Task": {"ref": task}, "Result": {"symbol": "passed"}, "Ran": "2026-11-20T12:00:00+01:00"},
                "body": "Вход и отказ проверены вручную, результат соответствует ожиданию."}]})

    def test_full_cycle_creates_ids_metadata_checks_queries_and_closes(self):
        feature = self.new()["data"]["ids"][0]
        contract = self.add_contract("login [guest]")["data"]["ids"]
        self.assertEqual(len(contract), 2)
        before = self.files()
        ready = self.run_cli("check", "login", "--event", "approve-spec", *self.base_args())
        self.assertEqual(ready["status"], "ready")
        self.assertFalse(ready["data"]["approval_recorded"])
        self.assertEqual(self.files(), before)
        self.assertEqual(self.transition("approve-spec", ok=False)["diagnostics"][0]["code"], "process.confirmation")
        self.transition("approve-spec", True)
        plan_ids = self.plan(contract[1])["data"]["ids"]
        self.transition("approve-plan", True)
        self.report(plan_ids[1])
        self.transition("complete")
        hits = self.run_cli("search", "login", "--feature", "login", "--format", "contract", *self.base_args())
        self.assertEqual(hits["data"]["items"][0]["id"], contract[1])
        reference = hits["data"]["items"][0]["reference"]
        parsed = Parser(Lexer()).parse_document(Source("reference.md", "# Example\nRelated: " + reference + "\n"))
        self.assertTrue(parsed.ok, parsed.diagnostics)
        self.assertEqual(parsed.tree.parts[0].properties[0].value.items[0].label, "login [guest]")
        item = self.run_cli("get", contract[1], "--feature", "login", *self.base_args())
        self.assertEqual(item["data"]["source"], feature)
        before = self.files()
        preview = self.run_cli("transition", "login", "close", "--confirmed", "--dry-run", *self.write_args(), *self.base_args())
        self.assertEqual(preview["status"], "prepared")
        self.assertTrue(any(change["after"] and "Status: CLOSED" in change["after"].get("text", "") for change in preview["data"]["changes"]))
        self.assertEqual(self.files(), before)
        self.transition("close", True)
        self.assertFalse((self.root / "specs/new/login").exists())
        self.assertTrue((self.root / "specs/main/_contracts/api.md").is_file())
        self.assertIn(b"Status: CLOSED", (self.root / "specs/archive/login/spec.md").read_bytes())
        graph = self.run_cli("graph")
        self.assertIn(contract[1], [item["id"] for item in graph["data"]["nodes"]])
        self.assertFalse((self.base / ".lightspec").exists())

    def test_quick_cycle_without_delta_and_safe_repeat(self):
        self.new("quick")
        ids = self.plan()["data"]["ids"]
        self.transition("approve-plan", True)
        self.report(ids[1])
        self.transition("complete")
        args = ["transition", "login", "close", "--confirmed", "--operation-id", "same-close", *self.base_args()]
        self.run_cli(*args)
        before = self.files()
        self.assertEqual(self.run_cli(*args)["status"], "replayed")
        self.assertEqual(before, self.files())

    def test_context_cursor_continues_without_duplicates(self):
        self.new()
        element = self.add_contract()["data"]["ids"][1]
        task = self.plan(element)["data"]["ids"][1]
        args = ["--feature", "login", *self.base_args(), "--max-objects", "1"]
        first = self.run_cli("context", task, "--property", "Implements", *args)["data"]
        self.assertEqual([item["id"] for item in first["objects"]], [task])
        second = self.run_cli("context", "--cursor", first["cursor"], *args)["data"]
        self.assertEqual([item["id"] for item in second["objects"]], [element])
        self.assertIsNone(second["cursor"])
        self.run_cli("context", "--cursor", "invalid", *args, ok=False)

    def test_source_and_identity_fields_are_not_supplied_by_user(self):
        self.run_cli("new", "bad", "--input", "-", *self.write_args(), *self.base_args(),
            payload={**SPEC, "properties": {"Status": {"symbol": "CLOSED"}}}, ok=False)
        self.assertEqual(self.files(), {})
        self.new()
        before = self.files()
        failed = self.run_cli("delta", "login", "--input", "-", *self.write_args(), *self.base_args(), payload=[{
            "change": "ADDED", "path": "_contracts/api.md", "format": "contract", "id": "0000000000000001", "data": {"label": "Header", "title": "invalid"}}], ok=False)
        self.assertEqual(failed["diagnostics"][0]["code"], "author.input")
        self.assertEqual(before, self.files())

    def test_invalid_input_arguments_and_schema_report_structured_errors(self):
        for command in [("missing",), ("schema", "unknown"), ("search", "--base-root", str(self.base)), ("context",)]:
            self.run_cli(*command, ok=False)
        self.run_cli("new", "bad", "--input", "-", *self.write_args(), *self.base_args(), payload={"label": "Header", "properties": {"Bad": []}}, ok=False)
        schema = self.run_cli("schema")
        self.assertEqual(set(schema["data"]), {"spec", "plan", "testrun", "requirements", "contract", "domain-docs", "project-doc", "adr"})

    def test_working_format_examples_validate_against_their_own_registries(self):
        validator = load_catalog(FORMATS)
        parser = Parser(Lexer())
        for path in sorted(FORMATS.glob("*.md")):
            if "```lightspec" not in path.read_text():
                continue
            parsed = parser.parse_document(Source(str(path), path.read_text()))
            self.assertTrue(parsed.ok, parsed.diagnostics)
            def blocks(part):
                yield from [item for item in part.body if isinstance(item, CodeBlockSyntax) and item.info == "markdown"]
                for child in part.children:
                    yield from blocks(child)
            examples = [block for root in parsed.tree.parts for block in blocks(root)]
            self.assertTrue(examples, path)
            for example in examples:
                document = parser.parse_document(example.content_span)
                self.assertTrue(document.ok, document.diagnostics)
                checked = validator.validate(document.tree)
                self.assertTrue(checked.ok, [str(item) for item in checked.diagnostics])
        alternate = Path(self.temp.name) / "tilde-formats"
        alternate.mkdir()
        for path in FORMATS.glob("*.md"):
            (alternate / path.name).write_bytes(path.read_text().replace("```", "~~~").replace("\n", "\r").encode())
        self.assertEqual(set(load_catalog(alternate).catalog.schemas), set(validator.catalog.schemas))

    def test_invalid_profile_is_reported_before_any_managed_write(self):
        profile = Path(self.temp.name) / "bad-profile.json"
        profile.write_text('{"version":1,"guards":[{"before":["complete"],"coverage":{"plan.Task.Status":"1"}}]}')
        before = self.files()
        result = self.run_cli("--profile", str(profile), "new", "bad", "--input", "-",
                              *self.write_args(), *self.base_args(), payload=SPEC, ok=False)
        self.assertEqual(result["diagnostics"][0]["code"], "profile.schema")
        self.assertEqual(self.files(), before)

    def test_same_profile_guards_check_and_transition_without_writes(self):
        self.new()
        spec = self.root / "specs/new/login/spec.md"
        spec.write_text(spec.read_text() + "\n## Открытые вопросы\n\nТребует решения.\n")
        before = self.files()
        for args in [("check", "login", "--event", "approve-spec"),
                     ("transition", "login", "approve-spec", "--confirmed", *self.write_args())]:
            result = self.run_cli(*args, *self.base_args(), ok=False)
            self.assertEqual(result["diagnostics"][0]["code"], "profile.count")
            self.assertEqual(self.files(), before)

    def test_authoring_finds_renamed_controls_and_material_links_by_registry(self):
        formats = Path(self.temp.name) / "renamed-formats"
        shutil.copytree(PROJECT / "examples/minimal-sdd/formats", formats)
        for path in formats.glob("*.md"):
            raw = path.read_text().replace("\nStatus:", "\nProgress:").replace("\nRoute:", "\nTrack:")
            raw = raw.replace("Spec:", "Feature:").replace("Plan:", "WorkPlan:")
            path.write_text(raw)
        profile = Path(self.temp.name) / "renamed-profile.md"
        profile.write_text((PROJECT / "skills/profiles/minimal.md").read_text()
                           .replace('.Status"', '.Progress"').replace('.Route"', '.Track"'))
        flags = ["--formats", str(formats), "--profile", str(profile)]
        self.run_cli(*flags, "new", "renamed", "--input", "-", *self.write_args(), *self.base_args(), payload=SPEC)
        root = self.root / "specs/new/renamed"
        self.assertIn("Track: full", (root / "spec.md").read_text())
        self.run_cli(*flags, "transition", "renamed", "approve-spec", "--confirmed", *self.write_args(), *self.base_args())
        plan = {"label": "Header", "title": "Plan", "children": [
            {"label": "TechnicalSolution", "body": "Use a function."},
            {"label": "Tasks", "children": [{"label": "Task", "title": "Work", "body": "Implement.",
                "properties": {"Progress": {"symbol": "done"}, "Expected": "Output.", "Review": "Run."}}]}]}
        created = self.run_cli(*flags, "create", "renamed", "plan", "--input", "-", *self.write_args(), *self.base_args(), payload=plan)
        self.assertIn("Feature:", (root / "plan.md").read_text())
        self.run_cli(*flags, "transition", "renamed", "approve-plan", "--confirmed", *self.write_args(), *self.base_args())
        report = {"label": "Header", "title": "Results", "children": [{"label": "Check", "title": "Verified", "body": "Ran.",
            "properties": {"Task": {"ref": created["data"]["ids"][1]}, "Result": {"symbol": "passed"}, "Ran": "today"}}]}
        self.run_cli(*flags, "create", "renamed", "testrun", "--input", "-", *self.write_args(), *self.base_args(), payload=report)
        self.assertIn("WorkPlan:", (root / "testrun.md").read_text())
        self.run_cli(*flags, "transition", "renamed", "complete", *self.write_args(), *self.base_args())
        self.run_cli(*flags, "transition", "renamed", "close", "--confirmed", *self.write_args(), *self.base_args())
        self.assertIn("Progress: CLOSED", (self.root / "specs/archive/renamed/spec.md").read_text())
        self.run_cli(*flags, "graph")

    def test_directory_entry_point_survives_copying_outside_repository(self):
        installed = Path(self.temp.name) / "installed skills"
        installed.mkdir()
        shutil.copytree(PROJECT / "skills/engine3", installed / "engine3", ignore=shutil.ignore_patterns("__pycache__", "tests"))
        shutil.copytree(PROJECT / "skills/filetx", installed / "filetx", ignore=shutil.ignore_patterns("__pycache__", "tests"))
        shutil.copytree(FORMATS, installed / "formats")
        shutil.copytree(PROJECT / "skills/profiles", installed / "profiles")
        process = subprocess.run([sys.executable, str(installed / "engine3"), "schema", "plan"], cwd=self.root,
            capture_output=True, text=True, timeout=10)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertIn("plan", json.loads(process.stdout)["data"])
        ids = subprocess.run([sys.executable, str(installed / "engine3"), "--root", str(self.root), "id"],
                             cwd=self.root, capture_output=True, text=True, timeout=10)
        self.assertEqual(ids.returncode, 0, ids.stderr)
        self.assertTrue(json.loads(ids.stdout)["ok"])
        recovery = subprocess.run([sys.executable, str(installed / "engine3"),
            "--root", str(self.root), "recover"], cwd=self.root,
            capture_output=True, text=True, timeout=10)
        self.assertEqual(recovery.returncode, 1, recovery.stderr)
        self.assertIn("storage.no_pending", {item["code"] for item in json.loads(recovery.stdout)["diagnostics"]})
        self.assertTrue((self.root / ".lightspec/write.lock").is_file())
        self.assertFalse((self.root / ".filetx").exists())

    def test_recover_does_not_depend_on_the_current_registry(self):
        (self.root / "data").mkdir()
        (self.root / "data/file").write_bytes(b"old")
        storage = InterruptedStorage(self.root, 1, journal_dir=".lightspec")
        snapshot = storage.snapshot(("data",))
        transaction = FileTransaction("interrupted", "test", snapshot, (
            FileChange("data/file", snapshot.files["data/file"], FileImage(b"new")),))
        with self.assertRaises(Crash):
            storage.commit(transaction)
        result = self.run_cli("--formats", str(self.root / "missing-formats"), "recover", "--complete")
        self.assertEqual(result["status"], "committed")
        self.assertEqual((self.root / "data/file").read_bytes(), b"new")

    def close_first_feature(self):
        feature = self.new()["data"]["ids"][0]
        contract = self.add_contract()["data"]["ids"]
        self.transition("approve-spec", True)
        task = self.plan(contract[1])["data"]["ids"][1]
        self.transition("approve-plan", True)
        self.report(task)
        self.transition("complete")
        self.transition("close", True)
        shutil.copytree(self.root / "specs", self.base / "specs")
        self.commit = "b" * 40
        return feature, contract

    def test_modified_element_and_header_move_retain_ids_and_independent_versions(self):
        previous, (header, element) = self.close_first_feature()
        feature = self.run_cli("new", "revision", "--input", "-", *self.write_args(), *self.base_args(), payload=SPEC)["data"]["ids"][0]
        result = self.run_cli("delta", "revision", "--input", "-", *self.write_args(), *self.base_args(), payload=[
            {"change": "MODIFIED", "path": "_contracts/moved.md", "id": element,
             "data": {"label": "Element", "title": "login-v2", "body": "New login.", "properties": {"Type": {"symbol": "operation"}}}},
            {"change": "MOVE", "path": "_contracts/moved.md", "id": header}])
        self.assertEqual(result["data"]["ids"], [])
        moved = self.run_cli("get", header, "--feature", "revision", *self.base_args())["data"]
        self.assertEqual(moved["path"], "_contracts/moved.md")
        self.assertEqual(moved["source"], feature)
        child = self.run_cli("get", element, "--feature", "revision", *self.base_args())["data"]
        self.assertEqual(child["title"], "login-v2")
        raw = (self.root / "specs/new/revision/delta/_contracts/moved.md").read_text()
        self.assertIn(f"ref:{previous}", raw)
        self.assertIn(f'id="{element}"', raw)

    def test_modified_header_does_not_require_or_rewrite_independent_element(self):
        previous, (header, element) = self.close_first_feature()
        feature = self.run_cli("new", "revision", "--input", "-", *self.write_args(), *self.base_args(), payload=SPEC)["data"]["ids"][0]
        self.run_cli("delta", "revision", "--input", "-", *self.write_args(), *self.base_args(), payload=[
            {"change": "MODIFIED", "path": "_contracts/api.md", "id": header,
             "data": {"label": "Header", "title": "API v2", "body": "New header only."}}])
        parent = self.run_cli("get", header, "--feature", "revision", *self.base_args())["data"]
        child = self.run_cli("get", element, "--feature", "revision", *self.base_args())["data"]
        self.assertEqual(parent["source"], feature)
        self.assertEqual(child["source"], previous)
        self.assertEqual(child["title"], "login")

    def test_context_does_not_truncate_an_object_that_exceeds_budget(self):
        self.new()
        element = self.add_contract()["data"]["ids"][1]
        args = ["--feature", "login", *self.base_args()]
        first = self.run_cli("context", element, "--max-characters", "1", *args)["data"]
        self.assertEqual(first["objects"], [])
        self.assertGreater(first["required_characters"], 1)
        continued = self.run_cli("context", "--cursor", first["cursor"], "--max-characters", "10000", *args)["data"]
        self.assertEqual(continued["objects"][0]["id"], element)

    def test_header_removal_cascades_and_removed_elements_remain_queryable(self):
        _, (header, element) = self.close_first_feature()
        self.run_cli("new", "remove", "--input", "-", *self.write_args(), *self.base_args(), payload=SPEC)
        self.run_cli("delta", "remove", "--input", "-", *self.write_args(), *self.base_args(), payload=[
            {"change": "REMOVED", "path": "_contracts/api.md", "id": header}])
        self.run_cli("get", element, "--feature", "remove", *self.base_args(), ok=False)
        removed = self.run_cli("get", element, "--feature", "remove", "--include-removed", *self.base_args())
        self.assertTrue(removed["data"]["removed"])
        raw = (self.root / "specs/new/remove/delta/_contracts/api.md").read_text()
        self.assertNotIn("Source:", raw)
        self.assertNotIn("Parent:", raw)

    def test_full_cycle_covers_cascade_and_publishes_only_live_knowledge(self):
        _, (header, element) = self.close_first_feature()
        self.run_cli("new", "remove", "--input", "-", *self.write_args(), *self.base_args(), payload=SPEC)
        self.run_cli("delta", "remove", "--input", "-", *self.write_args(), *self.base_args(), payload=[
            {"change": "REMOVED", "path": "_contracts/api.md", "id": header}])
        self.run_cli("transition", "remove", "approve-spec", "--confirmed", *self.write_args(), *self.base_args())
        created = self.run_cli("create", "remove", "plan", "--input", "-", *self.write_args(), *self.base_args(), payload={
            "label": "Header", "title": "Remove API", "children": [
                {"label": "TechnicalSolution", "body": "Remove the obsolete handler."},
                {"label": "Tasks", "children": [{"label": "Task", "title": "Delete handler", "body": "Delete and verify.",
                    "properties": {"Status": {"symbol": "done"}, "Expected": "API removed.", "Review": "Verify absence."}}]}]})
        task = created["data"]["ids"][1]
        before = self.files()
        rejected = self.run_cli("check", "remove", "--event", "approve-plan", *self.base_args(), ok=False)
        self.assertEqual(rejected["diagnostics"][0]["code"], "profile.coverage")
        self.assertEqual(self.files(), before)
        plan = self.root / "specs/new/remove/plan.md"
        plan.write_text(plan.read_text().replace("Status: done", f"Status: done\nImplements: [login](ref:{element})"))
        self.run_cli("check", "remove", "--event", "approve-plan", *self.base_args())
        self.run_cli("transition", "remove", "approve-plan", "--confirmed", *self.write_args(), *self.base_args())
        self.run_cli("create", "remove", "testrun", "--input", "-", *self.write_args(), *self.base_args(), payload={
            "label": "Header", "title": "Removal checked", "children": [{"label": "Check", "title": "Verify removal",
                "body": "The API is absent.", "properties": {"Task": {"ref": task}, "Result": {"symbol": "passed"}, "Ran": "today"}}]})
        self.run_cli("transition", "remove", "complete", *self.write_args(), *self.base_args())
        self.run_cli("transition", "remove", "close", "--confirmed", *self.write_args(), *self.base_args())
        self.assertFalse((self.root / "specs/main/_contracts/api.md").exists())
        self.assertIn(f"ref:{element}", (self.root / "specs/archive/remove/plan.md").read_text())
        self.assertIn("Status: CLOSED", (self.root / "specs/archive/remove/spec.md").read_text())
        self.run_cli("graph")

    def test_failed_delta_batch_does_not_write_partial_records(self):
        self.new()
        before = self.files()
        self.run_cli("delta", "login", "--input", "-", *self.write_args(), *self.base_args(), payload=[
            {"change": "ADDED", "path": "_contracts/api.md", "format": "contract", "data": {
                "label": "Header", "title": "API", "body": "Missing mandatory Element."}}], ok=False)
        self.assertEqual(before, self.files())

    def test_issue_ids_is_explicitly_not_reservation(self):
        self.new()
        before = self.files()
        issued = self.run_cli("id", "--count", "3")["data"]
        self.assertEqual(len(set(issued["ids"])), 3)
        self.assertFalse(issued["reserved"])
        self.assertEqual(before, self.files())
        self.run_cli("id", "--count", "0", ok=False)

    def add_remote(self, previous, *, element=None):
        identifier = "0000000000000fff"
        root = self.root / "specs/archive/remote"
        root.mkdir()
        (root / "spec.md").write_text(f'''# Remote {{type=spec, id="{identifier}"}}
Route: quick
Status: CLOSED
Based-on: [Login](ref:{previous})
Base-commit: "{self.commit}"

## Контекст

Independent remote change.

## Границы

Remote work.
''')
        if element is not None:
            header = self.run_cli("search", "API", "--format", "contract")["data"]["items"][0]["id"]
            (root / "delta/_contracts").mkdir(parents=True)
            (root / "delta/_contracts/api.md").write_text(f'''## Remote login {{id="{element}"}}
Change: MODIFIED
Parent: [API](ref:{header})
Previous: [Login](ref:{previous})
Source: [Remote](ref:{identifier})
Type: operation

Remote body.
''')
            main = self.root / "specs/main/_contracts/api.md"
            original = main.read_text()
            replacement = "".join(line for line in (root / "delta/_contracts/api.md").read_text().splitlines(keepends=True)
                                  if not line.startswith(("Change:", "Parent:", "Previous:")))
            main.write_text(original[:original.index(f'## login {{id="{element}"}}')] + replacement)
        export = Path(self.temp.name) / "new-base"
        export.mkdir()
        shutil.copytree(self.root / "specs", export / "specs")
        return identifier, export

    def test_refresh_includes_quick_context_without_resetting_approval(self):
        previous, _ = self.close_first_feature()
        self.run_cli("new", "revision", "--input", "-", *self.write_args(), *self.base_args(), payload=SPEC)
        self.run_cli("transition", "revision", "approve-spec", "--confirmed", *self.write_args(), *self.base_args())
        remote, export = self.add_remote(previous)
        self.run_cli("refresh", "revision", *self.write_args(), *self.base_args(), "--new-base-root", str(export), "--new-base-commit", "c" * 40)
        raw = (self.root / "specs/new/revision/spec.md").read_text()
        self.assertIn("Status: SPEC_APPROVED", raw)
        self.assertIn(f"Based-on: [Remote](ref:{remote})", raw)
        self.assertIn('Base-commit: "' + "c" * 40 + '"', raw)

    def test_refresh_of_changed_object_requires_explicit_review_in_draft(self):
        previous, (_, element) = self.close_first_feature()
        self.run_cli("new", "revision", "--input", "-", *self.write_args(), *self.base_args(), payload=SPEC)
        self.run_cli("delta", "revision", "--input", "-", *self.write_args(), *self.base_args(), payload=[
            {"change": "MODIFIED", "path": "_contracts/api.md", "id": element,
             "data": {"label": "Element", "title": "Local login", "body": "Reviewed local body.", "properties": {"Type": {"symbol": "operation"}}}}])
        remote, export = self.add_remote(previous, element=element)
        before = self.files()
        args = ["refresh", "revision", *self.base_args(), "--new-base-root", str(export), "--new-base-commit", "c" * 40]
        self.run_cli(*args, *self.write_args(), ok=False)
        self.assertEqual(before, self.files())
        self.run_cli(*args, *self.write_args(), "--reviewed")
        raw = (self.root / "specs/new/revision/delta/_contracts/api.md").read_text()
        self.assertIn(f"Previous: [Remote](ref:{remote})", raw)
        self.assertIn("Reviewed local body.", raw)

    def test_refresh_does_not_silently_accept_new_children_of_a_removed_parent(self):
        previous, (header, _) = self.close_first_feature()
        self.run_cli("new", "revision", "--input", "-", *self.write_args(), *self.base_args(), payload=SPEC)
        self.run_cli("delta", "revision", "--input", "-", *self.write_args(), *self.base_args(), payload=[
            {"change": "REMOVED", "path": "_contracts/api.md", "id": header}])
        remote, export = self.add_remote(previous)
        child = "0000000000000ffe"
        delta = f'''## New element {{id="{child}"}}
Change: ADDED
Parent: [API](ref:{header})
Source: [Remote](ref:{remote})
Type: operation

Remote addition.
'''
        destination = self.root / "specs/archive/remote/delta/_contracts/api.md"
        destination.parent.mkdir(parents=True)
        destination.write_text(delta)
        main = self.root / "specs/main/_contracts/api.md"
        main.write_text(main.read_text() + "".join(line for line in delta.splitlines(keepends=True)
                        if not line.startswith(("Change:", "Parent:"))))
        shutil.copytree(self.root / "specs", export / "specs", dirs_exist_ok=True)
        args = ["refresh", "revision", *self.base_args(), "--new-base-root", str(export), "--new-base-commit", "c" * 40]
        before = self.files()
        rejected = self.run_cli(*args, *self.write_args(), ok=False)
        self.assertEqual(rejected["diagnostics"][0]["code"], "author.review_required")
        self.assertEqual(before, self.files())
        self.run_cli(*args, *self.write_args(), "--reviewed")


if __name__ == "__main__":
    unittest.main()
