
from __future__ import annotations

from skills.engine3.core.models.common.builtins import PARENT_PROPERTY, SOURCE_PROPERTY
from dataclasses import fields, is_dataclass
from pathlib import Path
import unittest

from skills.engine3 import Lexer, Parser, Serializer, Source
from skills.engine3.core.models.syntax import (
    CodeBlockSyntax, ConditionSyntax, CountSyntax, DocumentSyntax, ListTypeSyntax,
    NamedTypeSyntax, PartSyntax, PropertySyntax, ReferenceSyntax, StringSyntax, SymbolSyntax,
    TextSyntax, ValueSyntax,
)
from skills.engine3.core.syntax import LexMode, TokenKind


FIXTURES = Path(__file__).parent / "fixtures"
PROJECT = Path(__file__).resolve().parents[3]


def meaning(value):
    """Сравнить данные деревьев из разных исходников без учёта координат."""
    if is_dataclass(value):
        return (type(value).__name__, {
            field.name: meaning(getattr(value, field.name))
            for field in fields(value)
            if field.name != "source" and not field.name.endswith("span")
        })

    if isinstance(value, (list, tuple)):
        return [meaning(item) for item in value]

    return value


def walk(parts):
    for part in parts:
        yield part
        yield from walk(part.children)


class SyntaxTests(unittest.TestCase):
    def setUp(self):
        self.lexer = Lexer()
        self.parser = Parser(self.lexer)
        self.serializer = Serializer()

    def document(self, text, name="test.md"):
        result = self.parser.parse_document(Source(name, text))
        self.assertTrue(result.ok, [str(item) for item in result.diagnostics])

        return result.tree

    def schema(self, text, name="format.md"):
        result = self.parser.parse_schema(Source(name, text))
        self.assertTrue(result.ok, [str(item) for item in result.diagnostics])

        return result.tree

    def test_document_values_body_code_and_roundtrip(self):
        text = (FIXTURES / "document.md").read_text()
        tree = self.document(text)
        login = tree.parts[0].children[0]
        self.assertEqual(login.title.text, "login")
        output = login.properties[1].value.items
        self.assertEqual([(item.label, item.target) for item in output], [
            ("session, [v2]", "s9d2f7q4v8s3c6h5"), ("audit", "audit"),
        ])
        self.assertIsInstance(login.properties[2].value.items[0], StringSyntax)
        self.assertIn("Примечание: это тело", login.body[0].text)
        code = next(fragment for fragment in login.body if isinstance(fragment, CodeBlockSyntax))
        self.assertIn("# Не часть документа", code.content)
        self.assertIn("```\n~~~\n", code.content)
        self.assertEqual([part.title.text for part in walk(tree.parts)],
                         ["Авторизация", "login", "Guarantees"])
        rendered = self.serializer.document(tree)
        self.assertIn(code.raw, rendered)
        self.assertEqual(meaning(tree), meaning(self.document(rendered)))

    def test_delta_omits_ancestors_without_synthesizing_them(self):
        tree = self.document((FIXTURES / "delta.md").read_text())
        self.assertEqual([part.level for part in tree.parts], [3, 2])
        self.assertTrue(all(not part.children for part in tree.parts))
        self.assertEqual(tree.parts[0].properties[1].name.text, PARENT_PROPERTY)
        self.assertEqual(meaning(tree), meaning(self.document(self.serializer.document(tree))))

    def test_schema_types_conditions_and_roundtrip(self):
        tree = self.schema((FIXTURES / "format.md").read_text())
        element = tree.parts[0].children[0]
        self.assertEqual([item.text for item in tree.enums[0].members],
                         ["operation", "event", "protocol", "model"])
        flags = [item for item in element.annotation.items if item.value is None]
        self.assertEqual([item.name.text for item in flags], ["identifiable"])
        inputs = element.properties[2].type_expr
        self.assertIsInstance(inputs, ListTypeSyntax)
        self.assertEqual(inputs.item.targets[0].text, "contract.Element")
        implements = element.properties[3].type_expr
        self.assertEqual([item.text for item in implements.item.targets],
                         ["requirements.Requirement", "contract.Element"])
        imported = element.properties[4].type_expr
        self.assertIsInstance(imported, NamedTypeSyntax)
        self.assertEqual(imported.name.text, "contract.element-kind")
        when = element.children[1].annotation.items[-1].value
        self.assertIsInstance(when, ConditionSyntax)
        self.assertEqual([item.text for item in when.alternatives], ["operation", "event"])
        self.assertEqual(meaning(tree), meaning(self.schema(self.serializer.schema(tree))))

    def test_annotation_values_do_not_depend_on_parameter_name(self):
        tree = self.document('# T { foo = 0 .. 1, bar = Type : operation | event, '
                             'count="0..1", identifiable=true, body, id="a", id="b"}\n')
        items = tree.parts[0].annotation.items
        self.assertIsInstance(items[0].value, CountSyntax)
        self.assertEqual((items[0].value.minimum, items[0].value.maximum), (0, 1))
        self.assertIsInstance(items[1].value, ConditionSyntax)
        self.assertIsInstance(items[2].value, StringSyntax)
        self.assertIsInstance(items[3].value, SymbolSyntax)
        self.assertIsNone(items[4].value)
        self.assertEqual([item.value.text for item in items[-2:]], ["a", "b"])

    def test_semantic_errors_are_preserved_as_syntax(self):
        tree = self.document('# T {unknown, id="bad-id"}\n'
                             'Status: "pending"\nStatus: unknown\nSource: [x](ref:abc)\n')
        self.assertEqual([item.name.text for item in tree.parts[0].properties],
                         ["Status", "Status", SOURCE_PROPERTY])
        self.assertIsInstance(tree.parts[0].properties[0].value.items[0], StringSyntax)
        self.assertEqual(tree.parts[0].properties[2].value.items[0].target, "abc")
        tree = self.schema('{type="contract"}\ns: enum(pending, pending)\n'
                           's: enum(other)\n# T\nP: unknown.Type\n')
        self.assertIsInstance(tree.header.items[0].value, StringSyntax)
        self.assertEqual(len(tree.enums), 2)
        self.assertEqual([item.text for item in tree.enums[0].members], ["pending", "pending"])

    def test_blank_line_is_an_irreversible_body_boundary(self):
        tree = self.document('# T\nStatus: pending\n \t\nStatus: "body"\n')
        self.assertEqual(len(tree.parts[0].properties), 1)
        self.assertEqual(tree.parts[0].body[0].text, 'Status: "body"\n')
        result = self.parser.parse_document(Source("bad.md", "# T\nOwn body without separator\n"))
        self.assertFalse(result.ok)
        self.assertEqual(result.diagnostics[0].code, "parse.part_boundary")

    def test_string_and_reference_escapes_and_commas(self):
        tree = self.document('# T\nP: "a,b", [a,b\\[c\\]\\\\d](ref:abc)\n'
                             'Q: "\\u041f\\n\\t\\\"\\\\"\n')
        first, second = tree.parts[0].properties[0].value.items
        self.assertEqual(first.text, "a,b")
        self.assertEqual(second.label, "a,b[c]\\d")
        self.assertEqual(tree.parts[0].properties[1].value.items[0].text, 'П\n\t"\\')
        self.assertEqual(meaning(tree), meaning(self.document(self.serializer.document(tree))))

    def test_syntax_errors_and_precise_locations(self):
        cases = [
            ('# T {}\n', 1, 6),
            ('# T {label=Header,}\n', 1, 19),
            ('# T\nP: "x",\n', 2, 8),
            ('# T\nP: "x"{foo}\n', 2, 7),
            ('# T\nP: pending done\n', 2, 12),
            ('# T\nP: [x](ref:)\n', 2, 12),
            ('# T\nP: [x](ref:abc def)\n', 2, 15),
            ('# T\nP: "\\q"\n', 2, 5),
        ]

        for text, line, column in cases:
            with self.subTest(text=text):
                result = self.parser.parse_document(Source("bad.md", text))
                self.assertFalse(result.ok)
                self.assertIsNone(result.tree)
                self.assertEqual(result.diagnostics[0].span.location, (line, column))

    def test_enum_and_declaration_grammar_reject_invalid_forms(self):
        for declaration in ['s: enum("pending")', 's: enum()', 's: enum(pending,)',
                            's: list(ref(spec))']:
            with self.subTest(declaration=declaration):
                result = self.parser.parse_schema(Source("bad.md", '{type=x}\n' + declaration + '\n# T\n'))
                self.assertFalse(result.ok)

        for type_expr in ['list(text)', 'list(list(ref(spec)))', 'enum(a, b)', 'ref()', 'a.b.c']:
            with self.subTest(type_expr=type_expr):
                result = self.parser.parse_schema(Source("bad.md", '{type=x}\n# T\nP: ' + type_expr + '\n'))
                self.assertFalse(result.ok)

        result = self.parser.parse_schema(Source("bad.md", '{type=x}\n# T\n\nP: text\n'))
        self.assertFalse(result.ok)

    def test_numeric_tokens_and_annotation_spacing(self):
        tree = self.document('# T {a=1,b=0..1,c=1..*,d=0..*,e=2..5,when=Type:a|b}\n')
        values = [item.value for item in tree.parts[0].annotation.items]
        self.assertEqual([(item.minimum, item.maximum) for item in values[:5]],
                         [(1, 1), (0, 1), (1, None), (0, None), (2, 5)])
        spaced = self.document('# T { a = 1, b = 0 .. 1, c = 1 .. *, d = 0 .. *, '
                               'e = 2 .. 5, when = Type : a | b }\n')
        self.assertEqual(meaning(tree), meaning(spaced))

        for value in ['01', '-1', '0 . . 1', '1..', '1..**', 'Type:a|', 'Type:"a"']:
            with self.subTest(value=value):
                result = self.parser.parse_document(Source('bad.md', '# T {x=' + value + '}\n'))
                self.assertFalse(result.ok)

    def test_line_endings_bom_and_virtual_final_eol(self):
        for newline in ["\n", "\r\n", "\r"]:
            for final in [False, True]:
                with self.subTest(newline=newline, final=final):
                    text = newline.join(['# Заголовок {id="abc"}', 'P: "Привет"'])

                    if final:
                        text += newline

                    source = Source.from_bytes("unicode.md", ("\ufeff" + text).encode("utf-8"))
                    result = self.parser.parse_document(source)
                    self.assertTrue(result.ok, result.diagnostics)
                    prop = result.tree.parts[0].properties[0]
                    self.assertEqual(prop.name.span.location, (2, 1))
                    self.assertEqual(prop.value.items[0].span.location, (2, 4))
                    self.assertEqual(self.serializer.document(result.tree), "\ufeff" + text)
                    tokens = self.lexer.scan(source).tokens
                    self.assertEqual(tokens[-2].kind, TokenKind.EOL)
                    self.assertEqual(tokens[-2].span.text, newline if final else "")

    def test_registry_span_retains_original_source_coordinates(self):
        outer = Source("format.md", '# Format\r\n\r\n## Registry\r\n\r\n'
                       '```lightspec\r\n{type=x}\r\ns: enum("bad")\r\n# T\r\n```\r\n')
        document = self.parser.parse_document(outer)
        self.assertTrue(document.ok, document.diagnostics)
        registry = document.tree.parts[0].children[0]
        block = registry.body[0]
        result = self.parser.parse_schema(block.content_span)
        self.assertFalse(result.ok)
        diagnostic = result.diagnostics[0]
        self.assertIs(diagnostic.span.source, outer)
        self.assertEqual(diagnostic.span.location, (7, 9))
        self.assertEqual(diagnostic.span.text, '"bad"')

    def test_fences_match_marker_length_and_column(self):
        tree = self.document('# T\n\n~~~~ python\n# code\n```\n~~~\n  ~~~~\n~~~~~  \n## Child\n')
        code = tree.parts[0].body[0]
        self.assertTrue(code.closed)
        self.assertEqual(code.info, "python")
        self.assertEqual(code.content, '# code\n```\n~~~\n  ~~~~\n')
        self.assertEqual(tree.parts[0].children[0].title.text, "Child")
        self.assertIn(code.raw, self.serializer.document(tree))
        indented = self.document('# T\n\n  ```python\n  # literal\n  ```\n## Child\n')
        self.assertIsInstance(indented.parts[0].body[0], TextSyntax)
        self.assertEqual(indented.parts[0].children[0].title.text, "Child")

    def test_unclosed_fence_reports_opening_and_keeps_lexical_fragment(self):
        source = Source("code.md", '# T\n\n```python\n## swallowed\n')
        scanned = self.lexer.scan(source)
        self.assertFalse(scanned.ok)
        self.assertEqual(scanned.diagnostics[0].code, "lex.unclosed_code_block")
        self.assertEqual(scanned.diagnostics[0].span.location, (3, 1))
        code = next(token.value for token in scanned.tokens if token.kind == TokenKind.CODE_BLOCK)
        self.assertFalse(code.closed)
        self.assertEqual(code.content, "## swallowed\n")
        self.assertIsNone(self.parser.parse_document(source).tree)

    def test_injected_lexer_is_used_and_reusable(self):
        class RecordingLexer(Lexer):
            def __init__(self):
                self.modes = []

            def scan(self, source, mode=LexMode.DOCUMENT):
                self.modes.append(mode)

                return super().scan(source, mode)

        lexer = RecordingLexer()
        parser = Parser(lexer)
        self.assertTrue(parser.parse_document(Source("one", "# One\n\nbody\n")).ok)
        self.assertTrue(parser.parse_schema(Source("two", "{type=x}\n# T\nP: text\n")).ok)
        self.assertTrue(parser.parse_document(Source("three", "# Three\nP: symbol\n")).ok)
        self.assertEqual(lexer.modes, [LexMode.DOCUMENT, LexMode.SCHEMA, LexMode.DOCUMENT])

    def test_agreed_registry_prototypes_parse_and_roundtrip(self):
        for name in ["spec", "plan", "testrun", "contracts"]:
            with self.subTest(name=name):
                path = PROJECT / "engine2g" / f"02-{name}-prototype.md"
                outer = Source(path.name, path.read_text())
                document = self.parser.parse_document(outer)
                self.assertTrue(document.ok, [str(item) for item in document.diagnostics])
                registry = next(part for part in walk(document.tree.parts) if part.title.text == "Registry")
                blocks = [fragment for fragment in registry.body
                          if isinstance(fragment, CodeBlockSyntax) and fragment.info == "lightspec"]
                self.assertEqual(len(blocks), 1)
                result = self.parser.parse_schema(blocks[0].content_span)
                self.assertTrue(result.ok, [str(item) for item in result.diagnostics])
                self.assertIs(result.tree.span.source, outer)
                rendered = self.serializer.schema(result.tree)
                self.assertEqual(meaning(result.tree), meaning(self.schema(rendered)))

    def test_created_tree_and_edited_values_serialize(self):
        prop = PropertySyntax(SymbolSyntax("Expected"), ValueSyntax([StringSyntax("Привет, мир")]))
        tree = DocumentSyntax(parts=[PartSyntax(1, TextSyntax("Новый {документ}"), properties=[prop])])
        rendered = self.serializer.document(tree)
        self.assertEqual(rendered, '# Новый \\{документ\\}\nExpected: "Привет, мир"\n')
        parsed = self.document(rendered)
        self.assertEqual(parsed.parts[0].title.text, "Новый {документ}")
        parsed.parts[0].properties[0].value.items[0].text = "Изменено"
        self.assertIn('Expected: "Изменено"', self.serializer.document(parsed))
        tree = DocumentSyntax(parts=[
            PartSyntax(2, TextSyntax("A"), body=[TextSyntax("one")]),
            PartSyntax(2, TextSyntax("B"), body=[TextSyntax("two")]),
        ])
        parsed = self.document(self.serializer.document(tree))
        self.assertEqual([part.title.text for part in parsed.parts], ["A", "B"])
        self.assertEqual(parsed.parts[1].body[0].text, "two\n")


if __name__ == "__main__":
    unittest.main()
