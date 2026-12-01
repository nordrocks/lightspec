"""Настоящие рабочие Registry и полный цикл через публичный CLI."""

from __future__ import annotations

from skills.engine3.core.models.common.builtins import ChangeKind, Route, Stage

import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from skills.engine3.adapters.assembly import assemble_workspace
from skills.engine3.adapters.cli import main
from skills.engine3.adapters.inputs import load_profile
from skills.engine3 import Lexer, Parser, Source
from skills.engine3.operations import FileChange, FileImage, FileTransaction
from skills.filetx.tests.test_storage import Crash, InterruptedStorage
from skills.engine3.tests.sdd.support import PRESET, PROFILE, KNOWLEDGE, sdd_validator


PROJECT = Path(__file__).resolve().parents[4]
FORMATS = PROJECT / "skills/formats"
SPEC = {"label": "Header", "title": "Login", "children": [
    {"label": "Context", "body": "Вход требует второго фактора."},
    {"label": "Scope", "body": "Изменить открытие сессии."}]}


class CLITests(unittest.TestCase):
    def test_help_groups_keep_flat_commands_and_show_each_command_help(self):
        from contextlib import redirect_stdout
        from skills.engine3.adapters.cli import arguments
        parser = arguments()
        help_text = parser.format_help()

        for group in ("Formats:", "Authoring:", "Process:", "Queries:", "Recovery:"):
            self.assertIn(group, help_text)

        for command in ("bootstrap", "validate", "new", "create", "delta", "id", "status", "transition",
                        "search", "get", "graph", "recover"):
            with self.subTest(command=command):
                self.assertIn(command, help_text)
                output = io.StringIO()

                with redirect_stdout(output), self.assertRaises(SystemExit) as stopped:
                    parser.parse_args([command, "--help"])

                self.assertEqual(stopped.exception.code, 0)
                self.assertIn(f"lightspec {command}", output.getvalue())

                if command == "status":
                    self.assertNotIn("--event", output.getvalue())

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "project"
        self.target_export = Path(self.temp.name) / "target-export"
        self.root.mkdir()
        self.target_export.mkdir()
        self.counter = 0
        self.configuration = Path(self.temp.name) / "lightspec.json"
        self.preset = Path(self.temp.name) / "preset"
        shutil.copytree(PRESET, self.preset)
        self.configuration.write_text(json.dumps({"version": 1, "preset": str(self.preset)}))

    def run_cli(self, *args, payload=None, ok=True):
        output = io.StringIO()
        text = payload if isinstance(payload, str) else json.dumps(payload)
        code = main(["--root", str(self.root), "--config", str(self.configuration), *args], stdin=io.StringIO(text), stdout=output)
        value = json.loads(output.getvalue())
        self.assertEqual(code, 0 if ok else 1, output.getvalue())
        self.assertEqual(value["ok"], ok, value)

        return value



    def objects(self, *args, ok=True):
        """Inspect internal object projections; the public CLI get takes file paths."""
        import argparse
        from skills.engine3.adapters import FileStorage
        from skills.engine3.adapters.commands.queries import read_objects
        from skills.engine3.adapters.inputs import exported_main
        from skills.engine3.core.workspace import WorkspaceQueries, QueryError
        parser = argparse.ArgumentParser(add_help=False)
        parser.add_argument('ids', nargs='+')
        parser.add_argument('--feature')
        parser.add_argument('--target-main-root')
        parser.add_argument('--metadata-only', action='store_true')
        parser.add_argument('--include-removed', action='store_true')
        parser.add_argument('--text', action='store_true')
        options = parser.parse_args(args)
        validator = sdd_validator()
        from skills.engine3.adapters.inputs import CliInputError
        try:
            target = exported_main(options.target_main_root) if options.target_main_root else None
        except CliInputError:
            self.assertFalse(ok)
            return {'ok': False, 'data': {}, 'diagnostics': [{'code': 'cli.input'}]}
        operations = assemble_workspace(validator, FileStorage(self.root),
            profile=load_profile(PROFILE, validator),
            target_main=target,
            target_feature=options.feature)[0]
        loaded = operations.load(options.feature)
        self.assertTrue(loaded.ok, loaded.diagnostics)
        view = 'main'
        if options.feature:
            view = next(n.identifier for n in loaded.workspace.views['main'].objects.values()
                        if n.document.path == f'specs/new/{options.feature}/spec.md' and n.is_document)
        try:
            if options.text and (len(set(options.ids)) != 1 or options.metadata_only):
                raise ValueError('Object text requires one ID')
            queries = WorkspaceQueries(loaded.workspace, view)
            data = read_objects(queries, options.ids, include_removed=options.include_removed,
                                metadata_only=options.metadata_only)
        except (QueryError, ValueError):
            self.assertFalse(ok)
            return {'ok': False, 'data': {}}
        self.assertTrue(ok)
        return {'ok': True, 'data': data}


    def source(self, item):
        parsed = Parser(Lexer()).parse_document(Source("get.md", item["markdown"]))
        self.assertTrue(parsed.ok, parsed.diagnostics)
        return next(prop.value.items[0].target for prop in parsed.tree.parts[0].properties if prop.name.text == "Source")

    def title(self, item):
        parsed = Parser(Lexer()).parse_document(Source("get.md", item["markdown"]))
        self.assertTrue(parsed.ok, parsed.diagnostics)
        return parsed.tree.parts[0].title.text

    def write_args(self):
        self.counter += 1

        return ["--operation-id", f"operation-{self.counter}"]

    def test_markdown_cycle_without_json_or_manual_operation_ids(self):
        created = self.run_cli("new", "--feature", "login", "--input", "-", payload=
            "# Login\n\n## Контекст\n\nДобавить вход.\n\n## Границы\n\nВход пользователя.\n")
        added = self.run_cli("delta", "--feature", "login", "--path", "api.md", "--input", "-", payload=
            "# API {type=contract}\n\nLogin API.\n\n## Login\nType: operation\n\nOpen session.\n")
        header, element = added["data"]["ids"]
        extra = self.run_cli("delta", "--feature", "login", "--input", "-", payload=
            f"## Logout\nParent: [API](ref:{header})\nType: operation\n\nClose session.\n")
        logout = extra["data"]["ids"][0]
        self.run_cli("delta", "--feature", "login", "--input", "-", payload=f'## Logout {{id="{logout}"}}\nChange: DROP\n')
        approved = self.run_cli("transition", "--feature", "login", "approve-spec", "--confirmed")
        plan = self.run_cli("create", "--feature", "login", "plan", "--input", "-", payload=
            f'# Plan\n\n## Техническое решение\n\nImplement login.\n\n## Tasks\n\n'
            f'### Login\nStatus: pending\nImplements: [Login](ref:{element})\n'
            'Expected: "Session opens."\nReview: "Check manually."\n\nUpdate login.\n')
        self.assertEqual(len({x["operation_id"] for x in (created, added, extra, approved, plan)}), 5)
        self.assertFalse((self.root / "specs/main").exists())
        self.run_cli("transition", "--feature", "login", "approve-plan", "--confirmed")
        task = plan["data"]["ids"][1]
        report = self.run_cli("create", "--feature", "login", "testrun", "--input", "-", payload=
            f'# Results\n\n## Login\nTask: [Login](ref:{task})\n'
            'Result: passed\nRan: "2026-11-24T10:00:00+01:00"\n\nSession opened.\n')
        self.assertTrue(report["data"]["ids"])
        plan_file = self.root / plan["data"]["path"]
        plan_file.write_bytes(plan_file.read_bytes().replace(b"Status: pending", b"Status: done"))
        self.run_cli("transition", "--feature", "login", "complete")
        self.run_cli("transition", "--feature", "login", "close", "--confirmed")
        self.assertEqual(self.run_cli("status", "--feature", "login")["data"]["stage"], "CLOSED")
        self.assertNotIn(b"Logout", (self.root / "specs/main/api.md").read_bytes())

    def test_object_markdown_roundtrips_through_delta_and_body_edit_preserves_sections(self):
        _, _, _, element = self.revision()
        markdown = self.objects(element, '--feature', 'revision')['data']['objects'][0]['markdown']
        args = ("delta", "--feature", "revision", "--input", "-")
        unchanged = self.run_cli(*args, payload=markdown)
        self.assertEqual(unchanged["data"]["paths"], [])
        self.run_cli(*args, payload=markdown + "\n### Гарантии\n\nSession is unique.\n")
        self.run_cli(*args, "--body", element, payload="Updated description.\n\n```text\n# literal\n```\n")
        document = self.objects( element, "--feature", "revision")["data"]["objects"][0]["markdown"]
        self.assertIn("Type: operation", document)
        self.assertIn("Updated description.", document)
        self.assertIn("# literal", document)
        self.assertIn("Session is unique.", document)
        self.run_cli(*args, "--body", element, payload="### A heading cannot be a body", ok=False)
        self.assertEqual(self.objects( element, "--feature", "revision")["data"]["objects"][0]["markdown"], document)
        reverted = self.run_cli(*args, payload=markdown)
        self.assertEqual(reverted["data"]["paths"], ["_contracts/api.md"])
        self.assertEqual(self.objects( element, "--feature", "revision")["data"]["objects"][0]["markdown"], markdown.rstrip() + "\n")

    def files(self):
        return {path.relative_to(self.root).as_posix(): path.read_bytes() for path in self.root.rglob("*")
                if path.is_file() and ".lightspec" not in path.parts}

    def new(self, route=Route.FULL):
        return self.run_cli("new", "--feature", "login", "--route", route, "--input", "-", *self.write_args(), payload=SPEC)

    def add_contract(self, title="login"):
        return self.run_cli("delta", "--feature", "login", "--input", "-", *self.write_args(), payload=[{
            "change": ChangeKind.ADDED, "path": "_contracts/api.md", "format": "contract", "data": {
                "label": "Header", "title": "API", "body": "Public API.", "children": [{
                    "label": "Element", "title": title, "body": "Открывает сессию.",
                    "properties": {"Type": {"symbol": "operation"}}}]}}])

    def plan(self, target=None, *, target_root=None):
        props = {"Status": {"symbol": "pending"}, "Expected": "Сессия открыта.", "Review": "Проверить вручную."}

        if target:
            props["Implements"] = {"ref": target, "label": "login"}

        return self.run_cli("create", "--feature", "login", "plan", "--input", "-", *self.write_args(),
                            *(["--target-main-root", str(target_root)] if target_root is not None else []), payload={
            "label": "Header", "title": "Implementation", "children": [
                {"label": "TechnicalSolution", "body": "Изменить обработчик входа."},
                {"label": "Tasks", "children": [{"label": "Task", "title": "Implement login", "body": "Обновить обработчик и проверить вход.", "properties": props}]}]})

    def transition(self, event, confirmed=False, ok=True, *, target_root=None):
        return self.run_cli("transition", "--feature", "login", event, *self.write_args(),
                            *(["--target-main-root", str(target_root)] if target_root is not None else []),
                            *(["--confirmed"] if confirmed else []), ok=ok)

    def report(self, task, *, target_root=None):
        path = self.root / "specs/new/login/plan.md"
        path.write_bytes(path.read_bytes().replace(b"Status: pending", b"Status: done"))

        return self.run_cli("create", "--feature", "login", "testrun", "--input", "-", *self.write_args(),
                            *(["--target-main-root", str(target_root)] if target_root is not None else []), payload={
            "label": "Header", "title": "Checks", "children": [{"label": "Check", "title": "Manual review",
                "properties": {"Task": {"ref": task}, "Result": {"symbol": "passed"}, "Ran": "2026-11-20T12:00:00+01:00"},
                "body": "Вход и отказ проверены вручную, результат соответствует ожиданию."}]})

    def test_full_cycle_creates_ids_metadata_checks_queries_and_closes(self):
        feature = self.new()["data"]["ids"][0]
        contract = self.add_contract("login [guest]")["data"]["ids"]
        self.assertEqual(len(contract), 2)
        before = self.files()
        status = self.run_cli("status", "--feature", "login")
        self.assertEqual(status["data"]["stage"], "DRAFT")
        self.assertEqual(status["data"]["next_event"], "approve-spec")
        rejected = self.run_cli("status", "--feature", "login", "--event", "approve-spec", ok=False)
        self.assertEqual(rejected["diagnostics"][0]["code"], "cli.input")
        self.assertEqual(self.files(), before)
        self.assertEqual(self.transition("approve-spec", ok=False)["diagnostics"][0]["code"], "process.confirmation")
        self.transition("approve-spec", True)
        plan_ids = self.plan(contract[1])["data"]["ids"]
        self.transition("approve-plan", True)
        self.report(plan_ids[1])
        self.transition("complete")
        hits = self.run_cli("search", "login", "--feature", "login", "--format", "contract")
        self.assertEqual(hits["data"]["items"][0]["id"], contract[1])
        self.assertEqual(hits["data"]["items"][0]["title"], "login [guest]")
        item = self.objects( contract[1], "--feature", "login")["data"]["objects"][0]
        self.assertEqual(self.source(item), feature)
        before = self.files()
        preview = self.run_cli("transition", "--feature", "login", "close", "--confirmed", "--dry-run", *self.write_args())
        self.assertEqual(preview["status"], "prepared")
        self.assertTrue(any(change["after"] and "Status: CLOSED" in change["after"].get("text", "") for change in preview["data"]["changes"]))
        self.assertEqual(self.files(), before)
        self.transition("close", True)
        self.assertFalse((self.root / "specs/new/login").exists())
        self.assertTrue((self.root / "specs/main/_contracts/api.md").is_file())
        self.assertIn(b"Status: CLOSED", (self.root / "specs/archive/login/spec.md").read_bytes())
        graph = self.run_cli("graph")
        self.assertIn(contract[1], [item["id"] for item in graph["data"]["nodes"]])
        graph_element = next(item for item in graph["data"]["nodes"] if item["id"] == contract[1])
        self.assertEqual((graph_element["parent"], graph_element["source"]), (contract[0], feature))
        self.assertFalse((self.target_export / ".lightspec").exists())

    def test_requirement_scenarios_and_contract_links_need_task_coverage_in_both_routes(self):
        project_root = self.root
        for route in Route:
            with self.subTest(route=route):
                self.root = project_root / route.value
                self.root.mkdir()
                feature = self.new(route)["data"]["ids"][0]
                element = self.add_contract()["data"]["ids"][1]
                requirement = self.run_cli("delta", "--feature", "login", "--path", "auth/requirements.md",
                    "--input", "-", payload=f'''# Login rules {{type=requirements}}

Rules for opening sessions.

## Second factor

### Accepted code
Contracts: [login](ref:{element})

The session opens after a valid code.
''')["data"]["ids"][1]
                if route == Route.FULL:
                    self.transition("approve-spec", True)
                task = self.plan(element)["data"]["ids"][1]
                before = self.files()
                rejected = self.transition("approve-plan", True, ok=False)
                self.assertIn("profile.coverage", {item["code"] for item in rejected["diagnostics"]})
                self.assertEqual(self.files(), before)
                plan = self.root / "specs/new/login/plan.md"
                plan.write_text(plan.read_text().replace(f"(ref:{element})",
                    f"(ref:{element}), [Second factor](ref:{requirement})"))
                self.transition("approve-plan", True)
                self.report(task)
                self.transition("complete")
                self.transition("close", True)
                self.run_cli("validate", "--workspace")
                knowledge = self.objects( requirement)["data"]
                self.assertEqual(self.source(knowledge["objects"][0]), feature)
                self.assertIn({"from": requirement, "to": element,
                    "property": "requirements.Scenario.Contracts", "target_removed": False}, knowledge["relations"])
                self.assertTrue((self.root / "specs/main/auth/requirements.md").is_file())

    def test_quick_cycle_without_delta_and_safe_repeat(self):
        self.new(Route.QUICK)
        ids = self.plan()["data"]["ids"]
        self.transition("approve-plan", True)
        self.report(ids[1])
        self.transition("complete")
        args = ["transition", "--feature", "login", "close", "--confirmed", "--operation-id", "same-close"]
        self.run_cli(*args)
        before = self.files()
        self.assertEqual(self.run_cli(*args)["status"], "replayed")
        self.assertEqual(before, self.files())

    def test_transition_validates_without_precheck_and_failed_guards_do_not_write(self):
        project_root = self.root

        for route in Route:
            with self.subTest(route=route):
                self.root = project_root / route.value
                self.root.mkdir()
                self.new(route)
                element = self.add_contract()["data"]["ids"][1]

                if route == Route.FULL:
                    self.transition("approve-spec", True)

                task = self.plan()["data"]["ids"][1]
                before = self.files()
                failed = self.transition("approve-plan", True, ok=False)
                self.assertIn("profile.coverage", {item["code"] for item in failed["diagnostics"]})
                self.assertEqual(before, self.files())

                plan_path = self.root / "specs/new/login/plan.md"
                plan_path.write_text(plan_path.read_text().replace(
                    'Review: "Проверить вручную."', f'Review: "Проверить вручную."\nImplements: [login](ref:{element})'))
                self.transition("approve-plan", True)
                self.report(task)
                plan_path.write_text(plan_path.read_text().replace("Status: done", "Status: pending"))
                before = self.files()
                failed = self.transition("complete", ok=False)
                self.assertIn("profile.equals", {item["code"] for item in failed["diagnostics"]})
                self.assertEqual(before, self.files())

                plan_path.write_text(plan_path.read_text().replace("Status: pending", "Status: done"))
                self.transition("complete")
                report_path = self.root / "specs/new/login/testrun.md"
                report_path.write_text(report_path.read_text().replace("Result: passed", "Result: failed"))
                before = self.files()
                failed = self.transition("close", True, ok=False)
                self.assertIn("profile.equals", {item["code"] for item in failed["diagnostics"]})
                self.assertEqual(before, self.files())
                self.assertFalse((self.root / "specs/archive/login").exists())

                report_path.write_text(report_path.read_text().replace("Result: failed", "Result: passed"))
                self.transition("close", True)
                self.assertFalse((self.root / "specs/new/login").exists())
                self.assertIn(b"Status: CLOSED", (self.root / "specs/archive/login/spec.md").read_bytes())

    def test_feature_slug_uses_one_required_flag_in_all_feature_commands(self):
        self.new()
        before = self.files()
        commands = [
            ("new", "other", "--input", "-"), ("new", "--input", "-"),
            ("create", "login", "plan", "--input", "-"), ("create", "plan", "--input", "-"),
            ("delta", "login", "--input", "-"), ("delta", "--input", "-"),
            ("status", "login"), ("status",),
            ("transition", "login", "approve-spec", "--confirmed"),
            ("transition", "approve-spec", "--confirmed"),
        ]
        for command in commands:
            with self.subTest(command=command):
                result = self.run_cli(*command, payload=SPEC, ok=False)
                self.assertEqual(result["diagnostics"][0]["code"], "cli.input")
                self.assertEqual(self.files(), before)
        status = self.run_cli("status", "--feature", "login")["data"]
        self.assertEqual((status["feature"], status["stage"]), ("login", "DRAFT"))

    def test_get_batch_deduplicates_objects_edges_and_reference_metadata(self):
        feature = self.new()["data"]["id"]
        header, element = self.add_contract()["data"]["ids"]
        task = self.plan(element)["data"]["ids"][1]
        before = self.files()
        data = self.objects( header, element, task, element, "--feature", "login")["data"]
        self.assertEqual([item["id"] for item in data["objects"]], [header, element, task])
        self.assertEqual(data["objects"][0]["children"], [element])
        self.assertNotIn("## login", data["objects"][0]["markdown"])
        self.assertEqual(len([edge for edge in data["relations"] if edge["property"] == "plan.Task.Implements" and edge["to"] == element]), 1)
        reference_ids = [item["id"] for item in data["references"]]
        self.assertEqual(len(reference_ids), len(set(reference_ids)))
        self.assertIn(feature, reference_ids)
        self.assertTrue(set(reference_ids).isdisjoint({header, element, task}))
        self.assertTrue(all("markdown" not in item for item in data["references"]))
        self.assertEqual(self.files(), before)
        self.objects( element, "missing", "--feature", "login", ok=False)
        self.objects( header, element, "--feature", "login", "--text", ok=False)

    def test_get_single_includes_incoming_links_and_unread_children(self):
        self.new()
        header, element = self.add_contract()["data"]["ids"]
        task = self.plan(element)["data"]["ids"][1]
        data = self.objects( element, "--feature", "login")["data"]
        self.assertEqual([item["id"] for item in data["objects"]], [element])
        self.assertTrue(any(edge["from"] == task and edge["to"] == element for edge in data["relations"]))
        self.assertIn(task, [item["id"] for item in data["references"]])
        parent = self.objects( header, "--feature", "login")["data"]
        self.assertIn(element, [item["id"] for item in parent["references"]])

    def test_search_returns_light_pages_and_snippets_only_for_body_matches(self):
        self.new()
        header, element = self.add_contract()["data"]["ids"]
        data = self.run_cli("search", "login", "--feature", "login", "--format", "contract")["data"]
        self.assertEqual(data["items"], [{"id": element, "title": "login", "format": "contract",
                                          "part": "Element", "path": "_contracts/api.md", "document_title": "API", "matched_objects": 1}])
        body = self.run_cli("search", "Открывает", "--feature", "login")["data"]["items"][0]
        self.assertEqual(body["id"], element)
        self.assertIn("Открывает", body["snippet"])
        first = self.run_cli("search", "--feature", "login", "--format", "contract", "--limit", "1")["data"]
        self.assertIsNone(first['next_offset'])
        self.assertEqual(len(first['items']), 1)
        self.assertEqual(first['items'][0]['matched_objects'], 2)

    def test_metadata_search_and_get_discover_files_and_links_without_repeating_text(self):
        self.new()
        header, element = self.add_contract()["data"]["ids"]
        task = self.plan(element)["data"]["ids"][1]
        before = self.files()
        search = self.run_cli("search", "_contracts/api.md", "--metadata-only", "--feature", "login")["data"]
        self.assertEqual([item["path"] for item in search["items"]], ["_contracts/api.md"])
        self.assertEqual(search["items"][0]["matched_objects"], 2)
        self.assertTrue(all(set(item) == {"id", "title", "format", "part", "path", "document_title", "matched_objects"}
                            for item in search["items"]))
        self.assertEqual(self.run_cli("search", "Открывает", "--metadata-only", "--feature", "login")["data"]["items"], [])
        self.assertTrue(self.run_cli("search", "Открывает", "--feature", "login")["data"]["items"])
        normal = self.objects( header, element, "--feature", "login")["data"]
        metadata = self.objects( header, element, "--metadata-only", "--feature", "login")["data"]
        self.assertEqual(metadata["relations"], normal["relations"])
        self.assertEqual(metadata["references"], normal["references"])
        self.assertTrue(any(edge["from"] == task and edge["to"] == element for edge in metadata["relations"]))
        self.assertEqual(metadata["objects"][0]["children"], [element])
        for light, full in zip(metadata["objects"], normal["objects"]):
            self.assertNotIn("markdown", light)
            self.assertEqual({key: value for key, value in light.items() if key != "title"},
                             {key: value for key, value in full.items() if key != "markdown"})
        self.objects( element, "--metadata-only", "--text", "--feature", "login", ok=False)
        self.objects( element, "missing", "--metadata-only", "--feature", "login", ok=False)
        self.assertEqual(self.files(), before)

    def test_transition_compact_details_and_preview_keep_the_same_operation_semantics(self):
        self.new()
        self.add_contract()
        before = self.files()
        preview = self.run_cli("transition", "--feature", "login", "approve-spec", "--confirmed", "--dry-run")
        self.assertEqual(self.files(), before)
        detailed = self.run_cli("transition", "--feature", "login", "approve-spec", "--confirmed", "--details")
        self.assertEqual(detailed["data"]["stage"], preview["data"]["stage"])
        self.assertEqual(detailed["data"]["changes"], [{"path": item["path"], "created": item["before"] is None,
                                                     "deleted": item["after"] is None}
                                                    for item in preview["data"]["changes"]])
        compact = self.run_cli("transition", "--feature", "login", "revise-spec")
        self.assertEqual(compact["data"]["path"], "specs/new/login")
        self.assertGreater(compact["data"]["changed_files"], 0)
        self.assertNotIn("changes", compact["data"])
        self.assertNotIn("after", compact["data"])
        self.assertEqual(compact["data"]["next_event"], "approve-spec")
        self.assertTrue(compact["operation_id"])

    def test_source_and_identity_fields_are_not_supplied_by_user(self):
        self.run_cli("new", "--feature", "bad", "--input", "-", *self.write_args(),
            payload={**SPEC, "properties": {"Status": {"symbol": Stage.CLOSED}}}, ok=False)
        self.assertEqual(self.files(), {})
        self.new()
        before = self.files()
        failed = self.run_cli("delta", "--feature", "login", "--input", "-", *self.write_args(), payload=[{
            "change": ChangeKind.ADDED, "path": "_contracts/api.md", "format": "contract", "id": "0000000000000001", "data": {"label": "Header", "title": "invalid"}}], ok=False)
        self.assertEqual(failed["diagnostics"][0]["code"], "author.input")
        self.assertEqual(before, self.files())

    def test_invalid_input_arguments_and_schema_report_structured_errors(self):
        for command in [("missing",), ("bootstrap", "unknown"), ("search", "--base-root", str(self.target_export)), ("get",), ("relations", "id"), ("context", "id")]:
            self.run_cli(*command, ok=False)

        self.run_cli("new", "--feature", "bad", "--input", "-", *self.write_args(), payload={"label": "Header", "properties": {"Bad": []}}, ok=False)
        self.assertEqual(set(sdd_validator().catalog.schemas), {"spec", "plan", "testrun", "requirements", "contract", "domain-docs", "project-doc", "adr"})


    def test_invalid_profile_is_reported_before_any_managed_write(self):
        profile = self.preset / "profile.md"
        profile.write_text('{"version":1,"guards":[{"before":["complete"],"coverage":{"plan.Task.Status":"1"}}]}')
        before = self.files()
        result = self.run_cli("new", "--feature", "bad", "--input", "-",
                              *self.write_args(), payload=SPEC, ok=False)
        self.assertEqual(result["diagnostics"][0]["code"], "profile.schema")
        self.assertEqual(self.files(), before)

    def test_every_command_loads_the_selected_profile_before_execution(self):
        feature = self.new()["data"]["id"]
        profile = self.preset / "profile.md"
        profile.write_text('{"version":')
        before = self.files()
        commands = [
            ("bootstrap", "--json"), ("validate", "--workspace"),
            ("validate", str(self.root / "specs/new/login/spec.md")),
            ("status", "--feature", "login"), ("search", "Login"), ("get", feature),
            ("graph",), ("id",),
            ("new", "--feature", "other", "--input", "-"), ("create", "--feature", "login", "plan", "--input", "-"),
            ("delta", "--feature", "login", "--input", "-"), ("transition", "--feature", "login", "approve-spec", "--confirmed"),
            ("recover",),
        ]
        for command in commands:
            with self.subTest(command=command):
                result = self.run_cli(*command, payload=SPEC, ok=False)
                self.assertEqual(result["diagnostics"][0]["code"], "profile.json")
                self.assertEqual(self.files(), before)

    def test_write_responses_include_the_resulting_feature_state_and_next_event(self):
        created = self.new(Route.QUICK)["data"]
        feature = created["id"]
        self.assertEqual(feature, created["ids"][0])
        self.assertEqual((created["feature"], created["route"], created["stage"], created["next_event"]),
                         ("login", "quick", "DRAFT", "approve-plan"))
        self.assertTrue(created["confirmation_required"])
        task = self.plan()["data"]["ids"][1]
        approved = self.transition("approve-plan", True)["data"]
        self.assertEqual((approved["id"], approved["feature"], approved["stage"], approved["next_event"]),
                         (feature, "login", "PLAN_APPROVED", "complete"))
        self.assertFalse(approved["confirmation_required"])
        expanded = self.transition("expand")["data"]
        self.assertEqual((expanded["id"], expanded["route"], expanded["stage"], expanded["next_event"]),
                         (feature, "full", "DRAFT", "approve-spec"))
        self.transition("approve-spec", True)
        self.transition("approve-plan", True)
        self.report(task)
        completed = self.transition("complete")["data"]
        self.assertEqual((completed["stage"], completed["next_event"]), ("IMPLEMENTED", "close"))
        self.assertTrue(completed["confirmation_required"])
        closed = self.transition("close", True)["data"]
        self.assertEqual((closed["id"], closed["stage"], closed["next_event"]), (feature, "CLOSED", None))
        self.assertFalse(closed["confirmation_required"])

    def test_profile_guards_block_transition_and_preview_without_writes(self):
        self.new()
        spec = self.root / "specs/new/login/spec.md"
        spec.write_text(spec.read_text() + "\n## Открытые вопросы\n\nТребует решения.\n")
        before = self.files()

        for args in [("transition", "--feature", "login", "approve-spec", "--confirmed", "--dry-run", *self.write_args()),
                     ("transition", "--feature", "login", "approve-spec", "--confirmed", *self.write_args())]:
            result = self.run_cli(*args, ok=False)
            self.assertEqual(result["diagnostics"][0]["code"], "profile.count")
            self.assertEqual(self.files(), before)

    def test_testrun_requires_an_existing_plan_without_a_parent_link(self):
        self.new()
        before = self.files()
        report = {"label": "Header", "title": "Checks"}
        result = self.run_cli("create", "--feature", "login", "testrun", "--input", "-", payload=report, ok=False)

        self.assertEqual(result["diagnostics"][0]["code"], "operation.missing_file")
        self.assertEqual(self.files(), before)
        self.plan()
        self.run_cli("create", "--feature", "login", "testrun", "--input", "-", payload=report)
        self.assertNotIn("Plan:", (self.root / "specs/new/login/testrun.md").read_text())


    def test_directory_entry_point_survives_copying_outside_repository(self):
        installed = Path(self.temp.name) / "installed skills"
        installed.mkdir()
        shutil.copytree(PROJECT / "skills/engine3", installed / "engine3", ignore=shutil.ignore_patterns("__pycache__", "tests"))
        shutil.copytree(PROJECT / "skills/filetx", installed / "filetx", ignore=shutil.ignore_patterns("__pycache__", "tests"))
        shutil.copytree(FORMATS, installed / "formats")
        shutil.copytree(PRESET, self.root / "lightspec")
        (self.root / "lightspec.json").write_text(json.dumps({"version": 1, "preset": "lightspec"}))
        process = subprocess.run([sys.executable, str(installed / "engine3"), "bootstrap", "--json"], cwd=self.root,
            capture_output=True, text=True, timeout=10)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertIn("plan", json.loads(process.stdout)["data"]["markdown"])
        catalog = subprocess.run([sys.executable, str(installed / "engine3"), "bootstrap", "--json"], cwd=self.root,
            capture_output=True, text=True, timeout=10)
        self.assertEqual(catalog.returncode, 0, catalog.stderr)
        self.assertIn('adr', json.loads(catalog.stdout)['data']['markdown'])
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

    def test_recover_loads_configuration_before_resuming_the_journal(self):
        (self.root / "data").mkdir()
        (self.root / "data/file").write_bytes(b"old")
        storage = InterruptedStorage(self.root, 1, journal_dir=".lightspec")
        snapshot = storage.snapshot(("data",))
        transaction = FileTransaction("interrupted", "test", snapshot, (
            FileChange("data/file", snapshot.files["data/file"], FileImage(b"new")),))

        with self.assertRaises(Crash):
            storage.commit(transaction)

        profile = self.preset / "profile.md"
        profile.rename(self.preset / "saved-profile.md")
        self.run_cli("recover", "--complete", ok=False)
        (self.preset / "saved-profile.md").rename(profile)
        result = self.run_cli("recover", "--complete")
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
        shutil.copytree(self.root / "specs/main", self.target_export, dirs_exist_ok=True)

        return feature, contract

    def revision(self):
        previous, (header, element) = self.close_first_feature()
        feature = self.run_cli("new", "--feature", "revision", "--input", "-", *self.write_args(), payload=SPEC)["data"]["ids"][0]

        return previous, feature, header, element

    def modification(self, identifier, *, header=False, **data):
        own = {"label": "Header", "title": "API", "body": "Public API."} if header else {
            "label": "Element", "title": "login", "body": "Открывает сессию.",
            "properties": {"Type": {"symbol": "operation"}}}
        own.update(data)

        return {"change": ChangeKind.MODIFIED, "id": identifier, "path": "_contracts/api.md", "data": own}

    def test_noop_delta_is_success_without_files_and_has_an_idempotent_receipt(self):
        previous, feature, header, element = self.revision()
        before = self.files()
        requests = [self.modification(header, header=True), self.modification(element)]
        args = ("delta", "--feature", "revision", "--input", "-", "--operation-id", "noop")
        result = self.run_cli(*args, payload=requests)
        self.assertEqual(result["status"], "committed")
        self.assertEqual(result["data"], {"ids": [], "paths": []})
        self.assertEqual(self.files(), before)
        self.assertFalse((self.root / "specs/new/revision/delta").exists())
        self.assertEqual(self.source(self.objects( element, "--feature", "revision")["data"]["objects"][0]), previous)
        self.assertEqual(self.run_cli(*args, payload=requests)["status"], "replayed")
        changed = self.run_cli(*args, payload=[self.modification(element, body="Changed.")])
        self.assertEqual(changed["status"], "replayed")
        self.run_cli("delta", "--feature", "revision", "--input", "-", *self.write_args(), payload=[], ok=False)
        self.assertEqual(self.files(), before)

    def test_mixed_delta_keeps_child_change_and_addition_without_parent_record(self):
        previous, feature, header, element = self.revision()
        main_path = self.root / "specs/main/_contracts/api.md"
        before = main_path.read_bytes()
        result = self.run_cli("delta", "--feature", "revision", "--input", "-", *self.write_args(), payload=[
            self.modification(element, body="Updated operation."), self.modification(header, header=True),
            {"change": ChangeKind.ADDED, "format": "contract", "label": "Element", "parent": header,
             "path": "_contracts/api.md", "data": {"label": "Element", "title": "logout",
             "body": "Close session.", "properties": {"Type": {"symbol": "operation"}}}}])
        self.assertEqual(len(result["data"]["ids"]), 1)
        self.assertEqual(result["data"]["paths"], ["_contracts/api.md"])
        delta = (self.root / "specs/new/revision/delta/_contracts/api.md").read_text()
        self.assertEqual(delta.count("Change:"), 2)
        self.assertNotIn(f'# API {{type=contract, id="{header}"}}', delta)
        self.assertIn(f'Previous: [Login](ref:{previous})', delta)
        self.assertIn(f'Source: [Login](ref:{feature})', delta)
        self.assertEqual(self.source(self.objects( header, "--feature", "revision")["data"]["objects"][0]), previous)
        self.assertEqual(self.source(self.objects( element, "--feature", "revision")["data"]["objects"][0]), feature)
        self.assertEqual(main_path.read_bytes(), before)
        # Пустая правка не отменяет уже существующую запись delta.
        before = self.files()
        self.run_cli("delta", "--feature", "revision", "--input", "-", *self.write_args(), payload=[self.modification(element)])
        self.assertEqual(self.files(), before)

    def test_noop_ignores_derived_reference_labels_and_line_endings(self):
        previous, feature, header, element = self.revision()
        path = self.root / "specs/main/_contracts/api.md"
        text = path.read_text().replace("Type: operation", f"Type: operation\nInput: [Old label](ref:{element})")
        path.write_bytes(text.replace("\n", "\r\n").encode())
        before = self.files()
        request = self.modification(element, body="\nОткрывает сессию.\n\n", properties={
            "Input": {"ref": element, "label": "New label"}, "Type": {"symbol": "operation"}})
        result = self.run_cli("delta", "--feature", "revision", "--input", "-", *self.write_args(), payload=[request])
        self.assertEqual(result["data"]["paths"], [])
        self.assertEqual(self.files(), before)

    def test_delta_can_be_created_edited_and_dropped_at_every_active_stage(self):
        self.new()
        spec = self.root / "specs/new/login/spec.md"

        for stage in (Stage.DRAFT, Stage.SPEC_APPROVED, Stage.PLAN_APPROVED, Stage.IMPLEMENTED):
            with self.subTest(stage=stage):
                self.assertIn(f"Status: {stage}", spec.read_text())
                before = self.files()
                metadata = spec.read_bytes()
                created = self.run_cli("delta", "--feature", "login", "--path", "_project/context.md", "--input", "-",
                    payload="# Context {type=project-doc}\n\nImplementation details.\n")
                identifier = created["data"]["ids"][0]
                delta = self.root / "specs/new/login/delta/_project/context.md"
                self.run_cli("delta", "--feature", "login", "--body", identifier, "--input", "-",
                    payload="Clarified implementation details.")
                self.assertIn("Clarified implementation details.", delta.read_text())
                self.assertEqual(spec.read_bytes(), metadata)
                self.assertEqual({path: value for path, value in self.files().items()
                                  if not path.startswith("specs/new/login/delta/")}, before)
                self.run_cli("delta", "--feature", "login", "--input", "-",
                    payload=f'# Context {{type=project-doc, id="{identifier}"}}\nChange: DROP\n')
                self.assertEqual(self.files(), before)

            if stage == Stage.DRAFT:
                self.transition("approve-spec", confirmed=True)
            elif stage == Stage.SPEC_APPROVED:
                task = self.plan()["data"]["ids"][1]
                self.transition("approve-plan", confirmed=True)
            elif stage == Stage.PLAN_APPROVED:
                self.report(task)
                self.transition("complete")

        self.transition("close", confirmed=True)
        before = self.files()
        result = self.run_cli("delta", "--feature", "login", "--path", "_project/context.md", "--input", "-",
            payload="# Context {type=project-doc}\n\nClosed feature edit.\n", ok=False)
        self.assertEqual(result["diagnostics"][0]["code"], "operation.missing_file")
        self.assertEqual(self.files(), before)

    def test_delta_rejects_closed_metadata_in_the_active_directory(self):
        self.new()
        spec = self.root / "specs/new/login/spec.md"
        spec.write_text(spec.read_text().replace("Status: DRAFT", "Status: CLOSED"))
        before = self.files()
        result = self.run_cli("delta", "--feature", "login", "--path", "_project/context.md", "--input", "-",
            payload="# Context {type=project-doc}\n\nClosed feature edit.\n", ok=False)

        self.assertEqual(result["diagnostics"][0]["code"], "author.stage")
        self.assertEqual(self.files(), before)

    def test_delta_revises_an_existing_record_and_drops_it_without_touching_main(self):
        _, _, _, element = self.revision()
        main_before = (self.root / "specs/main/_contracts/api.md").read_bytes()
        args = ("delta", "--feature", "revision", "--input", "-")
        for body in ("First version.", "Reviewed version."):
            request = self.modification(element, body=body)
            request.pop("path")
            self.run_cli(*args, *self.write_args(), payload=[request])

        path = self.root / "specs/new/revision/delta/_contracts/api.md"
        self.assertEqual(path.read_text().count("Change:"), 1)
        self.assertIn("Reviewed version.", path.read_text())
        self.run_cli(*args, *self.write_args(), payload=[{"change": "DROP", "id": element}])
        self.assertFalse(path.exists())
        self.assertEqual((self.root / "specs/main/_contracts/api.md").read_bytes(), main_before)

    def test_delta_revises_added_objects_and_rejects_partial_drop(self):
        self.new()
        header, element = self.add_contract()["data"]["ids"]
        args = ("delta", "--feature", "login", "--input", "-")
        before = self.files()
        self.run_cli(*args, *self.write_args(), payload=[{"change": "DROP", "id": header}], ok=False)
        self.assertEqual(self.files(), before)
        request = self.modification(header, header=True, body="Reviewed API.")
        request.pop("path")
        amended = self.run_cli(*args, *self.write_args(), payload=[request])
        self.assertEqual(amended["data"]["ids"], [])
        self.assertIn("Reviewed API.", self.objects( header, "--feature", "login")["data"]["objects"][0]["markdown"])
        self.assertEqual(self.objects( element, "--feature", "login")["data"]["objects"][0]["parent"], header)
        self.run_cli(*args, *self.write_args(),
                     payload=[{"change": "DROP", "id": key} for key in (header, element)])
        self.assertEqual(self.run_cli("status", "--feature", "login")["data"]["delta"], [])

    def test_modified_non_id_section_is_compared_as_own_content(self):
        previous, feature, header, element = self.revision()
        path = self.root / "specs/main/_contracts/api.md"
        path.write_text(path.read_text() + "\n### Формат\n\nJSON.\n")
        request = self.modification(element, children=[{"label": "Format", "body": "JSON."}])
        before = self.files()
        result = self.run_cli("delta", "--feature", "revision", "--input", "-", *self.write_args(), payload=[request])
        self.assertEqual(result["data"]["paths"], [])
        self.assertEqual(self.files(), before)
        request["data"]["children"][0]["body"] = "XML."
        self.run_cli("delta", "--feature", "revision", "--input", "-", *self.write_args(), payload=[request])
        self.assertIn("XML.", (self.root / "specs/new/revision/delta/_contracts/api.md").read_text())
        self.assertEqual(path.read_bytes(), before["specs/main/_contracts/api.md"])

    def test_equal_content_with_new_document_path_is_preserved(self):
        previous, feature, header, element = self.revision()
        before = self.files()
        request = self.modification(header, header=True)
        request["path"] = "_contracts/renamed.md"
        self.run_cli("delta", "--feature", "revision", "--input", "-", *self.write_args(), payload=[request])
        self.assertIn("Change: MODIFIED", (self.root / "specs/new/revision/delta/_contracts/renamed.md").read_text())
        self.assertEqual(self.source(self.objects( header, "--feature", "revision")["data"]["objects"][0]), feature)
        self.assertEqual(self.files()["specs/main/_contracts/api.md"], before["specs/main/_contracts/api.md"])

    def test_equal_content_with_new_parent_is_preserved(self):
        previous, feature, header, element = self.revision()
        path = self.root / "specs/main/_contracts/api.md"
        extra = f'''\n## stay {{id="0000000000000011"}}
Source: [Login](ref:{previous})
Type: operation

Stay here.
'''
        path.write_text(path.read_text() + extra)
        second = path.with_name("second.md")
        second.write_text(f'''# Second {{type=contract, id="0000000000000012"}}
Source: [Login](ref:{previous})

Other API.
''' + extra.replace("0000000000000011", "0000000000000013"))
        before = self.files()
        request = self.modification(element)
        request.update(parent="0000000000000012", path="_contracts/second.md")
        self.run_cli("delta", "--feature", "revision", "--input", "-", *self.write_args(), payload=[request])
        delta = (self.root / "specs/new/revision/delta/_contracts/second.md").read_text()
        self.assertIn("Parent: [Second](ref:0000000000000012)", delta)

        for name, content in before.items():
            self.assertEqual(self.files()[name], content)

    def test_noop_comparison_does_not_hide_invalid_or_duplicate_requests(self):
        previous, feature, header, element = self.revision()
        bad_path = self.modification(element)
        bad_path["path"] = "_contracts/wrong.md"
        child = self.modification(header, header=True, children=[self.modification(element)["data"]])
        moving_parent = {"change": ChangeKind.MOVE, "id": header, "path": "_contracts/renamed.md"}
        before = self.files()

        for requests, code in [([bad_path], "delta.path"), ([child], "create.independent_child"),
                               ([moving_parent, self.modification(element)], "delta.path"),
                               ([self.modification(element), self.modification(element, body="Changed.")], "author.duplicate_record")]:
            with self.subTest(code=code):
                result = self.run_cli("delta", "--feature", "revision", "--input", "-", *self.write_args(), payload=requests, ok=False)
                self.assertIn(code, [item["code"] for item in result["diagnostics"]])
                self.assertEqual(self.files(), before)

    def test_modified_element_and_header_move_retain_ids_and_independent_versions(self):
        previous, (header, element) = self.close_first_feature()
        feature = self.run_cli("new", "--feature", "revision", "--input", "-", *self.write_args(), payload=SPEC)["data"]["ids"][0]
        result = self.run_cli("delta", "--feature", "revision", "--input", "-", *self.write_args(), payload=[
            {"change": ChangeKind.MODIFIED, "path": "_contracts/moved.md", "id": element,
             "data": {"label": "Element", "title": "login-v2", "body": "New login.", "properties": {"Type": {"symbol": "operation"}}}},
            {"change": ChangeKind.MOVE, "path": "_contracts/moved.md", "id": header}])
        self.assertEqual(result["data"]["ids"], [])
        moved = self.objects( header, "--feature", "revision")["data"]["objects"][0]
        self.assertEqual(moved["path"], "_contracts/moved.md")
        self.assertEqual(self.source(moved), feature)
        child = self.objects( element, "--feature", "revision")["data"]["objects"][0]
        self.assertEqual(self.title(child), "login-v2")
        raw = (self.root / "specs/new/revision/delta/_contracts/moved.md").read_text()
        self.assertIn(f"ref:{previous}", raw)
        self.assertIn(f'id="{element}"', raw)

    def test_modified_header_does_not_require_or_rewrite_independent_element(self):
        previous, (header, element) = self.close_first_feature()
        feature = self.run_cli("new", "--feature", "revision", "--input", "-", *self.write_args(), payload=SPEC)["data"]["ids"][0]
        self.run_cli("delta", "--feature", "revision", "--input", "-", *self.write_args(), payload=[
            {"change": ChangeKind.MODIFIED, "path": "_contracts/api.md", "id": header,
             "data": {"label": "Header", "title": "API v2", "body": "New header only."}}])
        parent = self.objects( header, "--feature", "revision")["data"]["objects"][0]
        child = self.objects( element, "--feature", "revision")["data"]["objects"][0]
        self.assertEqual(self.source(parent), feature)
        self.assertEqual(self.source(child), previous)
        self.assertEqual(self.title(child), "login")

    def test_document_move_relocates_existing_child_drafts_without_losing_edits(self):
        _, (header, element) = self.close_first_feature()
        self.run_cli("new", "--feature", "revision", "--input", "-", payload=SPEC)
        self.run_cli("delta", "--feature", "revision", "--body", element, "--input", "-", payload="Updated login.\n")
        added = self.run_cli("delta", "--feature", "revision", "--input", "-", payload=
            f'## logout\nParent: [API](ref:{header})\nType: operation\n\nEnd session.\n')
        child = added["data"]["ids"][0]
        self.run_cli("delta", "--feature", "revision", "--path", "_contracts/moved.md", "--input", "-", payload=
            f'# API {{id="{header}"}}\nChange: MOVE\n')
        for identifier in (header, element, child):
            self.assertEqual(self.objects( identifier, "--feature", "revision")["data"]["objects"][0]["path"],
                             "_contracts/moved.md")
        self.assertIn("Updated login.", self.objects( element, "--feature", "revision")["data"]["objects"][0]["markdown"])
        delta = self.root / "specs/new/revision/delta/_contracts"
        self.assertFalse((delta / "api.md").exists())
        self.assertIn(child, (delta / "moved.md").read_text())
        self.assertTrue((self.root / "specs/main/_contracts/api.md").exists())

    def test_get_returns_complete_requested_text_without_loading_related_bodies(self):
        self.new()
        header, element = self.add_contract()["data"]["ids"]
        body = "Long description. " * 2000
        self.run_cli("delta", "--feature", "login", "--body", element, "--input", "-", payload=body)
        data = self.objects( element, "--feature", "login")["data"]
        self.assertIn(body, data["objects"][0]["markdown"])
        self.assertEqual(len(data["objects"]), 1)
        self.assertTrue(all("markdown" not in item for item in data["references"]))

    def test_header_removal_cascades_and_removed_elements_remain_queryable(self):
        _, (header, element) = self.close_first_feature()
        self.run_cli("new", "--feature", "remove", "--input", "-", *self.write_args(), payload=SPEC)
        self.run_cli("delta", "--feature", "remove", "--input", "-", *self.write_args(), payload=[
            {"change": ChangeKind.REMOVED, "path": "_contracts/api.md", "id": header}])
        self.objects( element, "--feature", "remove", ok=False)
        removed = self.objects( element, "--feature", "remove", "--include-removed")
        self.assertTrue(removed["data"]["objects"][0]["removed"])
        raw = (self.root / "specs/new/remove/delta/_contracts/api.md").read_text()
        self.assertNotIn("Source:", raw)
        self.assertNotIn("Parent:", raw)

    def test_full_cycle_covers_cascade_and_publishes_only_live_knowledge(self):
        _, (header, element) = self.close_first_feature()
        self.run_cli("new", "--feature", "remove", "--input", "-", *self.write_args(), payload=SPEC)
        self.run_cli("delta", "--feature", "remove", "--input", "-", *self.write_args(), payload=[
            {"change": ChangeKind.REMOVED, "path": "_contracts/api.md", "id": header}])
        self.run_cli("transition", "--feature", "remove", "approve-spec", "--confirmed", *self.write_args())
        created = self.run_cli("create", "--feature", "remove", "plan", "--input", "-", *self.write_args(), payload={
            "label": "Header", "title": "Remove API", "children": [
                {"label": "TechnicalSolution", "body": "Remove the obsolete handler."},
                {"label": "Tasks", "children": [{"label": "Task", "title": "Delete handler", "body": "Delete and verify.",
                    "properties": {"Status": {"symbol": "done"}, "Expected": "API removed.", "Review": "Verify absence."}}]}]})
        task = created["data"]["ids"][1]
        before = self.files()
        rejected = self.run_cli("transition", "--feature", "remove", "approve-plan", "--confirmed", *self.write_args(), ok=False)
        self.assertEqual(rejected["diagnostics"][0]["code"], "profile.coverage")
        self.assertEqual(self.files(), before)
        plan = self.root / "specs/new/remove/plan.md"
        plan.write_text(plan.read_text().replace('Review: "Verify absence."', f'Review: "Verify absence."\nImplements: [login](ref:{element})'))
        self.run_cli("transition", "--feature", "remove", "approve-plan", "--confirmed", *self.write_args())
        self.run_cli("create", "--feature", "remove", "testrun", "--input", "-", *self.write_args(), payload={
            "label": "Header", "title": "Removal checked", "children": [{"label": "Check", "title": "Verify removal",
                "body": "The API is absent.", "properties": {"Task": {"ref": task}, "Result": {"symbol": "passed"}, "Ran": "today"}}]})
        self.run_cli("transition", "--feature", "remove", "complete", *self.write_args())
        self.run_cli("transition", "--feature", "remove", "close", "--confirmed", *self.write_args())
        self.assertFalse((self.root / "specs/main/_contracts/api.md").exists())
        self.assertIn(f"ref:{element}", (self.root / "specs/archive/remove/plan.md").read_text())
        self.assertIn("Status: CLOSED", (self.root / "specs/archive/remove/spec.md").read_text())
        self.run_cli("graph")
        from skills.engine3.adapters import FileStorage
        loaded = assemble_workspace(sdd_validator(), FileStorage(self.root), profile=load_profile(PROFILE, sdd_validator()))[0].load()
        self.assertTrue(loaded.ok, loaded.diagnostics)
        self.assertIn(element, loaded.workspace.ids.occupied_ids)
        self.assertNotIn(element, loaded.workspace.views["main"].objects)


    def test_parent_ids_and_generated_metadata_cover_part_add_move_and_removal(self):
        first, (header, element) = self.close_first_feature()
        self.run_cli("new", "--feature", "revise", "--input", "-", *self.write_args(), payload=SPEC)
        added = self.run_cli("delta", "--feature", "revise", "--input", "-", *self.write_args(), payload=[{
            "change": ChangeKind.ADDED, "path": "_contracts/api.md", "format": "contract", "parent": header,
            "data": {"label": "Element", "title": "logout", "properties": {"Type": {"symbol": "operation"}}, "body": "End session."}}])
        replacement = added["data"]["ids"][0]
        other = self.run_cli("delta", "--feature", "revise", "--input", "-", *self.write_args(), payload=[{
            "change": ChangeKind.ADDED, "path": "_contracts/other.md", "format": "contract", "data": {
                "label": "Header", "title": "Other API", "body": "Other API.", "children": [{
                    "label": "Element", "title": "ping", "body": "Ping.", "properties": {"Type": {"symbol": "operation"}}}]}}])
        parent, nested = other["data"]["ids"]
        self.run_cli("delta", "--feature", "revise", "--input", "-", *self.write_args(), payload=[{
            "change": ChangeKind.MOVE, "id": element, "parent": parent, "path": "_contracts/other.md"}])
        moved = self.objects( element, "--feature", "revise")["data"]["objects"][0]
        self.assertEqual(moved["parent"], parent)
        self.assertEqual(self.objects( nested, "--feature", "revise")["data"]["objects"][0]["parent"], parent)
        raw = (self.root / "specs/new/revise/delta/_contracts/other.md").read_text()
        self.assertIn(f"Previous: [Login](ref:{first})", raw)
        self.assertIn(f"ref:{parent}", raw)
        self.assertEqual(self.objects( replacement, "--feature", "revise")["data"]["objects"][0]["parent"], header)

    def test_part_removal_derives_parent_and_does_not_emit_new_source(self):
        first, (header, element) = self.close_first_feature()
        self.run_cli("new", "--feature", "replace", "--input", "-", *self.write_args(), payload=SPEC)
        self.run_cli("delta", "--feature", "replace", "--input", "-", *self.write_args(), payload=[
            {"change": ChangeKind.REMOVED, "id": element, "path": "_contracts/api.md"},
            {"change": ChangeKind.ADDED, "format": "contract", "parent": header, "path": "_contracts/api.md",
             "data": {"label": "Element", "title": "replacement", "body": "New endpoint.", "properties": {"Type": {"symbol": "operation"}}}}])
        raw = (self.root / "specs/new/replace/delta/_contracts/api.md").read_text()
        removed = raw.split("## replacement")[0]
        self.assertIn(f"Parent: [API](ref:{header})", removed)
        self.assertIn(f"ref:{first}", removed)
        self.assertNotIn("Source:", removed)

    def test_read_and_new_feature_do_not_reconstruct_old_archive_operations(self):
        _, (_, element) = self.close_first_feature()
        # Архивная операция читается для учёта ID, без повторного применения.
        archive = self.root / "specs/archive/login/delta/_contracts/api.md"
        archive.write_text(f'## Old entry {{id="{element}"}}\nChange: MODIFIED\n')
        self.run_cli("graph")
        self.run_cli("new", "--feature", "next", "--input", "-", *self.write_args(), payload=SPEC)
        spec = (self.root / "specs/new/next/spec.md").read_text()
        self.assertNotIn("Based-on", spec)
        self.assertNotIn("Base-commit", spec)

    def test_creation_collision_in_another_active_material_blocks_raw_delta(self):
        self.new()
        task = self.plan()["data"]["ids"][1]
        other = self.run_cli("new", "--feature", "other", "--input", "-", *self.write_args(), payload=SPEC)["data"]["ids"][0]
        directory = self.root / "specs/new/other/delta"
        directory.mkdir()
        (directory / "bad.md").write_text(f'# Collision {{type=contract, id="{task}"}}\nChange: ADDED\nSource: [other](ref:{other})\n\nCollision.\n')
        before = self.files()
        result = self.run_cli("transition", "--feature", "other", "approve-spec", "--confirmed", *self.write_args(), ok=False)
        self.assertEqual(result["diagnostics"][0]["code"], "workspace.id_collision")
        self.assertEqual(self.files(), before)

    def test_previous_is_pinned_and_conflict_does_not_rewrite_delta(self):
        _, (_, element) = self.close_first_feature()
        self.run_cli("new", "--feature", "revise", "--input", "-", *self.write_args(), payload=SPEC)
        self.run_cli("delta", "--feature", "revise", "--input", "-", *self.write_args(), payload=[{
            "change": ChangeKind.MODIFIED, "id": element, "path": "_contracts/api.md", "data": {
                "label": "Element", "title": "login", "body": "Reviewed behavior.", "properties": {"Type": {"symbol": "operation"}}}}])
        remote = "0000000000000071"
        spec = (self.root / "specs/archive/login/spec.md").read_text()
        parsed = Parser(Lexer()).parse_document(Source("spec", spec)).tree
        feature = next(item.value.text for item in parsed.parts[0].annotation.items if item.name.text == "id")
        directory = self.root / "specs/archive/remote"
        directory.mkdir()
        (directory / "spec.md").write_text(spec.replace(feature, remote))
        main = self.root / "specs/main/_contracts/api.md"
        raw = main.read_text()
        root, child = raw.split("## login", 1)
        main.write_text(root + "## login" + child.replace(f"ref:{feature}", f"ref:{remote}"))
        before = self.files()
        result = self.run_cli("transition", "--feature", "revise", "approve-spec", "--confirmed", *self.write_args(), ok=False)
        self.assertEqual(result["diagnostics"][0]["code"], "delta.previous")
        result = self.run_cli("delta", "--feature", "revise", "--body", element, "--input", "-", payload="New body.", ok=False)
        self.assertEqual(result["diagnostics"][0]["code"], "delta.previous")
        self.assertEqual(self.files(), before)

    def test_invalid_source_registry_is_rejected_before_feature_creation(self):
        directory = Path(self.temp.name) / "bad-source"
        shutil.copytree(self.preset / "formats", directory)
        contract = directory / "contracts.md"
        header = '# <text> {label=Header, identifiable, count=1, body=required}\n'
        contract.write_text(contract.read_text().replace(header, header + 'Source: ref(spec) {count=0..1}\n'))
        before = self.files()
        shutil.copytree(directory, self.preset / "formats", dirs_exist_ok=True)
        result = self.run_cli("new", "--feature", "bad", "--input", "-", *self.write_args(), payload=SPEC, ok=False)
        self.assertIn('schema.source', {item['code'] for item in result['diagnostics']})
        self.assertEqual(self.files(), before)

    def test_retired_base_arguments_and_refresh_are_rejected(self):
        for args in [("--base-root", str(self.root), "graph"), ("--base-commit", "a" * 40, "graph"), ("refresh", "login")]:
            self.run_cli(*args, ok=False)

    def test_failed_delta_batch_does_not_write_partial_records(self):
        self.new()
        before = self.files()
        self.run_cli("delta", "--feature", "login", "--input", "-", *self.write_args(), payload=[
            {"change": ChangeKind.ADDED, "path": "_contracts/api.md", "format": "contract", "data": {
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

    def test_removed_rebuild_command_is_rejected_without_writes(self):
        from skills.engine3.adapters.cli import arguments
        self.new()
        self.add_contract()
        before = self.files()
        self.assertNotIn("rebuild", arguments().format_help())
        for flags in ([], ["--dry-run"]):
            result = self.run_cli("rebuild", "--feature", "login", *flags, ok=False)
            self.assertEqual(result["diagnostics"][0]["code"], "cli.input")
            self.assertEqual(self.files(), before)

    def test_close_cli_preview_replay_and_full_cycle_use_explicit_target(self):
        feature = self.new()["data"]["ids"][0]
        _, element = self.add_contract()["data"]["ids"]
        target_args = ["--target-main-root", str(self.target_export)]
        before = self.files()
        item = self.objects( element, "--feature", "login", *target_args)["data"]["objects"][0]
        self.assertEqual(self.source(item), feature)
        self.assertEqual(self.files(), before)
        self.transition("approve-spec", True, target_root=self.target_export)
        task = self.plan(element, target_root=self.target_export)["data"]["ids"][1]
        self.transition("approve-plan", True, target_root=self.target_export)
        self.report(task, target_root=self.target_export)
        self.transition("complete", target_root=self.target_export)
        self.assertFalse((self.root / "specs/main").exists())
        args = ["transition", "--feature", "login", "close", "--confirmed",
                *target_args, "--operation-id", "accepted"]
        before = self.files()
        preview = self.run_cli(*args, "--dry-run")
        self.assertEqual(preview["status"], "prepared")
        main_changes = [item for item in preview["data"]["changes"] if item["path"].startswith("specs/main/")]
        self.assertTrue(main_changes)
        self.assertTrue(all("Change:" not in item["after"].get("text", "") for item in main_changes))
        self.assertEqual(self.files(), before)
        self.assertEqual(self.run_cli(*args)["status"], "committed")
        accepted = self.files()
        self.assertEqual(self.run_cli(*args)["status"], "replayed")
        self.assertEqual(self.files(), accepted)
        self.assertFalse((self.root / "specs/new/login").exists())
        self.assertEqual((self.root / "specs/main/_contracts/api.md").read_bytes().count(element.encode()), 1)
        self.assertFalse((self.target_export / ".lightspec").exists())

    def test_close_cli_uses_target_despite_conflicted_working_main(self):
        self.new()
        _, element = self.add_contract()["data"]["ids"]
        self.transition("approve-spec", True)
        task = self.plan(element)["data"]["ids"][1]
        self.transition("approve-plan", True)
        self.report(task)
        self.transition("complete")
        main = self.root / "specs/main/_contracts/api.md"
        main.parent.mkdir(parents=True)
        main.write_bytes(b"<<<<<<< HEAD\nconflict\n=======\nremote\n>>>>>>> develop\n")
        before = self.files()
        self.transition("close", True, ok=False)
        self.transition("close", True, target_root=self.target_export / "missing", ok=False)
        self.assertEqual(self.files(), before)
        self.transition("close", True, target_root=self.target_export)
        self.assertNotIn(b"<<<<<<<", main.read_bytes())
        self.assertIn(b"Source:", main.read_bytes())

    def test_target_main_root_reads_knowledge_directly_and_rejects_a_project_root(self):
        _, (_, element) = self.close_first_feature()
        result = self.objects( element, "--target-main-root", str(self.target_export))
        self.assertEqual(result["data"]["objects"][0]["path"], "_contracts/api.md")
        self.assertFalse((self.target_export / ".lightspec").exists())
        project_export = Path(self.temp.name) / "whole-project-export"
        shutil.copytree(self.target_export, project_export / "specs/main")
        before = self.files()
        failed = self.objects( element, "--target-main-root", str(project_export), ok=False)
        self.assertEqual(failed["diagnostics"][0]["code"], "cli.input")
        self.assertEqual(before, self.files())

    def test_feature_status_and_saved_target_resume_without_export(self):
        self.new()
        _, element = self.add_contract()["data"]["ids"]
        exported_file = self.target_export / "metadata.txt"
        exported_file.parent.mkdir(parents=True, exist_ok=True)
        exported_file.write_bytes(b"from target")
        target_args = ("--target-main-root", str(self.target_export))
        self.run_cli("transition", "--feature", "login", "approve-spec", "--confirmed", *target_args, "--dry-run")
        self.assertEqual(self.run_cli("status", "--feature", "login")["data"]["target_main"], "working")
        self.run_cli("delta", "--feature", "login", "--body", element, "--input", "-",
                     *target_args, payload="Updated behavior.")
        shutil.rmtree(self.target_export)
        status = self.run_cli("status", "--feature", "login")["data"]
        self.assertEqual((status["stage"], status["next_event"], status["target_main"]),
                         ("DRAFT", "approve-spec", "saved"))
        self.assertEqual(len(status["delta"]), 1)
        self.assertEqual(self.objects( element, "--feature", "login")["data"]["objects"][0]["id"], element)
        self.assertFalse((self.root / "specs/main").exists())
        self.transition("approve-spec", True)
        task = self.plan(element)["data"]["ids"][1]
        self.transition("approve-plan", True)
        self.report(task)
        self.transition("complete")
        self.transition("close", True)
        self.assertEqual((self.root / "specs/main/metadata.txt").read_bytes(), b"from target")
        status = self.run_cli("status", "--feature", "login")["data"]
        self.assertEqual((status["stage"], status["next_event"], status["target_main"]),
                         ("CLOSED", None, "working"))

    def test_recover_delta_also_recovers_its_saved_target(self):
        self.new()
        _, element = self.add_contract()["data"]["ids"]
        storage = InterruptedStorage(self.root, 1, journal_dir=".lightspec")
        _, authoring = assemble_workspace(sdd_validator(), storage, profile=load_profile(PROFILE, sdd_validator()), target_main={}, target_feature="login")
        with self.assertRaises(Crash):
            authoring.delta("interrupted-delta", "login", Source("edit.md", "Updated behavior."), body_id=element)

        self.run_cli("status", "--feature", "login", ok=False)
        self.run_cli("recover", "--complete")
        self.assertEqual(self.run_cli("status", "--feature", "login")["data"]["target_main"], "saved")
        self.assertEqual(self.objects( element, "--feature", "login")["data"]["objects"][0]["id"], element)

    def test_reopen_without_delta_edits_requires_t_for_complete_and_close(self):
        self.close_first_feature()
        main = self.root / "specs/main/_contracts/api.md"
        before = main.read_bytes()
        target = Path(self.temp.name) / "target"
        target.mkdir()
        self.transition("revise-implementation")
        self.assertEqual(main.read_bytes(), before)
        self.assertFalse((self.root / "specs/archive/login").exists())
        failed = self.transition("complete", ok=False)
        self.assertIn("delta.occupied_id", {item["code"] for item in failed["diagnostics"]})
        self.assertEqual(main.read_bytes(), before)
        self.transition("complete", target_root=target)
        self.transition("close", True, target_root=target)
        self.assertEqual(main.read_bytes(), before)
        self.run_cli("transition", "--feature", "login", "revise-spec", "--reopen-main-root", str(target), *self.write_args(), ok=False)

    def test_validate_workspace_has_exclusive_arguments_and_loads_the_profile(self):
        profile = self.preset / "profile.md"
        profile.rename(self.preset / "saved-profile.md")
        self.run_cli("validate", "--workspace", ok=False)
        (self.preset / "saved-profile.md").rename(profile)
        result = self.run_cli("validate", "--workspace")
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["data"], {"workspace": True, "documents": 0, "objects": 0})
        before = self.files()

        for args in [("validate",), ("check", "login"), ("status",), ("status", "--feature", "login", "--workspace"),
                     ("validate", "document.md", "--workspace"), ("validate", "--workspace", "--delta-feature", "id"),
                     ("validate", "--workspace", "--event", "close"),
                     ("validate", "--workspace", "--target-main-root", str(self.target_export))]:
            with self.subTest(args=args):
                self.run_cli(*args, ok=False)
                self.assertEqual(self.files(), before)

    def test_validate_workspace_after_reopening_checks_working_files_without_delta_or_t(self):
        self.close_first_feature()
        self.transition("revise-implementation")
        (self.root / "specs/new/login/delta/_contracts/api.md").write_bytes(b"unresolved pending delta")
        before = self.files()
        result = self.run_cli("validate", "--workspace")
        self.assertEqual(result["data"]["documents"], 1)
        self.assertEqual(result["data"]["objects"], 2)
        self.assertEqual(self.files(), before)
        main = self.root / "specs/main/_contracts/api.md"
        main.with_name("duplicate.md").write_bytes(main.read_bytes())
        before = self.files()
        result = self.run_cli("validate", "--workspace", ok=False)
        self.assertIn("workspace.duplicate_id", {item["code"] for item in result["diagnostics"]})
        self.assertEqual(self.files(), before)

    def test_doc_label_only_modified_is_noop_and_close_refreshes_labels_without_source_change(self):
        previous, feature, header, element = self.revision()
        path = self.root / "specs/main/_contracts/api.md"
        path.write_text(path.read_text() + f'\nSee [old [label]](doc:{header}).\n')
        target = self.target_export / "_contracts/api.md"
        target.write_bytes(path.read_bytes())
        before = self.files()
        request = self.modification(element, body=f'Открывает сессию.\n\nSee [new label](doc:{header}).')
        result = self.run_cli("delta", "--feature", "revision", "--input", "-", *self.write_args(), payload=[request])
        self.assertEqual(result["data"]["paths"], [])
        self.assertEqual(self.files(), before)
        self.run_cli("transition", "--feature", "revision", "approve-spec", "--confirmed")
        plan = self.run_cli("create", "--feature", "revision", "plan", "--input", "-", payload={
            "label": "Header", "title": "Review", "children": [
                {"label": "TechnicalSolution", "body": "Review labels."},
                {"label": "Tasks", "children": [{"label": "Task", "title": "Review", "body": "Check labels.",
                    "properties": {"Status": {"symbol": "done"}, "Expected": "Valid labels.", "Review": "Check manually."}}]}]})
        task = plan["data"]["ids"][1]
        self.run_cli("transition", "--feature", "revision", "approve-plan", "--confirmed")
        self.run_cli("create", "--feature", "revision", "testrun", "--input", "-", payload={
            "label": "Header", "title": "Review", "children": [{"label": "Check", "title": "Labels", "body": "Checked.",
                "properties": {"Task": {"ref": task}, "Result": {"symbol": "passed"}, "Ran": "2026-11-20"}}]})
        self.run_cli("transition", "--feature", "revision", "complete")
        self.run_cli("transition", "--feature", "revision", "close", "--confirmed",
                     "--target-main-root", str(self.target_export))
        self.assertIn(f'[API](doc:{header})', path.read_text())
        self.assertEqual(self.source(self.objects( element)["data"]["objects"][0]), previous)
        self.assertFalse((self.root / "specs/archive/revision/delta").exists())

    def test_new_spec_plan_and_testrun_share_ref_and_doc_label_updates(self):
        from copy import deepcopy
        previous, (header, element) = self.close_first_feature()
        data = deepcopy(SPEC)
        data["children"][0]["body"] = f'Read [old](doc:{header}). `[literal](doc:bad)`'
        self.run_cli("new", "--feature", "docs", "--route", Route.QUICK, "--input", "-", *self.write_args(), payload=data)
        created = self.run_cli("create", "--feature", "docs", "plan", "--input", "-", *self.write_args(), payload={
            "label": "Header", "title": "Plan", "children": [
                {"label": "TechnicalSolution", "body": f'Read [old](doc:{header}).'},
                {"label": "Tasks", "children": [{"label": "Task", "title": "Review", "body": f'Read [old](doc:{header}).',
                    "properties": {"Status": {"symbol": "done"}, "Expected": "Valid.", "Review": "Check.",
                                   "Implements": {"ref": element, "label": "old"}}}]}]})
        task = created["data"]["ids"][1]
        self.run_cli("create", "--feature", "docs", "testrun", "--input", "-", *self.write_args(), payload={
            "label": "Header", "title": "Report", "children": [{"label": "Check", "title": "Review",
                "body": f'Read [old](doc:{header}).', "properties": {
                    "Task": {"ref": task, "label": "old"}, "Result": {"symbol": "passed"}, "Ran": "today"}}]})

        for name in ("spec", "plan", "testrun"):
            with self.subTest(name=name):
                text = (self.root / f'specs/new/docs/{name}.md').read_text()
                self.assertIn(f'[API](doc:{header})', text)
                self.assertNotIn(f'[old](doc:{header})', text)

        self.assertIn('`[literal](doc:bad)`', (self.root / 'specs/new/docs/spec.md').read_text())
        self.assertIn(f'Implements: [login](ref:{element})', (self.root / 'specs/new/docs/plan.md').read_text())
        self.assertIn(f'Task: [Review](ref:{task})', (self.root / 'specs/new/docs/testrun.md').read_text())


if __name__ == "__main__":
    unittest.main()
