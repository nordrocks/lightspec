"""Реальный компилятор/исполнитель: произвольные Registry, AST и границы фичи."""

from dataclasses import replace
import json
import unittest

from skills.engine3 import DocumentValidator, Serializer, ProcessStateMachine, WorkspaceBuilder
from skills.engine3.adapters.inputs import load_catalog, load_profile
from skills.engine3.core.formats.controls import process_controls
from skills.engine3.core.models.common import Source
from skills.engine3.core.models.common.builtins import ENGINE_TYPES, ChangeKind, Stage, Route
from skills.engine3.core.models.delta import DeltaBatch
from skills.engine3.core.models.process import Event, TransitionRequest
from skills.engine3.core.models.workspace import DocumentInput
from skills.engine3.core.models.syntax import DocumentSyntax
from skills.engine3.core.profiles import ProfileCompiler, ProfileLoader, ProfileEvaluator, RuleContext
from skills.engine3.tests.test_formats import FormatTestCase, PROJECT
from skills.engine3.tests import test_process as process_examples
from skills.engine3.tests.test_process import A, F, H, X, P, T, R

TARGETS = '''{type=inventory}
kind: enum(active, retired)
# <text> {label=Collection, identifiable, count=1, body=none}
Mode: kind {count=0..1}
## <text> {label=Entry, identifiable, count=0..*, body=required}
State: kind {count=0..1}
### Detail {label=Detail, count=0..1, body=required}
'''
SOURCES = '''{type=audits}
# <text> {label=Report, identifiable, count=1, body=none}
## <text> {label=Observation, count=0..*, body=none}
Links: list(ref(inventory.Entry)) {count=0..1}
Note: text {count=0..1}
'''
IDS = [f'{value:016x}' for value in range(301, 311)]


class ProfileTests(FormatTestCase):
    def setUp(self):
        super().setUp()
        self.catalog_ = self.catalog(TARGETS, SOURCES)
        self.validator = DocumentValidator(self.catalog_)
        self.compiler_ = ProfileCompiler(self.catalog_)

    def profile(self, guard):
        result = self.compiler_.compile({'version': 1, 'guards': [dict(before=['complete'], **guard)]})
        self.assertTrue(result.ok, result.diagnostics)

        return result.profile

    def context(self, *, entries=2, links=(), duplicate_atoms=False, mode='active', state='active', note=None):
        target = f'# Inventory {{type=inventory, id="{IDS[0]}"}}\n'

        if mode is not None:
            target += f'Mode: {mode}\n'

        for index in range(entries):
            target += f'\n## Item {index} {{id="{IDS[index + 1]}"}}\n'

            if state is not None:
                target += f'State: {state}\n'

            target += '\nEntry body.\n\n### Detail\n\nOwn detail.\n'

        source = f'# Audit {{type=audits, id="{IDS[-1]}"}}\n'

        for index, targets in enumerate(links):
            source += f'\n## Observation {index}\n'
            values = [f'[item](ref:{IDS[target + 1]})' for target in targets]

            if duplicate_atoms and values:
                values.append(values[0])

            if values:
                source += 'Links: ' + ', '.join(values) + '\n'

            if note is not None:
                source += 'Note: ' + json.dumps(note) + '\n'

        docs = [DocumentInput('inventory.md', self.document(target)), DocumentInput('audit.md', self.document(source))]
        built = WorkspaceBuilder(self.validator).build(docs)
        self.assertTrue(built.ok, built.diagnostics)

        return RuleContext.feature(built.workspace.views['main'], docs)

    def evaluate(self, guard, context, event='complete'):
        return ProfileEvaluator().evaluate(self.profile(guard), event, context)

    def test_count_uses_real_non_id_parts_and_general_cardinalities(self):
        context = self.context(links=((0,), (1,)))

        for value in ('2', '2..2', '1..3', '2..*', '0..*'):
            self.assertEqual(self.evaluate({'count': {'audits.Observation': value}}, context), [])

        self.assertEqual(self.evaluate({'count': {'inventory.Detail': '2'}}, context), [])
        self.assertEqual(self.evaluate({'count': {'inventory.Detail': '0'}}, context)[0].code, 'profile.count')
        self.assertEqual(self.evaluate({'count': {'audits.Observation': '0'}}, self.context()), [])

    def test_equals_infers_enum_and_text_and_rejects_absent_property(self):
        context = self.context(links=((0,),), note='reviewed')
        self.assertEqual(self.evaluate({'equals': {'audits.Observation.Note': 'reviewed', 'inventory.Entry.State': 'active'}}, context), [])
        missing = self.evaluate({'equals': {'inventory.Entry.State': 'active'}}, self.context(state=None))
        self.assertEqual(len(missing), 2)
        self.assertTrue(all(item.code == 'profile.equals' for item in missing))
        self.assertEqual(self.evaluate({'equals': {'inventory.Entry.State': 'active'}}, self.context(entries=0)), [])

    def test_when_uses_unique_typed_owner_and_absent_optional_is_false(self):
        guard = {'when': {'inventory.Collection.Mode': 'active'}, 'count': {'inventory.Entry': '0'}}
        self.assertEqual(self.evaluate(guard, self.context(mode='retired')), [])
        self.assertEqual(self.evaluate(guard, self.context(mode=None)), [])
        self.assertEqual(self.evaluate(guard, self.context())[0].code, 'profile.count')
        self.assertEqual(self.evaluate(guard, self.context(), 'approve-plan'), [])

    def test_coverage_counts_source_parts_without_ids_instead_of_document_owners(self):
        self.assertEqual(self.evaluate({'coverage': {'audits.Observation.Links': '1'}},
            self.context(links=((0,), (1,)))), [])
        duplicate = self.evaluate({'coverage': {'audits.Observation.Links': '1'}},
            self.context(links=((0,), (0,), (1,))))
        self.assertEqual(len(duplicate), 1)
        self.assertIn('got 2', duplicate[0].message)
        missing = self.evaluate({'coverage': {'audits.Observation.Links': '1'}}, self.context(links=((0,),)))
        self.assertEqual(len(missing), 1)
        self.assertIn('got 0', missing[0].message)
        self.assertEqual(self.evaluate({'coverage': {'audits.Observation.Links': '1'}}, self.context(entries=0)), [])

    def test_coverage_deduplicates_reference_atoms_per_source_part(self):
        # Валидатор запрещает повтор одного ref в list; исполнитель также считает
        # владельцев.
        context = self.context(entries=1, links=((0,),))
        duplicate = replace(context, relations=context.relations * 2)
        self.assertEqual(self.evaluate({'coverage': {'audits.Observation.Links': '1'}}, duplicate), [])

    def test_all_operations_share_feature_slice_and_non_id_own_parts(self):
        context = self.context(links=((0,), (1,)))
        # Выбираем только одну независимую Entry и принадлежащую ей Detail.
        docs = [DocumentInput('inventory.md', self.document(
            f'# Inventory {{type=inventory, id="{IDS[0]}"}}\n\n'
            f'## Item {{id="{IDS[1]}"}}\nState: active\n\nEntry.\n\n### Detail\n\nOwn.\n\n'
            f'## Untouched {{id="{IDS[2]}"}}\nState: retired\n\nUntouched.\n'))]
        built = WorkspaceBuilder(self.validator).build(docs)
        built.workspace.views['main'].objects[IDS[1]].change = ChangeKind.MODIFIED
        sliced = RuleContext.feature(built.workspace.views['main'], ())
        self.assertEqual([part.schema.label for part in sliced.parts], ['Entry', 'Detail'])
        self.assertEqual(self.evaluate({'equals': {'inventory.Entry.State': 'active'}, 'count': {'inventory.Detail': '1'}}, sliced), [])

    def test_union_reference_targets_and_whole_document_targets_are_inferred(self):
        self.catalog_ = self.catalog(TARGETS, SOURCES.replace('ref(inventory.Entry)', 'ref(inventory.Entry, inventory)'))
        self.validator = DocumentValidator(self.catalog_)
        self.compiler_ = ProfileCompiler(self.catalog_)
        context = self.context(links=((-1, 0, 1),))
        self.assertEqual(self.evaluate({'coverage': {'audits.Observation.Links': '1'}}, context), [])
        missing = self.evaluate({'coverage': {'audits.Observation.Links': '1'}}, self.context(links=((0, 1),)))
        self.assertEqual(len(missing), 1)
        self.assertIn(IDS[0], missing[0].message)

    def test_removed_objects_keep_own_parts_and_reference_sources(self):
        context = self.context(entries=1, links=((0,),))
        docs = []

        for path, kind in [('inventory.md', 'inventory'), ('audit.md', 'audits')]:
            root = next(item.part for item in context.parts if item.format == kind and item.part.level == 1)
            docs.append(DocumentInput(path, DocumentSyntax(parts=[root])))

        original = WorkspaceBuilder(self.validator).build(docs).workspace.views['main']
        built = WorkspaceBuilder(self.validator).build([], previous={"main": original},
            changes={"main": {identifier: ChangeKind.REMOVED for identifier in original.objects}})
        self.assertTrue(built.ok, built.diagnostics)
        sliced = RuleContext.feature(built.workspace.views["main"], ())
        self.assertEqual(self.evaluate({'count': {'inventory.Entry': '1', 'inventory.Detail': '1', 'audits.Observation': '1'},
                                      'coverage': {'audits.Observation.Links': '1'}}, sliced), [])

    def test_rejects_invalid_shapes_selectors_types_and_counts(self):
        invalid = [None, {}, {'version': True, 'guards': []}, {'version': 2, 'guards': []},
                   {'version': 1, 'guards': [], 'process': {}}, {'version': 1, 'guards': {}}]
        guards = [
            {'before': []}, {'before': ['revise-plan'], 'count': {'inventory.Entry': '0'}},
            {'before': ['complete', 'complete'], 'count': {'inventory.Entry': '0'}},
            {'before': ['complete'], 'count': {}}, {'before': ['complete'], 'unknown': {}},
            {'before': ['complete'], 'count': {'inventory.Absent': '0'}},
            {'before': ['complete'], 'count': {'absent.Entry': '0'}},
            {'before': ['complete'], 'count': {'inventory.Entry.State': '0'}},
            {'before': ['complete'], 'equals': {'inventory.Entry.State': 'done'}},
            {'before': ['complete'], 'equals': {'inventory.Entry.Missing': 'active'}},
            {'before': ['complete'], 'equals': {'audits.Observation.Links': 'value'}},
            {'before': ['complete'], 'coverage': {'inventory.Entry.State': '1'}},
            {'before': ['complete'], 'when': {'inventory.Entry.State': 'active'}, 'count': {'inventory.Entry': '0'}}]

        for value in (0, True, '*', '-1', '01', ' 1', '1 ', '2..1', '0..01', '1.5', '1..', '1..* '):
            guards.append({'before': ['complete'], 'count': {'inventory.Entry': value}})
            guards.append({'before': ['complete'], 'coverage': {'audits.Observation.Links': value}})

        invalid += [{'version': 1, 'guards': [guard]} for guard in guards]

        for data in invalid:
            with self.subTest(data=data):
                result = self.compiler_.compile(data)
                self.assertFalse(result.ok)
                self.assertEqual(result.diagnostics[0].code, 'profile.schema')

    def test_json_markdown_loader_rejects_duplicates_and_extra_blocks(self):
        loader = ProfileLoader(self.catalog_)

        for raw in ('{"version":1,"guards":[],"version":1}',
                    '{"version":1,"guards":[{"before":["complete"],"count":{"inventory.Entry":"0","inventory.Entry":"1"}}]}',
                    '# Profile\n\n```json\n{}\n```\n\n```json\n{}\n```\n',
                    '# Profile\n\nNo JSON.\n'):
            with self.subTest(raw=raw):
                self.assertFalse(loader.parse(Source('profile.md', raw)).ok)

        self.assertTrue(loader.parse(Source('profile.json', '{"version":1,"guards":[]}')).ok)
        self.assertTrue(loader.parse(Source('profile.md', '# Profile\n\n```json\n{"version":1,"guards":[]}\n```\n')).ok)

    def test_common_builtins_resolve_in_any_format_and_cannot_be_redefined(self):
        raw = TARGETS.replace('Mode: kind', 'Mode: engine.route')
        catalog = self.catalog(raw)
        prop = catalog.schemas['inventory'].root.properties[0]
        self.assertEqual(prop.value_type.members, tuple(item.value for item in Route))

        for name, kind in ENGINE_TYPES.items():
            raw = TARGETS.replace('Mode: kind', 'Mode: engine.' + name)
            self.assertEqual(self.catalog(raw).schemas['inventory'].root.properties[0].value_type.members,
                             tuple(item.value for item in kind))

        result = self.compiler.compile([self.schema(TARGETS.replace('type=inventory', 'type=engine'))])
        self.assertFalse(result.ok)
        self.assertEqual(result.diagnostics[0].code, 'schema.builtin_redefinition')

    def test_arbitrary_material_resolves_a_marked_target_without_registry_permissions(self):
        context = self.context(entries=1, links=((0,),))
        inventory_root = next(item.part for item in context.parts if item.format == 'inventory' and item.part.level == 1)
        audit_root = next(item.part for item in context.parts if item.format == 'audits' and item.part.level == 1)
        documents = [DocumentInput('inventory.md', DocumentSyntax(parts=[inventory_root])),
                     DocumentInput('audit.md', DocumentSyntax(parts=[audit_root]))]
        initial = WorkspaceBuilder(self.validator).build(documents).workspace.views['main']
        projected = [replace(documents[0], tree=DocumentSyntax(parts=[replace(inventory_root, children=[])])), documents[1]]
        built = WorkspaceBuilder(self.validator).build(projected, previous={'main': initial},
                    changes={'main': {IDS[1]: ChangeKind.REMOVED}}, current={'audits': IDS[-1]})
        self.assertTrue(built.ok, [str(item) for item in built.diagnostics])
        view = built.workspace.views['main']
        relation = next(item for item in view.relations if item.property.name.text == 'Links')
        self.assertIs(relation.target, view.objects[IDS[1]])
        self.assertTrue(relation.target_removed)
        sliced = RuleContext.feature(view, [documents[1]])
        self.assertEqual(self.evaluate({'coverage': {'audits.Observation.Links': '1'}}, sliced), [])

    def test_scope_annotation_is_rejected_as_unknown_registry_metadata(self):
        raw = SOURCES.replace('Links: list(ref(inventory.Entry)) {count=0..1}',
                              'Links: list(ref(inventory.Entry)) {count=0..1, scope=delta}')
        result = self.compiler.compile([self.schema(TARGETS), self.schema(raw)])
        self.assertFalse(result.ok)
        self.assertIn('schema.unknown_annotation', {item.code for item in result.diagnostics})


class ProfileProcessTests(unittest.TestCase):
    def setUp(self):
        self.example = process_examples.ProcessTests()
        self.example.setUp()
        self.validator = self.example.validator

    def test_questions_gate_each_forward_event_and_returns_have_no_forward_guards(self):
        example = self.example
        spec = example.spec()
        text = Serializer().document(spec.tree) + '\n## Открытые вопросы\n\nКак это сделать?\n'
        spec = example.doc(spec.path, text)
        result = example.prepare(spec, Event.APPROVE_SPEC, example.evidence())
        self.assertEqual([item.code for item in result.diagnostics], ['profile.count'])
        self.assertTrue(example.prepare(spec, Event.REVISE_SPEC).ok)
        plan = example.plan()
        plan = example.doc(plan.path, Serializer().document(plan.tree) + '\n## Открытые вопросы\n\nКак проверить?\n')
        result = example.prepare(example.spec(Stage.SPEC_APPROVED), Event.APPROVE_PLAN, example.evidence(plan=plan))
        self.assertEqual([item.code for item in result.diagnostics], ['profile.count'])

    def test_renamed_stage_route_task_and_check_properties_work(self):
        example = self.example
        definitions, _ = example.prototypes()
        definitions = [example.schema(Serializer().schema(tree).replace('Status:', 'State:').replace('Route:', 'Path:')
            .replace('Task:', 'Work:').replace('Result:', 'Outcome:')) for tree in definitions]
        validator = DocumentValidator(example.compiler.compile(definitions).catalog)
        raw = (PROJECT / 'skills/profiles/default.md').read_text().replace('.Status"', '.State"').replace('.Route"', '.Path"')
        raw = raw.replace('.Task"', '.Work"').replace('.Result"', '.Outcome"')
        profile = ProfileLoader(validator.catalog).parse(Source('profile', raw))
        self.assertTrue(profile.ok, profile.diagnostics)
        machine = ProcessStateMachine(validator, profile.profile)

        def rename(doc):
            return example.doc(doc.path, Serializer().document(doc.tree).replace('Status:', 'State:').replace('Route:', 'Path:')
                               .replace('Task:', 'Work:').replace('Result:', 'Outcome:'))

        spec = rename(example.spec(Stage.PLAN_APPROVED))
        result = machine.prepare(spec, TransitionRequest(Event.COMPLETE), evidence=example.evidence(
            plan=rename(example.plan(status='done')), testrun=rename(example.report())))
        self.assertTrue(result.ok, result.diagnostics)
        self.assertIn('State: IMPLEMENTED', Serializer().document(result.transition.spec.tree))

    def test_missing_ambiguous_optional_controls_are_schema_errors_before_transition(self):
        example = self.example
        definitions, _ = example.prototypes()

        for replacement in ('Status: text {count=1}', 'Status: engine.stage {count=0..1}',
                            'Status: engine.stage {count=1}\nOther: engine.stage {count=1}'):
            schemas = [example.schema(Serializer().schema(tree).replace('Status: engine.stage {count=1}', replacement)) for tree in definitions]
            validator = DocumentValidator(example.compiler.compile(schemas).catalog)
            result = ProcessStateMachine(validator).prepare(example.spec(), TransitionRequest(Event.REVISE_SPEC))
            self.assertFalse(result.ok)
            self.assertEqual(result.diagnostics[0].code, 'schema.controls')

    def test_profile_from_another_catalog_is_rejected_instead_of_empty_selections(self):
        example = self.example
        definitions, _ = example.prototypes()
        other = DocumentValidator(example.compiler.compile(definitions).catalog)
        machine = ProcessStateMachine(other, example.machine.profile)
        result = machine.prepare(example.spec(), TransitionRequest(Event.APPROVE_SPEC, True), evidence=example.evidence())
        self.assertFalse(result.ok)
        self.assertEqual(result.diagnostics[0].code, 'profile.catalog')

    def test_missing_material_referenced_by_guard_cannot_pass_vacuously(self):
        example = self.example
        compiled = ProfileCompiler(self.validator.catalog).compile({'version': 1, 'guards': [
            {'before': ['approve-spec'], 'equals': {'plan.Task.Status': 'done'}}]})
        machine = ProcessStateMachine(self.validator, compiled.profile)
        result = machine.prepare(example.spec(), TransitionRequest(Event.APPROVE_SPEC, True), evidence=example.evidence())
        self.assertFalse(result.ok)
        self.assertEqual(result.diagnostics[0].code, 'process.plan_required')

    def test_unchanged_main_does_not_become_coverage_target(self):
        example = self.example
        evidence = example.archive()
        result = example.prepare(example.spec(Stage.SPEC_APPROVED), Event.APPROVE_PLAN,
                                 replace(evidence, plan=example.plan()))
        self.assertTrue(result.ok, result.diagnostics)

    def test_minimal_registry_profile_supports_full_and_quick(self):
        validator = load_catalog(PROJECT / 'examples/minimal-sdd/formats')
        profile = load_profile(PROJECT / 'examples/minimal-sdd/profile.md', validator)
        machine = ProcessStateMachine(validator, profile)
        example = self.example

        for route in (Route.FULL, Route.QUICK):
            spec = example.spec(route=route)
            events = [Event.APPROVE_PLAN, Event.COMPLETE, Event.CLOSE]

            if route == Route.FULL:
                events.insert(0, Event.APPROVE_SPEC)

            for event in events:
                result = machine.prepare(spec, TransitionRequest(event, True), evidence=example.evidence(
                    plan=example.plan(status='done'), testrun=example.report()))
                self.assertTrue(result.ok, result.diagnostics)
                spec = result.transition.spec

            self.assertEqual(result.transition.after, Stage.CLOSED)
