"""Контракты Registry, применение к текущему main и независимость от истории контекста."""

from skills.engine3.core.models.common.builtins import CHANGE_PROPERTY, PARENT_PROPERTY, PREVIOUS_PROPERTY, Stage

from dataclasses import replace
import unittest

from skills.engine3 import DocumentValidator, Serializer, ProcessStateMachine
from skills.engine3.core.formats.controls import delta_eligible, process_controls
from skills.engine3.core.models.formats import SchemaCatalog
from skills.engine3.core.models.process import Event, TransitionRequest
from skills.engine3.tests.test_formats import FormatTestCase, PROJECT
from skills.engine3.tests import test_process as examples


class SddContractTests(FormatTestCase):
    def setUp(self):
        super().setUp()
        self.definitions, _ = self.prototypes()

    def validator(self, old=None, new=None, extra=None):
        definitions = [self.schema(Serializer().schema(tree).replace(old, new) if old else Serializer().schema(tree))
                       for tree in self.definitions]

        if extra:
            definitions.append(self.schema(extra))

        result = self.compiler.compile(definitions)
        self.assertTrue(result.ok, result.diagnostics)

        return DocumentValidator(result.catalog)

    def test_all_minimum_material_schemas_are_required_only_for_sdd(self):
        validator = self.validator()
        self.assertEqual(process_controls(validator.catalog)[1], [])

        for missing in ('spec', 'plan', 'testrun'):
            catalog = SchemaCatalog({name: schema for name, schema in validator.catalog.schemas.items() if name != missing})
            self.assertTrue(process_controls(catalog)[1], missing)

        # Обычный Registry компилируется и без схем процесса SDD.
        self.assertTrue(self.catalog().schemas)

    def test_materials_do_not_require_parent_document_links(self):
        validator = self.validator()
        controls, diagnostics = process_controls(validator.catalog)

        self.assertEqual(diagnostics, [])
        self.assertEqual(set(controls), {'stage', 'route'})
        self.assertEqual(validator.catalog.schemas['plan'].root.properties, ())
        self.assertEqual(validator.catalog.schemas['testrun'].root.properties, ())

    def test_source_contract_rejects_optional_wrong_target_and_unidentified_owner(self):
        for property_line in ('Source: text {count=1}', 'Source: ref(plan) {count=1}',
                              'Source: ref(spec) {count=0..1}',
                              'Mode: engine.route {count=1}\nSource: ref(spec) {count=1, when=Mode:full}'):
            extra = '{type=sample}\n# <text> {label=Root, identifiable, count=1, body=none}\n' + property_line + '\n'
            self.assertIn('schema.source', {item.code for item in process_controls(self.validator(extra=extra).catalog)[1]})

        extra = '''{type=sample}
# <text> {label=Root, identifiable, count=1, body=none}
## Notes {label=Note, count=0..1, body=none}
Source: ref(spec) {count=1}
'''
        self.assertIn('schema.source', {item.code for item in process_controls(self.validator(extra=extra).catalog)[1]})

    def test_delta_service_fields_cannot_be_ordinary_registry_properties(self):
        for name in (CHANGE_PROPERTY, PARENT_PROPERTY, PREVIOUS_PROPERTY):
            extra = f'{{type=sample}}\n# <text> {{label=Root, identifiable, count=1, body=none}}\n{name}: text {{count=1}}\n'
            self.assertIn('schema.service_property', {item.code for item in process_controls(self.validator(extra=extra).catalog)[1]})

    def test_knowledge_is_delta_eligible_without_a_source_declaration(self):
        extra = '{type=sample}\n# <text> {label=Root, identifiable, count=1, body=none}\n'
        validator = self.validator(extra=extra)
        self.assertEqual(process_controls(validator.catalog)[1], [])
        self.assertTrue(delta_eligible('sample', validator.catalog.schemas['sample'].root))

    def test_implicit_source_is_required_only_on_identifiable_knowledge(self):
        extra = '''{type=sample}
# <text> {label=Root, identifiable, count=1, body=none}
## <text> {label=Item, identifiable, count=1..*, body=required}
### Details {label=Details, count=0..1, body=required}
'''
        validator = self.validator(extra=extra)
        raw = '''# Sample {type=sample, id="0000000000000001"}
Source: [Feature](ref:0000000000000065)

## Item {id="0000000000000002"}
Source: [Feature](ref:0000000000000065)

Item description.

### Details

Details description.
'''
        self.assertTrue(validator.validate(self.document(raw)).ok)
        without_source = raw.replace('Source: [Feature](ref:0000000000000065)\n', '')
        missing = validator.validate(self.document(without_source))
        self.assertEqual([item.code for item in missing.diagnostics], ['doc.missing_property'] * 2)
        invalid = raw.replace('### Details\n', '### Details\nSource: [Feature](ref:0000000000000065)\n')
        self.assertEqual([item.code for item in validator.validate(self.document(invalid)).diagnostics],
                         ['doc.unknown_property'])


class CurrentMainTests(unittest.TestCase):
    def setUp(self):
        self.example = examples.ProcessTests()
        self.example.setUp()

    def test_current_main_is_authoritative_without_archived_delta_replay(self):
        e = self.example
        evidence = e.archive()
        main = evidence.main[0]
        changed = e.doc(main.path, Serializer().document(main.tree).replace('Вход пользователя.', 'Edited in current main.'))
        self.assertNotEqual(Serializer().document(main.tree), Serializer().document(changed.tree))
        result = e.prepare(e.spec(), Event.APPROVE_SPEC, replace(evidence, main=(changed,)))
        self.assertTrue(result.ok, result.diagnostics)

    def test_context_heads_and_based_on_are_not_required(self):
        e = self.example
        evidence = e.evidence(completed=(e.spec(Stage.CLOSED, identifier=examples.A), e.spec(Stage.CLOSED, identifier=examples.Q)))
        result = e.prepare(e.spec(), Event.APPROVE_SPEC, evidence)
        self.assertTrue(result.ok, result.diagnostics)
        text = Serializer().document(result.transition.spec.tree)
        self.assertNotIn('Based-on:', text)
        self.assertNotIn('Base-commit:', text)
