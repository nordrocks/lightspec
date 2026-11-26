"""JSON служит независимым эталоном тестов и не используется сервисами синтаксиса."""

from __future__ import annotations

import ast
import json
from pathlib import Path
import random
import unittest

from skills.engine3 import Lexer, Parser, Serializer, Source
from skills.engine3.core.syntax.strings import StringLiteralError, quote_string, read_string


class StringLiteralTests(unittest.TestCase):
    def test_supported_escapes_unicode_and_surrogates_match_reference(self):
        literals = [
            '""', '"Обычный текст 😀 /"', r'"\"\\\/\b\f\n\r\t"',
            r'"\u0000\u001f\u0020\u007f\u00e9\u041f\uFFFF"',
            r'"\uD83D\uDE00"', r'"\ud800"', r'"\udfff"',
            r'"\ud800\u0041"', r'"\ud800\ud800\udc00"',
            '"\ud800\udc00"', '"\u2028\u2029"',
        ]

        for literal in literals:
            with self.subTest(literal=ascii(literal)):
                self.assertEqual(read_string(literal), json.JSONDecoder().raw_decode(literal))

    def test_quote_matches_canonical_reference_and_is_utf8_encodable(self):
        values = [
            "", '"\\/\b\f\n\r\t', "Привет 😀\u2028\u2029", "\ud800", "\udc00", "\ud800\udc00",
            "".join(chr(code) for code in range(32)),
        ]

        for value in values:
            with self.subTest(value=ascii(value)):
                reference = json.dumps(value, ensure_ascii=False).encode("utf-8", "backslashreplace").decode("utf-8")
                actual = quote_string(value)
                self.assertEqual(actual, reference)
                actual.encode("utf-8")
                self.assertEqual(read_string(actual)[0], json.loads(actual))

    def test_invalid_escapes_controls_and_truncation(self):
        literals = [
            '"', '"abc', '"abc\\', r'"\q"', r'"\v"', r'"\x41"', r'"\U00000041"',
            r'"\0"', '"\\\'"', r'"\u"', r'"\u123"', r'"\u12xx"',
            r'"\ud800\uZZZZ"', '"raw\ttab"', '"raw\nnewline"', '"\x00"',
        ]

        for literal in literals:
            with self.subTest(literal=ascii(literal)):
                with self.assertRaises(json.JSONDecodeError):
                    json.JSONDecoder().raw_decode(literal)

                with self.assertRaises(StringLiteralError) as caught:
                    read_string(literal)

                self.assertTrue(0 <= caught.exception.offset < len(literal))

    def test_source_bounds_offsets_and_literal_prefix(self):
        text = 'prefix "Привет \\u041f", following'
        start = text.index('"')
        value, end = read_string(text, start, len(text))
        self.assertEqual(value, "Привет П")
        self.assertEqual(text[end:], ", following")

        with self.assertRaises(StringLiteralError):
            read_string(text, start, end - 1)

        with self.assertRaises(StringLiteralError):
            read_string('"\\u1234"', 0, 6)

    def test_deterministic_differential_corpus(self):
        generator = random.Random(0)
        alphabet = ['a', ' ', ',', '"', "\\", "/", "\t", "\n", "\r", "\x00", "\x1f",
                    "П", "é", "😀", "\u2028", "\ud800", "\udc00"]
        decoder = json.JSONDecoder()

        for index in range(500):
            value = "".join(generator.choice(alphabet) for _ in range(generator.randrange(40)))
            literal = json.dumps(value, ensure_ascii=bool(index % 2))
            self.assertEqual(read_string(literal), decoder.raw_decode(literal))
            # Мутации проверяют допустимые префиксы и неверные формы литералов.
            offset = generator.randrange(len(literal))
            mutations = [literal[:offset] + literal[offset + 1:],
                         literal[:offset] + "\\" + literal[offset:]]

            for mutation in mutations:
                if not mutation.startswith('"'):
                    continue

                try:
                    expected = decoder.raw_decode(mutation)
                except json.JSONDecodeError:
                    with self.assertRaises(StringLiteralError):
                        read_string(mutation)
                else:
                    self.assertEqual(read_string(mutation), expected)

    def test_lexer_positions_and_roundtrip_keep_string_contract(self):
        parser = Parser(Lexer())
        source = Source("strings.md", '# T {id="\\u0061bc"}\n'
                        'P: "\\ud83d\\ude00, \\b\\f\\n\\r\\t\\/\\\\\\\""\n')
        result = parser.parse_document(source)
        self.assertTrue(result.ok, result.diagnostics)
        self.assertEqual(result.tree.parts[0].annotation.items[0].value.text, "abc")
        value = result.tree.parts[0].properties[0].value.items[0]
        self.assertEqual(value.text, '😀, \b\f\n\r\t/\\"')
        self.assertEqual(value.span.location, (2, 4))
        reparsed = parser.parse_document(Source("again.md", Serializer().document(result.tree)))
        self.assertTrue(reparsed.ok, reparsed.diagnostics)
        self.assertEqual(reparsed.tree.parts[0].properties[0].value.items[0].text, value.text)
        invalid = parser.parse_document(Source("bad.md", '# T\nP: "\\u12XX"\n'))
        self.assertFalse(invalid.ok)
        self.assertEqual(invalid.diagnostics[0].code, "lex.invalid_string")
        self.assertEqual(invalid.diagnostics[0].span.location, (2, 6))

    def test_syntax_has_no_json_import(self):
        directory = Path(__file__).resolve().parents[1] / "core" / "syntax"

        for path in directory.glob("*.py"):
            with self.subTest(path=path.name):
                tree = ast.parse(path.read_text())
                imported = [alias.name.split(".")[0] for node in ast.walk(tree)
                            if isinstance(node, ast.Import) for alias in node.names]
                imported += [(node.module or "").split(".")[0] for node in ast.walk(tree)
                             if isinstance(node, ast.ImportFrom)]
                self.assertNotIn("json", imported)


if __name__ == "__main__":
    unittest.main()
