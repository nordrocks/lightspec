"""Контракты сервисов: независимый результат, типы запросов и повторные проверки."""

from __future__ import annotations

from skills.engine3.core.models.common.builtins import ChangeKind, Route, Stage

from copy import deepcopy
import unittest

from skills.engine3 import DocumentValidator, ProcessStateMachine
from skills.engine3.adapters.inputs import change_inputs
from skills.engine3.adapters.output import operation
from skills.engine3.core.models.process import StageEvidence, TransitionRequest, Event
from skills.engine3.core.process import ProcessStageChecker, ProcessStageCheckResult
from skills.engine3.operations import (
    AddDeltaInput, ModifyDeltaInput, MoveDeltaInput, RemoveDeltaInput, OperationError,
    OperationResult, PreparedOperation, FileTransaction, FileSnapshot, FileChange, FileImage,
)
from skills.engine3.tests.test_formats import FormatTestCase
from skills.engine3.tests import test_process as examples


class OutputTests(unittest.TestCase):
    def test_serialization_keeps_result_data_and_previous_responses_unchanged(self):
        transaction = FileTransaction("output", "", FileSnapshot(("data",), {}), (
            FileChange("data/a", None, FileImage(b"hello")),
        ))
        result = OperationResult("output", "prepared", PreparedOperation(transaction), data={"feature": "a"})
        first = operation(result)
        saved = deepcopy(first)
        preview = operation(result, preview=True)

        self.assertEqual(result.data, {"feature": "a"})
        self.assertEqual(first, saved)
        self.assertEqual(first["data"]["changed_files"], 1)
        self.assertNotIn("changes", first["data"])
        self.assertTrue(operation(result, details=True)["data"]["changes"][0]["created"])
        self.assertEqual(preview["data"]["changes"][0]["after"]["text"], "hello")
        preview["data"]["feature"] = "another"
        self.assertEqual(result.data["feature"], "a")


class ChangeInputTests(unittest.TestCase):
    def test_protocol_values_keep_their_external_spelling_in_text(self):
        """Подстановка enum в Markdown не должна добавлять имя класса."""
        for kind in (ChangeKind, Route, Stage, Event):
            for value in kind:
                with self.subTest(kind=kind, value=value.value):
                    self.assertEqual(str(value), value.value)
                    self.assertEqual(f"Value: {value}", "Value: " + value.value)

    def test_json_decodes_to_distinct_command_types_without_changing_wire_shape(self):
        data = {"label": "Header", "title": "API"}
        raw = [
            {"change": ChangeKind.ADDED, "path": "a.md", "format": "contract", "data": data},
            {"change": ChangeKind.MODIFIED, "path": "a.md", "id": examples.H, "data": data},
            {"change": ChangeKind.MOVE, "path": "b.md", "id": examples.H},
            {"change": ChangeKind.REMOVED, "path": "a.md", "id": examples.X},
        ]
        saved = deepcopy(raw)
        commands = change_inputs(raw)

        self.assertEqual([type(item) for item in commands],
                         [AddDeltaInput, ModifyDeltaInput, MoveDeltaInput, RemoveDeltaInput])
        self.assertEqual(raw, saved)
        self.assertFalse(hasattr(commands[0], "identifier"))
        self.assertFalse(hasattr(commands[2], "data"))

    def test_impossible_command_shapes_fail_at_the_boundary(self):
        cases = [
            {"change": ChangeKind.ADDED, "path": "a.md", "format": "contract"},
            {"change": ChangeKind.ADDED, "path": "a.md", "format": "contract", "id": examples.H,
             "data": {"label": "Header"}},
            {"change": ChangeKind.MODIFIED, "path": "a.md", "id": examples.H},
            {"change": ChangeKind.MOVE, "path": "a.md"},
            {"change": ChangeKind.REMOVED, "path": "a.md", "id": examples.H, "data": {"label": "Header"}},
        ]

        for raw in cases:
            with self.subTest(raw=raw), self.assertRaises(OperationError) as caught:
                change_inputs([raw])

            self.assertEqual(caught.exception.code, "author.input")

        with self.assertRaises(OperationError):
            ModifyDeltaInput("a.md", examples.H, None)

        with self.assertRaises(OperationError):
            MoveDeltaInput("a.md", None)


class StageServiceTests(FormatTestCase):
    doc = examples.ProcessTests.doc
    spec = examples.ProcessTests.spec

    def setUp(self):
        super().setUp()
        definitions, _ = self.prototypes()
        self.validator = DocumentValidator(self.compiler.compile(definitions).catalog)

    def test_checker_reuse_does_not_retain_failed_diagnostics_or_context(self):
        checker = ProcessStageChecker(self.validator)
        spec = self.spec()
        failed = checker.check(spec, "plan", StageEvidence(), required={"plan"})
        passed = checker.check(spec, "spec", StageEvidence())

        self.assertFalse(failed.ok)
        self.assertIn("process.plan_required", {item.code for item in failed.diagnostics})
        self.assertIsNone(failed.rule_context)
        self.assertTrue(passed.ok, passed.diagnostics)
        self.assertEqual(passed.diagnostics, ())
        self.assertIsNotNone(passed.rule_context)
        self.assertFalse(failed.ok)

    def test_machine_uses_the_injected_stage_checker(self):
        from skills.engine3.core.models.common import Diagnostic

        class RejectingChecker:
            def check(self, spec, level, evidence, *, required=()):
                return ProcessStageCheckResult(diagnostics=(Diagnostic("test.checker", "Rejected", None),))

        machine = ProcessStateMachine(self.validator, checker=RejectingChecker())
        result = machine.prepare(self.spec(), TransitionRequest(Event.APPROVE_SPEC, True), evidence=StageEvidence())

        self.assertFalse(result.ok)
        self.assertEqual([item.code for item in result.diagnostics], ["test.checker"])
