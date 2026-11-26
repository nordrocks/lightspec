"""Математическая проверка грамматики и сравнение её распознавателя с Parser."""

from __future__ import annotations

import json
from pathlib import Path
import unittest

from skills.engine3 import Lexer, Parser, Source, Span
from skills.engine3.core.models.syntax import CodeBlockSyntax
from skills.engine3.core.syntax.lexer import LexMode, LexResult, Token, TokenKind as K
from skills.engine3.tests.check_grammar import (
    END, EPSILON, GRAMMAR_PATH, REPORT_PATH, Grammar, accepts, analyze, report, token_terminals,
)


class AnalyzerTests(unittest.TestCase):
    def grammar(self, rules):
        return Grammar.read("%start S\n" + rules)

    def test_known_balanced_parentheses_grammar(self):
        analysis = analyze(self.grammar("S ::= '(' S ')' S | epsilon\n"), "S")
        self.assertTrue(analysis.ok)
        self.assertEqual(analysis.first["S"], {"(", EPSILON})
        self.assertEqual(analysis.follow["S"], {")", END})

        for stream in [[], ["(", ")"], ["(", "(", ")", ")", "(", ")"]]:
            self.assertTrue(accepts(analysis, stream))

        for stream in [[")"], ["("], ["(", ")", ")"]]:
            self.assertFalse(accepts(analysis, stream))

    def test_first_and_follow_through_nullable_sequences(self):
        analysis = analyze(self.grammar("S ::= A B C\nA ::= 'a' | epsilon\n"
                                        "B ::= 'b' | epsilon\nC ::= 'c' | epsilon\n"), "S")
        self.assertTrue(analysis.ok)
        self.assertEqual(analysis.first["S"], {"a", "b", "c", EPSILON})
        self.assertEqual(analysis.follow["A"], {"b", "c", END})
        self.assertEqual(analysis.follow["B"], {"c", END})
        self.assertEqual(analysis.follow["C"], {END})

    def test_detects_first_first_conflict(self):
        analysis = analyze(self.grammar("S ::= 'a' 'b' | 'a' 'c'\n"), "S")
        self.assertFalse(analysis.ok)
        self.assertEqual(analysis.conflicts, {("S", "a"): [1, 2]})

    def test_detects_first_follow_conflict(self):
        analysis = analyze(self.grammar("S ::= A 'a'\nA ::= 'a' | epsilon\n"), "S")
        self.assertFalse(analysis.ok)
        self.assertEqual(analysis.conflicts, {("A", "a"): [2, 3]})

    def test_detects_indirect_left_recursion_and_nonproductive_cycles(self):
        analysis = analyze(self.grammar("S ::= A 'x' | 'z'\nA ::= S | epsilon\n"), "S")
        self.assertEqual(analysis.left_recursive, {"S", "A"})
        self.assertFalse(analysis.ok)
        analysis = analyze(self.grammar("S ::= A\nA ::= A\n"), "S")
        self.assertEqual(analysis.nonproductive, {"S", "A"})
        self.assertFalse(analysis.ok)

    def test_rejects_undefined_and_malformed_grammar(self):
        for text in ["%start S\nS ::= Missing\n", "%start S\nS ::= 'x' |\n",
                     "%start Missing\nS ::= 'x'\n", "%start S\nS ::= epsilon 'x'\n"]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                Grammar.read(text)


class LanguageGrammarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.grammar = Grammar.read(GRAMMAR_PATH.read_text(encoding="utf-8"))
        cls.analyses = {LexMode.DOCUMENT: analyze(cls.grammar, "Document"),
                        LexMode.SCHEMA: analyze(cls.grammar, "Schema")}

    def test_both_starts_are_ll1_and_report_is_current(self):
        data = report(self.grammar)
        self.assertEqual(data["unreachable"], [])

        for analysis in self.analyses.values():
            self.assertTrue(analysis.ok)
            self.assertEqual(analysis.conflicts, {})
            self.assertFalse(analysis.left_recursive)
            self.assertFalse(analysis.nonproductive)

        self.assertEqual(data, json.loads(REPORT_PATH.read_text(encoding="utf-8")),
                         "Regenerate the report with --write-report")

    def assert_source_decision(self, text, mode, expected=None):
        source = Source("conformance.md", text)
        lexer = Lexer()
        scanned = lexer.scan(source, mode)
        parser = Parser(lexer)
        parsed = parser.parse_document(source) if mode == LexMode.DOCUMENT else parser.parse_schema(source)
        predicted = scanned.ok and accepts(self.analyses[mode], token_terminals(scanned.tokens))
        self.assertEqual(parsed.ok, predicted, (text, parsed.diagnostics))

        if expected is not None:
            self.assertEqual(predicted, expected, (text, scanned.diagnostics, parsed.diagnostics))

    def test_contextual_keywords_keep_symbol_roles(self):
        self.assert_source_decision(
            '# ref {label=list, identifiable, id="abc", body=enum}\n'
            'ref: list, enum, ref\nwhen: "ordinary property"\n', LexMode.DOCUMENT, True)
        self.assert_source_decision(
            '{type=ref}\nref: enum(ref, list, enum)\n# <text> {label=enum}\n'
            'list: enum\nref: list(ref(ref.ref, list.enum))\n', LexMode.SCHEMA, True)

        for expression in ["ref", "list", "ref.text", "list.text", "text(ref)"]:
            self.assert_source_decision('{type=x}\n# T\nP: ' + expression + '\n', LexMode.SCHEMA, False)

    def test_source_corpus_matches_both_parsers(self):
        documents = [
            '# T\n', '\n \t\n### T', '# T {identifiable, id="abc", x=0 .. *, y=T:a | b}\n',
            '# T\nP: "a,b", [a,b](ref:bad-id)\n\nP: text in body\n',
            '# T\n\n```python\n# code\n```\n## Child\n',
            '# T {}\n', '# T {a=1,}\n', '# T {x=Type:a|}\n', '# T\nP: "x"{a}\n',
            '# T\nP: "x"\t{a}\n', '# T \t {a}\n', '# T\nP: bare words\n',
            '# T\nP: 1\n', '# T\nP: a,\n', '# T\nNo separator\n',
            '# T\n\n```\n# swallowed\n', '', '\n', '{type=x}\n# T\n',
        ]
        schemas = [
            '{type=x}\n# T\n', '\n{ type = "x" }\n\ns:enum(a,b)\n# T\nP: text\n',
            '{type=x}\ns:enum(a,a)\ns:enum(b)\n# T {unknown}\nP:unknown.Type\n',
            '{type=x}\n# T\nP: list(ref(a.B, c.D)) {count=0..1, when=Type:a|b}\n',
            '{type=x}\n# T\nP: ref(a.B)\n\n## U\n',
            '{type=x}\ns:enum("a")\n# T\n', '{type=x}\ns:enum()\n# T\n',
            '{type=x}\ns:enum(a,)\n# T\n', '{type=x}\n# T\n\nP:text\n',
            '{type=x}\n# T\nP:enum(a)\n', '{type=x}\n# T\nP:list(text)\n',
            '{type=x}\n# T\nP:list(list(ref(x)))\n', '{type=x}\n# T\nP:x.y.z\n',
            '{type=x}\n# T\n\nprose\n', '{type=x}\n', '# T\n', '',
        ]
        fixtures = Path(__file__).parent / "fixtures"
        documents.extend((fixtures / name).read_text() for name in ["document.md", "delta.md"])
        schemas.append((fixtures / "format.md").read_text())

        for mode, examples in [(LexMode.DOCUMENT, documents), (LexMode.SCHEMA, schemas)]:
            for text in examples:
                with self.subTest(mode=mode, text=text):
                    self.assert_source_decision(text, mode)

    def test_agreed_registry_spans_match_table(self):
        project = Path(__file__).resolve().parents[3]
        parser = Parser(Lexer())

        def parts(nodes):
            for node in nodes:
                yield node
                yield from parts(node.children)

        for name in ["spec", "plan", "testrun", "contracts"]:
            with self.subTest(name=name):
                path = project / "engine2g" / f"02-{name}-prototype.md"
                outer = Source(path.name, path.read_text())
                scanned = Lexer().scan(outer)
                self.assertTrue(scanned.ok)
                self.assertTrue(accepts(self.analyses[LexMode.DOCUMENT], token_terminals(scanned.tokens)))
                document = parser.parse_document(outer).tree
                registry = next(node for node in parts(document.parts) if node.title.text == "Registry")
                block = next(item for item in registry.body
                             if isinstance(item, CodeBlockSyntax) and item.info == "lightspec")
                scanned = Lexer().scan(block.content_span, LexMode.SCHEMA)
                self.assertTrue(scanned.ok)
                self.assertTrue(accepts(self.analyses[LexMode.SCHEMA], token_terminals(scanned.tokens)))

    def test_token_mutations_match_handwritten_parser(self):
        """Проверить решения грамматики независимо от генерации исходников и лексера."""
        seeds = {
            LexMode.DOCUMENT: '# T {identifiable, count=0..1, when=T:a|b}\n'
                              'P: "s", x, [x](ref:x)\n\nbody\n## U\n',
            LexMode.SCHEMA: '{type=x}\ns:enum(a,b)\n# T {label=H}\n'
                            'P:list(ref(a.B, c)) {count=1}\n',
        }
        representatives = []

        for mode, text in seeds.items():
            for token in Lexer().scan(Source("seed", text), mode).tokens:
                if token.kind not in (K.HWS, K.EOF):
                    key = (token.kind, token.value if token.kind == K.SYMBOL else None)

                    if key not in [item[0] for item in representatives]:
                        representatives.append((key, token))

        class ReplayLexer:
            def __init__(self, tokens):
                self.tokens = tokens

            def scan(self, source, mode):
                return LexResult(self.tokens)

        checked = 0

        for mode, text in seeds.items():
            seed = [token for token in Lexer().scan(Source("seed", text), mode).tokens if token.kind != K.HWS]
            mutations = [seed]

            for index in range(len(seed) - 1):
                mutations.append(seed[:index] + seed[index + 1:])

                for _, token in representatives:
                    mutations.append(seed[:index] + [token] + seed[index:])
                    mutations.append(seed[:index] + [token] + seed[index + 1:])

            for mutation in mutations:
                source = Source("tokens", " " * (len(mutation) * 2))
                tokens = [Token(token.kind,
                                Span(source, index * 2, index * 2 + (token.kind != K.EOF)), token.value)
                          for index, token in enumerate(mutation)]
                parser = Parser(ReplayLexer(tokens))
                parsed = parser.parse_document(source) if mode == LexMode.DOCUMENT else parser.parse_schema(source)
                predicted = accepts(self.analyses[mode], token_terminals(tokens))
                self.assertEqual(parsed.ok, predicted, (mode, token_terminals(tokens), parsed.diagnostics))
                checked += 1

        self.assertGreater(checked, 5000)


if __name__ == "__main__":
    unittest.main()
