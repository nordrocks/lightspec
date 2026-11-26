from __future__ import annotations

from pathlib import Path
import unittest
from unittest.mock import patch

from skills.engine3 import (
    DocumentFactory, DocumentValidator, FormatLoader, Lexer, Parser,
    SchemaCompiler, Serializer, Source,
)
from skills.engine3.core.identifiers import issue_id, valid_id
from skills.engine3.core.models.formats import EnumType, PartInput
from skills.engine3.core.models.syntax import (
    CodeBlockSyntax, ReferenceSyntax, StringSyntax, SymbolSyntax, ValueSyntax,
)


PROJECT = Path(__file__).resolve().parents[3]
ROOT_ID = "0000000000000001"
OTHER_ID = "0000000000000002"
THIRD_ID = "0000000000000003"
HEADER = '# Document {type=sample, id="' + ROOT_ID + '"}\n'
SCHEMA = """{type=sample}
kind: enum(a, b)

# <text> {label=Root, identifiable, count=1, body=none}
Type: kind {count=1}
Name: text {count=0..1}
Related: list(ref(sample.Item)) {count=0..1, when=Type:a}

## <text> {label=Item, identifiable, count=0..*, body=required}
Name: text {count=1}

## Details {label=Details, count=1, body=required, when=Type:b}

## Notes {label=Notes, count=0..1, body=required}
"""
REQUIREMENTS = """{type=requirements}
# <text> {label=Header, identifiable, count=1, body=none}
## <text> {label=Requirement, identifiable, count=1..*, body=required}
"""


def text(value):
    return ValueSyntax([StringSyntax(value)])


def symbol(value):
    return ValueSyntax([SymbolSyntax(value)])


class FormatTestCase(unittest.TestCase):
    def setUp(self):
        self.parser = Parser(Lexer())
        self.compiler = SchemaCompiler()
        self.loader = FormatLoader(self.parser)

    def schema(self, value=SCHEMA):
        result = self.parser.parse_schema(Source("schema.md", value))
        self.assertTrue(result.ok, [str(item) for item in result.diagnostics])

        return result.tree

    def catalog(self, *values):
        result = self.compiler.compile(self.schema(value) for value in (values or (SCHEMA,)))
        self.assertTrue(result.ok, [str(item) for item in result.diagnostics])

        return result.catalog

    def document(self, value):
        result = self.parser.parse_document(Source("document.md", value))
        self.assertTrue(result.ok, [str(item) for item in result.diagnostics])

        return result.tree

    def validate(self, value, schema=SCHEMA):
        return DocumentValidator(self.catalog(schema)).validate(self.document(value))

    def assert_codes(self, result, *codes):
        self.assertFalse(result.ok)
        self.assertEqual({item.code for item in result.diagnostics}, set(codes),
                         [str(item) for item in result.diagnostics])

    def prototypes(self):
        definitions, examples = [], {}

        for name in ("spec", "plan", "testrun", "contracts"):
            path = PROJECT / "engine2g" / f"02-{name}-prototype.md"
            raw = path.read_text()

            if name == "spec":
                raw = raw.replace("Route: route {", "Route: engine.route {").replace("Status: status {", "Status: engine.stage {")

            raw = "".join(line for line in raw.splitlines(True) if not line.startswith(("Based-on:", "Base-commit:")))
            source = Source(path.name, raw)
            loaded = self.loader.parse(source)
            self.assertTrue(loaded.ok, [str(item) for item in loaded.diagnostics])
            definitions.append(loaded.tree)
            outer = self.document(source.text)

            def blocks(parts):
                for part in parts:
                    yield from (item for item in part.body if isinstance(item, CodeBlockSyntax))
                    yield from blocks(part.children)

            example = next(item for item in blocks(outer.parts) if item.info == "markdown")
            examples[name] = self.parser.parse_document(example.content_span).tree
            self.assertIsNotNone(examples[name])

        definitions.append(self.schema(REQUIREMENTS))

        return definitions, examples


class SchemaTests(FormatTestCase):
    def test_prototype_schemas_and_examples_work_together_in_any_load_order(self):
        definitions, examples = self.prototypes()

        for ordered in (definitions, list(reversed(definitions))):
            compiled = self.compiler.compile(ordered)
            self.assertTrue(compiled.ok, [str(item) for item in compiled.diagnostics])
            validator = DocumentValidator(compiled.catalog)

            for name, example in examples.items():
                with self.subTest(name=name):
                    result = validator.validate(example)
                    self.assertTrue(result.ok, [str(item) for item in result.diagnostics])
                    self.assertTrue(result.bindings)

                    if name != "spec":
                        self.assertTrue(result.references)

                    self.assertTrue(all(item.expected_type.targets for item in result.references))
                    reparsed = self.document(Serializer().document(example))
                    self.assertTrue(validator.validate(reparsed).ok)

    def test_registry_selection_and_original_error_coordinates(self):
        source = Source("format.md", "# Format\n\n## Registry\n\n```lightspec\n" + SCHEMA + "```\n")
        result = self.loader.parse(source)
        self.assertTrue(result.ok)
        self.assertIs(result.tree.source, source)
        bad = self.loader.parse(Source("format.md", source.text.replace("Name: text", "Name: missing")))
        compiled = self.compiler.compile([bad.tree])
        diagnostic = next(item for item in compiled.diagnostics if item.code == "schema.unknown_type")
        self.assertEqual(diagnostic.span.location, (11, 7))
        self.assertEqual(diagnostic.span.source.name, "format.md")

        for outer, code in [
            ("# Format\n", "schema.registry_count"),
            ("# Format\n## Registry\n## Registry\n", "schema.registry_count"),
            ("# Format\n## Registry\n\n```python\npass\n```\n", "schema.registry_block_count"),
            (source.text.replace("```\n", "```\n\n```lightspec\n" + SCHEMA + "```\n"), "schema.registry_block_count"),
            ("# Format\n## Registry\n\n```lightspec\n{type=x}\nkind: enum(\"x\")\n# T\n```\n", "schema.parse.expected_token"),
        ]:
            with self.subTest(code=code):
                self.assert_codes(self.loader.parse(Source("format.md", outer)), code)

    def test_definitions_are_checked_before_a_catalog_is_published(self):
        changes = [
            ("label=Root, ", "", "schema.missing_annotation"),
            ("identifiable, count=1, body=none", "count=1, body=none", "schema.header_identity"),
            ("identifiable, count=1, body=none", "identifiable=true, count=1, body=none", "schema.annotation_value"),
            ("count=0..*", "count=2..5", "schema.count_value"),
            ("Name: text {count=0..1}", "Name: text {count=0..*}", "schema.count_value"),
            ("body=none", "body=maybe", "schema.body_rule"),
            ("count=1, body=none", 'count="1", body=none', "schema.annotation_value"),
            ("when=Type:a", 'when="Type:a"', "schema.annotation_value"),
            ("when=Type:a", "when=Type:c", "schema.when_member"),
            ("when=Type:a", "when=Name:a", "schema.when_type"),
            ("when=Type:a", "when=Unknown:a", "schema.when_property"),
            ("Name: text", "Name: missing", "schema.unknown_type"),
            ("ref(sample.Item)", "ref(unknown.Item)", "schema.reference_format"),
            ("ref(sample.Item)", "ref(sample.Absent)", "schema.reference_part"),
            ("ref(sample.Item)", "ref(sample.Notes)", "schema.reference_identity"),
            ("# <text>", "# Prefix <text>", "schema.title_template"),
            ("## Notes", "#### Notes", "schema.part_level"),
            ("kind: enum(a, b)", "kind: enum(a, a)", "schema.duplicate_enum_member"),
            ("label=Notes,", "label=Notes, nope,", "schema.unknown_annotation"),
            ("label=Notes,", "label=Notes, label=Other,", "schema.duplicate_annotation"),
        ]

        for old, new, code in changes:
            with self.subTest(change=new):
                result = self.compiler.compile([self.schema(SCHEMA.replace(old, new))])
                self.assertIsNone(result.catalog)
                self.assertIn(code, {item.code for item in result.diagnostics})

    def test_duplicate_definitions_and_ambiguous_children_report_both_places(self):
        for extra, code in [
            ("\n## <text> {label=Other, count=0..1, body=none}\n", "schema.ambiguous_heading"),
            ("\n## Notes {label=Other, count=0..1, body=none}\n", "schema.ambiguous_heading"),
            ("\n## Other {label=Notes, count=0..1, body=none}\n", "schema.ambiguous_label"),
        ]:
            result = self.compiler.compile([self.schema(SCHEMA + extra)])
            self.assert_codes(result, code)
            self.assertEqual(len(result.diagnostics[0].related), 1)

        result = self.compiler.compile([self.schema(), self.schema()])
        self.assert_codes(result, "schema.duplicate_format")
        self.assertTrue(result.diagnostics[0].related)
        result = self.compiler.compile([self.schema(SCHEMA.replace("kind: enum(a, b)", "kind: enum(a, b)\nkind: enum(c)"))])
        self.assert_codes(result, "schema.duplicate_enum")
        self.assert_codes(self.compiler.compile([]), "schema.empty_catalog")

    def test_qualified_enums_are_resolved_but_never_imported_implicitly(self):
        external = SCHEMA.replace("{type=sample}", "{type=external}").replace("ref(sample.Item)", "ref(external.Item)")
        consumer = SCHEMA.replace("Type: kind", "Type: external.kind").replace("kind: enum(a, b)\n", "")

        for definitions in ([consumer, external], [external, consumer]):
            catalog = self.catalog(*definitions)
            enum = catalog.schemas["sample"].root.properties[0].value_type
            self.assertIsInstance(enum, EnumType)
            self.assertEqual(enum.owner, "external")

        result = self.compiler.compile([self.schema(consumer.replace("external.kind", "kind")), self.schema(external)])
        self.assertIn("schema.unknown_type", {item.code for item in result.diagnostics})

    def test_conditions_use_the_declared_immediate_context(self):
        # У корневого условия нет родителя. Вложенная часть не читает предка через уровень.
        for schema in [
            SCHEMA.replace("body=none}", "body=none, when=Type:a}", 1),
            SCHEMA.replace("Name: text {count=1}", "Name: text {count=1, when=Type:a}"),
            SCHEMA.replace("## Details", "### Details"),
        ]:
            result = self.compiler.compile([self.schema(schema)])
            self.assertIn("schema.when_property", {item.code for item in result.diagnostics})

    def test_schema_metadata_cardinalities_and_type_declarations(self):
        for schema, code in [
            (SCHEMA.replace("{type=sample}", '{type="sample"}'), "schema.annotation_value"),
            (SCHEMA.replace("{type=sample}", "{type=sample, body=none}"), "schema.unknown_annotation"),
            (SCHEMA.replace("kind: enum(a, b)", "text: enum(a)\nkind: enum(a, b)"), "schema.builtin_redefinition"),
            (SCHEMA.replace("Type: kind {count=1}", "Type: kind {count=1}\nType: kind {count=1}"), "schema.duplicate_property"),
            (SCHEMA.replace("identifiable, count=1, body=none", "identifiable, count=0..1, body=none"), "schema.count_value"),
            (SCHEMA.replace("# <text>", "## <text>", 1), "schema.header_count"),
            (SCHEMA + "\n# Extra {label=Extra, identifiable, count=1, body=none}\n", "schema.header_count"),
        ]:
            with self.subTest(code=code):
                self.assert_codes(self.compiler.compile([self.schema(schema)]), code)

    def test_reference_labels_are_scoped_to_parent_and_must_resolve_uniquely(self):
        # Одинаковые метки у разных родителей допустимы до использования
        # в качестве глобальной цели ref.
        extra = "\n### Other {label=Item, identifiable, count=0..1, body=none}\n"
        result = self.compiler.compile([self.schema(SCHEMA + extra)])
        self.assert_codes(result, "schema.reference_part")
        no_reference = SCHEMA.replace("Related: list(ref(sample.Item)) {count=0..1, when=Type:a}\n", "")
        self.assertTrue(self.compiler.compile([self.schema(no_reference + extra)]).ok)


class DocumentTests(FormatTestCase):
    def test_values_annotations_ids_and_body_are_semantic_checks(self):
        cases = [
            (HEADER + 'Type: "a"\n', "doc.value_type"),
            (HEADER + "Type: c\n", "doc.enum_value"),
            (HEADER + 'Type: a\nName: ""\n', "doc.text_value"),
            (HEADER + 'Type: a\nName: "line\\nline"\n', "doc.text_value"),
            (HEADER + 'Type: a\nName: "one", "two"\n', "doc.value_type"),
            (HEADER + "Type: a\nRelated: a\n", "doc.value_type"),
            (HEADER + "Type: a\nRelated: [label](ref:bad)\n", "doc.reference_id"),
            (HEADER + f"Type: a\nRelated: [one](ref:{OTHER_ID}), [two](ref:{OTHER_ID})\n", "doc.duplicate_reference"),
            (HEADER.replace(ROOT_ID, "INVALID") + "Type: a\n", "doc.invalid_id"),
            (HEADER.replace(', id="' + ROOT_ID + '"', "") + "Type: a\n", "doc.missing_id"),
            (HEADER.replace("type=sample", 'type="sample"') + "Type: a\n", "doc.annotation_value"),
            (HEADER.replace("type=sample", "type=unknown") + "Type: a\n", "doc.unknown_format"),
            (HEADER + "Type: a {count=1}\n", "doc.unknown_annotation"),
            (HEADER + "Type: a\nExtra: a\n", "doc.unknown_property"),
            (HEADER + "Type: a\nType: a\n", "doc.duplicate_property"),
            (HEADER + 'Name: "name"\nType: a\n', "doc.property_order"),
            (HEADER + "Type: a\n\nforbidden\n", "doc.forbidden_body"),
            (HEADER + "Type: a\n## Notes\n\n \t\n", "doc.missing_body"),
            (HEADER + 'Type: a\n## Notes {id="' + OTHER_ID + '"}\n\nbody\n', "doc.unknown_annotation"),
        ]

        for source, code in cases:
            with self.subTest(code=code, source=source):
                result = self.validate(source)
                self.assert_codes(result, code)
                self.assertTrue(all(item.span is not None for item in result.diagnostics))

    def test_invalid_discriminators_do_not_cause_dependent_errors(self):
        for line, code in [("", "doc.missing_discriminator"), ('Type: "b"\n', "doc.value_type"),
                           ("Type: unknown\n", "doc.enum_value"), ("Type: a\nType: b\n", "doc.duplicate_property")]:
            with self.subTest(line=line):
                # У Related неверный тип, а Details отсутствует; оба зависят
                # от некорректного значения Type.
                result = self.validate(HEADER + line + 'Related: "wrong"\n')
                self.assert_codes(result, code)

        self.assert_codes(self.validate(HEADER + "Type: b\nRelated: [x](ref:" + OTHER_ID + ")\n"),
                          "doc.forbidden_property", "doc.part_count")

    def test_fixed_heading_wins_even_if_forbidden_or_count_is_exhausted(self):
        forbidden = self.validate(HEADER + "Type: a\n## Details\n\nbody\n")
        self.assert_codes(forbidden, "doc.forbidden_part")
        duplicated = self.validate(HEADER + "Type: a\n## Notes\n\nbody\n## Notes\n\nbody\n")
        self.assert_codes(duplicated, "doc.part_count")
        item = f'## item {{id="{OTHER_ID}"}}\nName: "item"\n\nbody\n'
        result = self.validate(HEADER + "Type: a\n## Notes\n\nbody\n" + item)
        self.assert_codes(result, "doc.part_order")
        self.assertEqual([binding.schema.label for binding in result.bindings], ["Root", "Notes", "Item"])

    def test_counts_order_and_levels_are_checked_per_parent(self):
        item = f'## item {{id="{OTHER_ID}"}}\nName: "item"\n\nbody\n'
        self.assert_codes(self.validate(HEADER + "Type: a\n" + item.replace("## item", "### item")), "doc.part_level")
        self.assert_codes(self.validate(HEADER + "Type: a\n" + item.replace(OTHER_ID, ROOT_ID)), "doc.duplicate_id")
        self.assert_codes(self.validate((HEADER + "Type: a\n") * 2), "doc.header_count")
        self.assert_codes(self.validate(HEADER.replace("# Document", "## Document") + "Type: a\n"), "doc.part_level")
        self.assertTrue(self.validate(HEADER + "Type: a\n" + item + item.replace(OTHER_ID, THIRD_ID)).ok)

    def test_required_children_are_counted_for_each_occurrence_of_the_parent(self):
        schema = """{type=sample}
# <text> {label=Root, identifiable, count=1, body=none}
## <text> {label=Group, count=1..*, body=none}
### Data {label=Data, count=1, body=required}
"""
        source = HEADER + "## First\n### Data\n\nbody\n## Second\n"
        result = self.validate(source, schema)
        self.assert_codes(result, "doc.part_count")
        self.assertEqual(result.diagnostics[0].span.location, (6, 1))
        self.assertTrue(self.validate(source + "### Data\n\nbody\n", schema).ok)

    def test_reference_shape_is_checked_but_existence_is_deferred(self):
        unknown = f"[not loaded](ref:{OTHER_ID})"
        result = self.validate(HEADER + "Type: a\nRelated: " + unknown + "\n")
        self.assertTrue(result.ok, result.diagnostics)
        self.assertEqual(len(result.references), 1)
        reference = result.references[0]
        self.assertEqual(reference.expected_type.targets[0].part, "Item")
        self.assertIs(reference.owner, result.document.parts[0])
        scalar_schema = SCHEMA.replace("list(ref(sample.Item))", "ref(sample.Item)")
        self.assert_codes(self.validate(HEADER + "Type: a\nRelated: " + unknown + ", " + unknown + "\n", scalar_schema),
                          "doc.value_type")

    def test_all_contract_variants_and_own_body_requirement(self):
        definitions, examples = self.prototypes()
        catalog = self.compiler.compile(definitions).catalog
        validator = DocumentValidator(catalog)
        contract = examples["contracts"]
        self.assertEqual(len(contract.parts[0].children), 4)
        self.assertTrue(validator.validate(contract).ok)
        model = contract.parts[0].children[-1]
        model.body = []
        self.assert_codes(validator.validate(contract), "doc.missing_body")
        model.body = [contract.parts[0].body[0]]
        model.children = []
        self.assert_codes(validator.validate(contract), "doc.part_count")


class CreationTests(FormatTestCase):
    def setUp(self):
        super().setUp()
        self.validator = DocumentValidator(self.catalog())
        self.factory = DocumentFactory(self.validator, self.parser)

    def test_creation_uses_schema_order_fixed_titles_and_optional_omission(self):
        request = PartInput("Root", "Created", {"Name": text("hello"), "Type": symbol("a")}, children=[
            PartInput("Notes", body="Notes body\n"),
            PartInput("Item", "item", {"Name": text("item")}, "Item body\n"),
        ])
        result = self.factory.create("sample", request, {ROOT_ID, OTHER_ID})
        self.assertTrue(result.ok, [str(item) for item in result.diagnostics])
        self.assertEqual(len(result.ids), 2)
        self.assertTrue(all(valid_id(item) and item not in {ROOT_ID, OTHER_ID} for item in result.ids))
        root = result.document.parts[0]
        self.assertEqual([prop.name.text for prop in root.properties], ["Type", "Name"])
        self.assertEqual([child.title.text for child in root.children], ["item", "Notes"])
        self.assertEqual(len(root.children), 2)
        self.assertIsNone(root.children[-1].annotation)
        rendered = Serializer().document(result.document)
        self.assertTrue(rendered.endswith("\n"))
        self.assertTrue(self.validator.validate(self.document(rendered)).ok)
        request.properties["Name"].items[0].text = "changed input"
        self.assertEqual(root.properties[1].value.items[0].text, "hello")

    def test_missing_and_forbidden_data_do_not_produce_a_document_or_ids(self):
        requests = [
            (PartInput("Root", "Created"), "doc.missing_discriminator"),
            (PartInput("Root", "Created", {"Type": symbol("b")}), "doc.part_count"),
            (PartInput("Root", "Created", {"Type": symbol("a")}, children=[PartInput("Details", body="body")]), "doc.forbidden_part"),
            (PartInput("Root", "Created", {"Type": symbol("a")}, children=[PartInput("Item", "one", body="body")]), "doc.missing_property"),
            (PartInput("Root", "Created", {"Type": symbol("a")}, children=[PartInput("Notes")]), "doc.missing_body"),
            (PartInput("Root", "Created", {"Type": symbol("a")}, children=[PartInput("Item", "Notes")]), "create.reserved_title"),
            (PartInput("Root", "Created", {"Type": symbol("a")}, children=[PartInput("Notes", "Other", body="body")]), "create.fixed_title"),
            (PartInput("Root", "Created", {"Type": symbol("a")}, children=[PartInput("Unknown")]), "create.unknown_part"),
            (PartInput("Root", properties={"Type": symbol("a")}), "create.title"),
        ]

        for request, code in requests:
            with self.subTest(code=code):
                result = self.factory.create("sample", request)
                self.assert_codes(result, code)
                self.assertIsNone(result.document)
                self.assertEqual(result.ids, ())

    def test_body_is_parsed_with_same_lexer_and_cannot_inject_parts(self):
        for body, code in [("## Injected\n\nbody", "create.body_heading"),
                           ("```python\npass\n", "create.lex.unclosed_code_block")]:
            request = PartInput("Root", "Created", {"Type": symbol("a")}, children=[PartInput("Notes", body=body)])
            self.assert_codes(self.factory.create("sample", request), code)

        body = '```python\n## not a heading\n```\n'
        request = PartInput("Root", "Created", {"Type": symbol("a")}, children=[PartInput("Notes", body=body)])
        created = self.factory.create("sample", request)
        self.assertTrue(created.ok)
        block = created.document.parts[0].children[0].body[0]
        self.assertIsInstance(block, CodeBlockSyntax)
        self.assertEqual(block.raw, body)

    def test_generated_values_and_titles_survive_serialization(self):
        request = PartInput("Root", "  Created \t", {"Type": symbol("a")})
        created = self.factory.create("sample", request)
        self.assertTrue(created.ok)
        self.assertEqual(created.document.parts[0].title.text, "Created")

        for label in ("", "line\nbreak"):
            request.properties["Related"] = ValueSyntax([ReferenceSyntax(label, OTHER_ID)])
            self.assert_codes(self.factory.create("sample", request), "doc.reference_label")

        request.properties.pop("Related")
        request.children = [PartInput("Item", " Notes ", {"Name": text("item")}, "body")]
        self.assert_codes(self.factory.create("sample", request), "create.reserved_title")

    def test_ids_use_eighty_random_bits_and_reject_known_collisions(self):
        with patch("skills.engine3.core.identifiers.secrets.randbits", side_effect=[1, 2]) as random_bits:
            self.assertEqual(issue_id({ROOT_ID}), OTHER_ID)
            self.assertEqual(random_bits.call_args_list[0].args, (80,))

        request = PartInput("Root", "Created", {"Type": symbol("a")})

        for generated in ("bad", ROOT_ID):
            factory = DocumentFactory(self.validator, self.parser, lambda occupied: generated)
            self.assert_codes(factory.create("sample", request, {ROOT_ID}), "create.id_provider")

        occupied = set()
        calls = []

        def provider(known):
            calls.append(known)

            return ROOT_ID if not known else OTHER_ID

        factory = DocumentFactory(self.validator, self.parser, provider)
        request.children = [PartInput("Item", "item", {"Name": text("item")}, "body")]
        created = factory.create("sample", request, occupied)
        self.assertTrue(created.ok)
        self.assertEqual(created.ids, (ROOT_ID, OTHER_ID))
        self.assertEqual(calls, [frozenset(), frozenset({ROOT_ID})])
        self.assertEqual(occupied, set())

    def test_creation_of_all_prototype_examples_validates_and_roundtrips(self):
        definitions, examples = self.prototypes()
        validator = DocumentValidator(self.compiler.compile(definitions).catalog)
        factory = DocumentFactory(validator, self.parser)
        serializer = Serializer()

        for example in examples.values():
            validation = validator.validate(example)
            bindings = {id(binding.part): binding.schema for binding in validation.bindings}

            def request(part):
                schema = bindings[id(part)]

                return PartInput(schema.label, part.title.text,
                    {prop.name.text: prop.value for prop in part.properties},
                    "".join(item.raw if isinstance(item, CodeBlockSyntax) else item.text for item in part.body),
                    [request(child) for child in part.children])

            root = example.parts[0]
            name = next(item.value.text for item in root.annotation.items if item.name.text == "type")
            created = factory.create(name, request(root))
            self.assertTrue(created.ok, [str(item) for item in created.diagnostics])
            self.assertTrue(validator.validate(self.document(serializer.document(created.document))).ok)


if __name__ == "__main__":
    unittest.main()
