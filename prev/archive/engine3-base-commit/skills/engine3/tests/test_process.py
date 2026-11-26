"""Сквозные переходы по реальным Registry, покрытия и результаты ручных проверок."""

from dataclasses import replace
import unittest

from skills.engine3 import DocumentValidator, Serializer, StateMachine, WorkspaceBuilder
from skills.engine3.core.models.delta import BaseSnapshot, FeatureHistory
from skills.engine3.core.models.process import (
    Event, Route, Stage, StageEvidence, TransitionRequest,
)
from skills.engine3.core.models.workspace import DocumentInput
from skills.engine3.tests.test_formats import FormatTestCase, PROJECT
from skills.engine3.adapters.inputs import load_profile


F, A, Q, H, X, P, T, R, P2, T2 = (f"{value:016x}" for value in range(101, 111))
SHA = "a" * 40


class ProcessTests(FormatTestCase):
    def setUp(self):
        super().setUp()
        definitions, _ = self.prototypes()
        self.validator = DocumentValidator(self.compiler.compile(definitions).catalog)
        self.machine = StateMachine(self.validator, load_profile(PROJECT / "skills/profiles/sdd.md", self.validator))
        empty = WorkspaceBuilder(self.validator).build([])
        self.assertTrue(empty.ok, empty.diagnostics)
        self.empty_base = BaseSnapshot(empty.workspace.views["main"], SHA)

    def doc(self, path, text):
        return DocumentInput(path, self.document(text))

    def spec(self, stage="DRAFT", route="full", identifier=F, based_on=()):
        parents = ""
        if based_on:
            parents = "Based-on: " + ", ".join(f"[base](ref:{item})" for item in based_on) + "\n"
        return self.doc(f"features/{identifier}/spec.md", f'''# Feature {{type=spec, id="{identifier}"}}
Route: {route}
Status: {stage}
{parents}Base-commit: "{SHA}"

## Контекст

Исправить поведение.

## Границы

Проверить результат.
''')

    def plan(self, *, feature=F, identifier=P, task=T, status="pending", implements=()):
        links = ""
        if implements:
            links = "Implements: " + ", ".join(f"[object](ref:{item})" for item in implements) + "\n"
        return self.doc(f"plans/{identifier}.md", f'''# Plan {{type=plan, id="{identifier}"}}
Spec: [feature](ref:{feature})

## Техническое решение

Использовать существующий обработчик.

## Tasks

### Implementation {{id="{task}"}}
Status: {status}
{links}Expected: "Ожидаемое поведение."
Review: "Проверить вручную."

Настройка обработчика нужна для выполнения изменения.
''')

    def report(self, *, plan=P, task=T, result="passed", duplicate=False, empty=False):
        check = f'''## Manual review
Task: [task](ref:{task})
Result: {result}
Ran: "2026-11-20T12:00:00+01:00"

Проверено вручную, результат соответствует ожиданию.
'''
        return self.doc("testrun.md", f'# Results {{type=testrun, id="{R}"}}\nPlan: [plan](ref:{plan})\n\n'
                        + ("" if empty else check * (2 if duplicate else 1)))

    def contract(self, feature=F, added=False):
        operation = "Change: ADDED\n" if added else ""
        parent = f"Parent: [API](ref:{H})\n" if added else ""
        return self.doc("api.md", f'''# API {{type=contract, id="{H}"}}
{operation}Source: [feature](ref:{feature})

Описание API.

## Login {{id="{X}"}}
{operation}{parent}Source: [feature](ref:{feature})
Type: operation

Вход пользователя.
''')

    def evidence(self, **values):
        return replace(StageEvidence(base=self.empty_base), **values)

    def prepare(self, spec, event, evidence=None, confirmed=True):
        return self.machine.prepare(spec, TransitionRequest(event, confirmed), evidence=evidence)

    def good(self, result, stage):
        self.assertTrue(result.ok, [str(item) for item in result.diagnostics])
        self.assertEqual(result.transition.after, stage)
        self.assertTrue(self.validator.validate(result.transition.spec.tree).ok)
        return result.transition

    def bad(self, result, *codes):
        self.assertFalse(result.ok)
        self.assertIsNone(result.transition)
        self.assertTrue(set(codes) <= {item.code for item in result.diagnostics},
                        [str(item) for item in result.diagnostics])

    def archive(self):
        archived = self.spec("CLOSED", identifier=A)
        main = self.contract(A)
        history = FeatureHistory(archived, (self.contract(A, True),))
        built = WorkspaceBuilder(self.validator).build([archived, main])
        self.assertTrue(built.ok, built.diagnostics)
        return self.evidence(main=(main,), completed=(history,),
                             base=BaseSnapshot(built.workspace.views["main"], SHA))

    def test_full_route_without_delta_and_manual_testrun(self):
        spec = self.spec()
        for event, target in [(Event.APPROVE_SPEC, Stage.SPEC_APPROVED),
                              (Event.APPROVE_PLAN, Stage.PLAN_APPROVED),
                              (Event.COMPLETE, Stage.IMPLEMENTED), (Event.CLOSE, Stage.CLOSED)]:
            with self.subTest(event=event):
                result = self.prepare(spec, event, self.evidence(
                    plan=self.plan(status="done"), testrun=self.report()))
                transition = self.good(result, target)
                self.assertEqual(transition.feature, F)
                self.assertEqual(transition.action, "close" if target == Stage.CLOSED else "update")
                self.assertIn(F, transition.view.objects)
                spec = transition.spec

    def test_quick_skips_spec_approval_and_can_close_without_delta(self):
        spec = self.spec(route="quick")
        self.bad(self.prepare(spec, Event.APPROVE_SPEC), "process.event")
        approved = self.good(self.prepare(spec, Event.APPROVE_PLAN,
            self.evidence(plan=self.plan())), Stage.PLAN_APPROVED)
        implemented = self.good(self.prepare(approved.spec, Event.COMPLETE,
            self.evidence(plan=self.plan(status="done"), testrun=self.report()), confirmed=False), Stage.IMPLEMENTED)
        self.good(self.prepare(implemented.spec, Event.CLOSE,
            self.evidence(plan=self.plan(status="done"), testrun=self.report())), Stage.CLOSED)

    def test_confirmation_is_required_for_each_approval_and_closing(self):
        for route, before, event in [("full", "DRAFT", Event.APPROVE_SPEC),
                ("full", "SPEC_APPROVED", Event.APPROVE_PLAN), ("quick", "DRAFT", Event.APPROVE_PLAN),
                ("full", "IMPLEMENTED", Event.CLOSE)]:
            self.bad(self.prepare(self.spec(before, route), event, confirmed=False), "process.confirmation")
        self.bad(self.prepare(self.spec(), Event.APPROVE_SPEC), "process.evidence")

    def test_illegal_skips_repeats_and_quick_stage_are_rejected(self):
        for before, route, event in [("DRAFT", "full", Event.COMPLETE),
                ("DRAFT", "full", Event.APPROVE_PLAN), ("PLAN_APPROVED", "full", Event.APPROVE_SPEC),
                ("CLOSED", "full", Event.CLOSE), ("SPEC_APPROVED", "quick", Event.REVISE_SPEC)]:
            self.bad(self.prepare(self.spec(before, route), event), "process.event")

    def test_spec_approval_ignores_unneeded_invalid_plan_and_testrun(self):
        invalid = self.doc("broken.md", "## incomplete\n")
        self.good(self.prepare(self.spec(), Event.APPROVE_SPEC,
            self.evidence(plan=invalid, testrun=invalid)), Stage.SPEC_APPROVED)

    def test_plan_stage_does_not_require_or_validate_testrun(self):
        invalid = self.doc("broken.md", "## incomplete\n")
        self.good(self.prepare(self.spec("SPEC_APPROVED"), Event.APPROVE_PLAN,
            self.evidence(plan=self.plan(), testrun=invalid)), Stage.PLAN_APPROVED)

    def test_missing_stage_materials_and_exact_base_fail(self):
        self.bad(self.prepare(self.spec(), Event.APPROVE_SPEC, StageEvidence()), "process.base_required")
        self.bad(self.prepare(self.spec("SPEC_APPROVED"), Event.APPROVE_PLAN, self.evidence()), "process.plan_required")
        self.bad(self.prepare(self.spec("PLAN_APPROVED"), Event.COMPLETE,
            self.evidence(plan=self.plan(status="done"))), "process.testrun_required")

    def test_full_coverage_is_required_for_new_objects_in_projected_view(self):
        evidence = self.evidence(delta=(self.contract(added=True),), plan=self.plan())
        spec = self.spec("SPEC_APPROVED")
        self.bad(self.prepare(spec, Event.APPROVE_PLAN, evidence), "profile.coverage")
        transition = self.good(self.prepare(spec, Event.APPROVE_PLAN,
            replace(evidence, plan=self.plan(implements=(X,)))), Stage.PLAN_APPROVED)
        self.assertIn(X, transition.view.objects)
        self.assertEqual(transition.view.objects[X].source, F)
        self.assertEqual(len(transition.batch.records), 2)

    def test_quick_does_not_introduce_full_route_coverage(self):
        self.good(self.prepare(self.spec(route="quick"), Event.APPROVE_PLAN,
            self.evidence(delta=(self.contract(added=True),), plan=self.plan())), Stage.PLAN_APPROVED)

    def test_technical_task_without_implements_remains_valid(self):
        self.good(self.prepare(self.spec("SPEC_APPROVED"), Event.APPROVE_PLAN,
            self.evidence(plan=self.plan())), Stage.PLAN_APPROVED)

    def test_foreign_plan_spec_and_wrong_document_type_fail(self):
        evidence = self.archive()
        self.bad(self.prepare(self.spec("SPEC_APPROVED", based_on=(A,)), Event.APPROVE_PLAN,
            replace(evidence, plan=self.plan(feature=A))), "workspace.reference_context")
        self.bad(self.prepare(self.spec("SPEC_APPROVED"), Event.APPROVE_PLAN,
            self.evidence(plan=self.spec(identifier=A))), "process.document_type")

    def test_task_must_be_done_and_have_exactly_one_passed_check(self):
        for plan, report, code in [(self.plan(), self.report(), "profile.equals"),
                (self.plan(status="done"), self.report(empty=True), "profile.coverage"),
                (self.plan(status="done"), self.report(result="failed"), "profile.equals"),
                (self.plan(status="done"), self.report(duplicate=True), "profile.coverage")]:
            with self.subTest(code=code):
                self.bad(self.prepare(self.spec("PLAN_APPROVED"), Event.COMPLETE,
                    self.evidence(plan=plan, testrun=report)), code)

    def test_checks_cannot_be_borrowed_from_another_plan(self):
        other = self.plan(identifier=P2, task=T2, status="done")
        evidence = self.evidence(main=(other,), plan=self.plan(status="done"), testrun=self.report(task=T2))
        self.bad(self.prepare(self.spec("PLAN_APPROVED"), Event.COMPLETE, evidence),
                 "workspace.reference_context")
        self.bad(self.prepare(self.spec("PLAN_APPROVED"), Event.COMPLETE,
            replace(evidence, testrun=self.report(plan=P2))), "workspace.reference_context")

    def test_closing_repeats_checks_and_does_not_trust_implemented_status(self):
        self.bad(self.prepare(self.spec("IMPLEMENTED"), Event.CLOSE,
            self.evidence(plan=self.plan(status="done"), testrun=self.report(result="failed"))), "profile.equals")

    def test_history_must_match_main_and_only_closed_features_enter_archive(self):
        evidence = self.archive()
        spec = self.spec(based_on=(A,))
        self.good(self.prepare(spec, Event.APPROVE_SPEC, evidence), Stage.SPEC_APPROVED)
        changed = self.doc("api.md", Serializer().document(evidence.main[0].tree).replace("Вход пользователя.", "Ручная правка."))
        self.bad(self.prepare(spec, Event.APPROVE_SPEC, replace(evidence, main=(changed,))), "history.main_version")
        unclosed = replace(evidence.completed[0], spec=self.spec(identifier=A))
        self.bad(self.prepare(spec, Event.APPROVE_SPEC, replace(evidence, completed=(unclosed,))), "process.archive_status")

    def test_context_must_include_quick_without_delta_and_full_sha_must_match(self):
        archived = self.spec("CLOSED", "quick", identifier=Q)
        evidence = self.evidence(completed=(FeatureHistory(archived),))
        self.bad(self.prepare(self.spec(), Event.APPROVE_SPEC, evidence), "process.stale_base")
        self.good(self.prepare(self.spec(based_on=(Q,)), Event.APPROVE_SPEC, evidence), Stage.SPEC_APPROVED)
        self.bad(self.prepare(self.spec(), Event.APPROVE_SPEC,
            self.evidence(base=replace(self.empty_base, commit="b" * 40))), "delta.base_commit")

    def test_removed_element_is_a_valid_coverage_target(self):
        evidence = self.archive()
        removed = self.doc("api.md", f'''# API {{type=contract, id="{H}"}}
Change: REMOVED
Previous: [base](ref:{A})
''')
        spec = self.spec("SPEC_APPROVED", based_on=(A,))
        evidence = replace(evidence, delta=(removed,), plan=self.plan(implements=(X,)))
        transition = self.good(self.prepare(spec, Event.APPROVE_PLAN, evidence), Stage.PLAN_APPROVED)
        self.assertIn(X, transition.view.removed)
        self.assertTrue(any(rel.target_removed for rel in transition.view.relations))
        self.bad(self.prepare(spec, Event.APPROVE_PLAN, replace(evidence, plan=self.plan())), "profile.coverage")

    def test_delta_conflict_blocks_forward_transition_but_not_return(self):
        evidence = self.archive()
        conflict = self.doc("api.md", f'''## Login {{id="{X}"}}
Change: MODIFIED
Parent: [API](ref:{H})
Previous: [wrong](ref:{F})
Source: [feature](ref:{F})
Type: operation

Другая версия.
''')
        evidence = replace(evidence, delta=(conflict,))
        self.bad(self.prepare(self.spec(based_on=(A,)), Event.APPROVE_SPEC, evidence), "delta.previous")
        self.good(self.prepare(self.spec("PLAN_APPROVED", based_on=(A,)), Event.REVISE_SPEC, evidence), Stage.DRAFT)

    def test_returns_keep_only_the_appropriate_approval(self):
        for route, event, target in [("full", Event.REVISE_SPEC, Stage.DRAFT),
                ("full", Event.REVISE_PLAN, Stage.SPEC_APPROVED),
                ("quick", Event.REVISE_PLAN, Stage.DRAFT),
                ("full", Event.REVISE_IMPLEMENTATION, Stage.PLAN_APPROVED)]:
            self.good(self.prepare(self.spec("IMPLEMENTED", route), event, confirmed=False), target)
        self.good(self.prepare(self.spec("SPEC_APPROVED"), Event.REVISE_PLAN), Stage.SPEC_APPROVED)
        self.good(self.prepare(self.spec(), Event.REVISE_IMPLEMENTATION), Stage.DRAFT)

    def test_expand_preserves_identity_and_work_but_resets_approval(self):
        for stage in ("DRAFT", "PLAN_APPROVED", "IMPLEMENTED"):
            spec = self.spec(stage, "quick", based_on=(A,))
            transition = self.good(self.prepare(spec, Event.EXPAND), Stage.DRAFT)
            self.assertEqual(transition.route, Route.FULL)
            self.assertEqual(transition.feature, F)
            self.assertEqual(transition.spec.path, spec.path)
            self.assertIn(f"ref:{A}", Serializer().document(transition.spec.tree))
        self.bad(self.prepare(self.spec("CLOSED", "quick"), Event.EXPAND), "process.event")
        self.bad(self.prepare(self.spec(), Event.EXPAND), "process.event")

    def test_return_request_is_chosen_by_caller_without_pr_policy(self):
        for route, event, target in [("full", Event.REVISE_PLAN, Stage.SPEC_APPROVED),
                ("quick", Event.REVISE_PLAN, Stage.DRAFT), ("full", Event.REVISE_SPEC, Stage.DRAFT),
                ("quick", Event.REVISE_IMPLEMENTATION, Stage.PLAN_APPROVED)]:
            transition = self.good(self.prepare(self.spec("CLOSED", route), event), target)
            self.assertEqual(transition.action, "reopen")

    def test_preparation_and_failed_checks_preserve_input_and_positions(self):
        spec = self.spec("SPEC_APPROVED")
        plan = self.plan()
        before = Serializer().document(spec.tree), Serializer().document(plan.tree)
        transition = self.good(self.prepare(spec, Event.APPROVE_PLAN,
            self.evidence(plan=plan)), Stage.PLAN_APPROVED)
        self.assertIsNot(transition.spec.tree, spec.tree)
        self.assertIs(transition.spec.tree.source, spec.tree.source)
        self.assertEqual(before, (Serializer().document(spec.tree), Serializer().document(plan.tree)))
        self.bad(self.prepare(spec, Event.APPROVE_PLAN,
            self.evidence(delta=(self.contract(added=True),), plan=plan)), "profile.coverage")
        self.assertEqual(before, (Serializer().document(spec.tree), Serializer().document(plan.tree)))

    def test_full_delta_cycle_checks_future_archive_at_close(self):
        evidence = self.evidence(delta=(self.contract(added=True),),
            plan=self.plan(status="done", implements=(X,)), testrun=self.report())
        spec = self.spec()
        for event, stage in [(Event.APPROVE_SPEC, Stage.SPEC_APPROVED),
                (Event.APPROVE_PLAN, Stage.PLAN_APPROVED), (Event.COMPLETE, Stage.IMPLEMENTED),
                (Event.CLOSE, Stage.CLOSED)]:
            transition = self.good(self.prepare(spec, event, evidence), stage)
            spec = transition.spec
        self.assertEqual(transition.view.objects[X].source, F)
        self.assertEqual(transition.batch.records[1].change, "ADDED")

    def test_modified_element_needs_coverage_but_parent_move_keeps_child_version(self):
        evidence = self.archive()
        for change, path in [("MODIFIED", "api.md"), ("MOVE", "moved.md")]:
            if change == "MODIFIED":
                delta = self.doc(path, f'''## Login {{id="{X}"}}
Change: MODIFIED
Parent: [API](ref:{H})
Previous: [base](ref:{A})
Source: [feature](ref:{F})
Type: operation

Изменённое описание.
''')
                documents = (delta,)
            else:
                # Перенос Header сам по себе не меняет собственную версию
                # потомка. Явный перенос Element требует своей Task.
                delta = self.doc(path, f'''# API {{type=contract, id="{H}"}}
Change: MOVE
Previous: [base](ref:{A})
Source: [feature](ref:{F})
''')
                moved = self.good(self.prepare(self.spec("SPEC_APPROVED", based_on=(A,)),
                    Event.APPROVE_PLAN, replace(evidence, delta=(delta,), plan=self.plan())), Stage.PLAN_APPROVED)
                self.assertEqual(moved.view.objects[X].source, A)
                continue
            package = replace(evidence, delta=documents, plan=self.plan())
            spec = self.spec("SPEC_APPROVED", based_on=(A,))
            self.bad(self.prepare(spec, Event.APPROVE_PLAN, package), "profile.coverage")
            self.good(self.prepare(spec, Event.APPROVE_PLAN,
                replace(package, plan=self.plan(implements=(X,)))), Stage.PLAN_APPROVED)

    def test_cascade_requires_coverage_for_each_eligible_removed_target(self):
        # Расширяем лишь тестовую схему. Согласованный прототип plan в repo
        # сохраняет прежние ограничения целей Implements.
        definitions, _ = self.prototypes()
        definitions = [self.schema(Serializer().schema(tree).replace(
            "ref(requirements.Requirement, contract.Element)",
            "ref(requirements.Requirement, contract.Element, contract.Header)")) for tree in definitions]
        self.validator = DocumentValidator(self.compiler.compile(definitions).catalog)
        self.machine = StateMachine(self.validator, load_profile(PROJECT / "skills/profiles/sdd.md", self.validator))
        evidence = self.archive()
        delta = self.doc("api.md", f'''# API {{type=contract, id="{H}"}}
Change: REMOVED
Previous: [base](ref:{A})
''')
        self.bad(self.prepare(self.spec("SPEC_APPROVED", based_on=(A,)), Event.APPROVE_PLAN,
            replace(evidence, delta=(delta,), plan=self.plan(implements=(H,)))), "profile.coverage")
        self.good(self.prepare(self.spec("SPEC_APPROVED", based_on=(A,)), Event.APPROVE_PLAN,
            replace(evidence, delta=(delta,), plan=self.plan(implements=(H, X)))), Stage.PLAN_APPROVED)

    def test_every_task_needs_its_own_check_even_if_one_task_passed(self):
        plan = self.plan(status="done")
        second = Serializer().document(self.plan(task=T2, status="done").tree)
        plan = self.doc(plan.path, Serializer().document(plan.tree) + second[second.index("### Implementation"):])
        evidence = self.evidence(plan=plan, testrun=self.report())
        self.bad(self.prepare(self.spec("PLAN_APPROVED"), Event.COMPLETE, evidence), "profile.coverage")
        more = Serializer().document(self.report(task=T2).tree)
        report = self.doc("testrun.md", Serializer().document(evidence.testrun.tree) + more[more.index("## Manual review"):])
        self.good(self.prepare(self.spec("PLAN_APPROVED"), Event.COMPLETE,
            replace(evidence, testrun=report)), Stage.IMPLEMENTED)

    def test_explicit_element_move_requires_coverage(self):
        archived = self.spec("CLOSED", identifier=A)
        main_text = Serializer().document(self.contract(A).tree)
        extra = main_text[main_text.index("## Login"):].replace(X, T2)
        main = self.doc("api.md", main_text + extra)
        initial = Serializer().document(self.contract(A, True).tree)
        extra = initial[initial.index("## Login"):].replace(X, T2)
        history = FeatureHistory(archived, (self.doc("api.md", initial + extra),))
        built = WorkspaceBuilder(self.validator).build([archived, main])
        self.assertTrue(built.ok, built.diagnostics)
        delta = self.doc("new-api.md", f'''# New API {{type=contract, id="{P2}"}}
Change: ADDED
Source: [feature](ref:{F})

Новый контракт.

## Login {{id="{X}"}}
Change: MOVE
Parent: [API](ref:{P2})
Previous: [base](ref:{A})
Source: [feature](ref:{F})
''')
        evidence = self.evidence(main=(main,), completed=(history,), delta=(delta,), plan=self.plan(),
            base=BaseSnapshot(built.workspace.views["main"], SHA))
        spec = self.spec("SPEC_APPROVED", based_on=(A,))
        self.bad(self.prepare(spec, Event.APPROVE_PLAN, evidence), "profile.coverage")
        moved = self.good(self.prepare(spec, Event.APPROVE_PLAN,
            replace(evidence, plan=self.plan(implements=(X,)))), Stage.PLAN_APPROVED)
        self.assertEqual(moved.view.objects[X].parent_id, P2)

    def test_requirement_changes_need_coverage_too(self):
        delta = self.doc("requirements.md", f'''# Requirements {{type=requirements, id="{H}"}}
Change: ADDED
Source: [feature](ref:{F})

## Login {{id="{X}"}}
Change: ADDED
Parent: [requirements](ref:{H})
Source: [feature](ref:{F})

Вход требует второго фактора.
''')
        # Тестовый Registry requirements из этапа схем дополняется Source.
        definitions, _ = self.prototypes()
        definitions = [self.schema(Serializer().schema(tree).replace(
            "label=Header, identifiable, count=1, body=none}",
            "label=Header, identifiable, count=1, body=none}\nSource: ref(spec) {count=1}").replace(
            "label=Requirement, identifiable, count=1..*, body=required}",
            "label=Requirement, identifiable, count=1..*, body=required}\nSource: ref(spec) {count=1}"))
            if tree.header.items[0].value.text == "requirements" else tree for tree in definitions]
        self.validator = DocumentValidator(self.compiler.compile(definitions).catalog)
        self.machine = StateMachine(self.validator, load_profile(PROJECT / "skills/profiles/sdd.md", self.validator))
        evidence = self.evidence(delta=(delta,), plan=self.plan())
        spec = self.spec("SPEC_APPROVED")
        self.bad(self.prepare(spec, Event.APPROVE_PLAN, evidence), "profile.coverage")
        self.good(self.prepare(spec, Event.APPROVE_PLAN,
            replace(evidence, plan=self.plan(implements=(X,)))), Stage.PLAN_APPROVED)


if __name__ == "__main__":
    unittest.main()
