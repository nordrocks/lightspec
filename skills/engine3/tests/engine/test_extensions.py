"""Расширения и описания проверяются на собственных схемах движка."""

from copy import deepcopy
import unittest

from skills.engine3 import Serializer, Source
from skills.engine3.core.formats.descriptions import DescriptionLoader
from skills.engine3.core.formats.presentation import present_format
from skills.engine3.core.formats.extensions import extend_formats
from skills.engine3.tests.check_grammar import Grammar, GRAMMAR_PATH, accepts, analyze, token_terminals
from skills.engine3.core.syntax.lexer import LexMode
from skills.engine3.tests.support import EngineTestCase


BASE = '''{type=work}
state: enum(open, done)
# <text> {label=Root, identifiable, count=1, body=none}
## <text> {label=Unit, identifiable, extendable, count=1..*, body=required}
Status: state {count=1}
'''


def wrapper(section, block, metadata='', example='# Example {type=work}\n', content='Description.'):
    return f'''# Format

## {section}
{metadata}
```lightspec
{block}```

## Содержание

{content}

## Пример

```markdown
{example}```
'''


class ExtensionTests(EngineTestCase):
    def extension(self, text):
        result = self.parser.parse_extension(Source('unit.md', text))
        self.assertTrue(result.ok, result.diagnostics)
        return result.tree

    def test_additions_preserve_order_identity_source_positions_and_base_ast(self):
        base = self.schema(BASE)
        snapshot = deepcopy(base)
        added = self.extension('Note: text {count=1}\nState: work.state {count=0..1}\n')
        merged = extend_formats([base], [('UNIT', added)])
        self.assertTrue(merged.ok, merged.diagnostics)
        self.assertEqual(base, snapshot)
        self.assertEqual([prop.name.text for prop in merged.tree[0].parts[0].children[0].properties],
                         ['Status', 'Note', 'State'])
        compiled = self.compiler.compile([base], extensions=[('unit', added)])
        self.assertTrue(compiled.ok, compiled.diagnostics)
        unit = compiled.catalog.schemas['work'].root.children[0]
        self.assertTrue(unit.extendable)
        self.assertEqual(unit.properties[1].span.source.name, 'unit.md')
        reparsed = self.schema(Serializer().schema(merged.tree[0]))
        self.assertTrue(self.compiler.compile([reparsed]).ok)
        added.properties[0].name.text = 'Changed'
        self.assertEqual(unit.properties[1].name, 'Note')

    def test_extension_errors_never_publish_a_partial_catalog(self):
        base = self.schema(BASE)
        cases = [
            ([('missing', self.extension('Note: text {count=1}\n'))], 'schema.extension_target'),
            ([('unit', self.extension('Status: text {count=1}\n'))], 'schema.duplicate_property'),
            ([('unit', self.extension('Note: text {count=1}\nNote: text {count=1}\n'))], 'schema.duplicate_property'),
            ([('unit', self.extension('Note: state {count=1}\n'))], 'schema.extension_type'),
            ([('unit', self.extension('Note: ref(absent.Item) {count=1}\n'))], 'schema.reference_format'),
            ([('unit', self.extension('Note: text {count=1, extendable}\n'))], 'schema.unknown_annotation'),
        ]
        cases += [([('unit', self.extension(f'{name}: text {{count=1}}\n'))],
                   'schema.extension_service_property') for name in ('Source', 'Previous', 'Parent', 'Change')]
        added = self.extension('Note: text {count=1}\n')
        cases.append(([('unit', added), ('UNIT', added)], 'schema.extension_duplicate'))
        for extensions, code in cases:
            with self.subTest(code=code, extensions=extensions):
                result = self.compiler.compile([base], extensions=extensions)
                self.assertFalse(result.ok)
                self.assertIsNone(result.catalog)
                self.assertIn(code, {item.code for item in result.diagnostics})

    def test_target_requires_one_marked_label_and_flags_are_checked_semantically(self):
        added = self.extension('Note: text {count=1}\n')
        for text in (BASE.replace(', extendable', ''), BASE + '## Other {label=Unit, extendable, count=0..1, body=none}\n'):
            result = self.compiler.compile([self.schema(text)], extensions=[('unit', added)])
            self.assertIn('schema.extension_target', {item.code for item in result.diagnostics})
        for text in (BASE.replace('extendable,', 'extendable=true,'), BASE.replace('{type=work}', '{type=work, extendable}')):
            self.assertFalse(self.compiler.compile([self.schema(text)]).ok)

    def test_parser_and_ll1_extension_start_agree_and_keep_original_coordinates(self):
        grammar = Grammar.read(GRAMMAR_PATH.read_text())
        analysis = analyze(grammar, 'Extension')
        self.assertTrue(analysis.ok)
        examples = [('\nNote: text {count=1}\nRelated: list(ref(work.Unit)) {count=0..1}\n\n', True),
                    ('', False), ('\n', False), ('# Unit\nNote: text\n', False),
                    ('{type=work}\nNote: text\n', False), ('state: enum(a, b)\n', False),
                    ('Note: text\n\nOther: text\n', False), ('Note: ref(work.Unit)\n', True)]
        for text, expected in examples:
            with self.subTest(text=text):
                source = Source('extension.md', text)
                scanned = self.parser.lexer.scan(source, LexMode.SCHEMA)
                parsed = self.parser.parse_extension(source)
                predicted = scanned.ok and accepts(analysis, token_terminals(scanned.tokens))
                self.assertEqual(parsed.ok, predicted)
                self.assertEqual(parsed.ok, expected)
        source = Source('description.md', '# Intro\n\nNote: unknown {count=1}\n')
        extension = self.parser.parse_extension(source.span(source.text.index('Note:'))).tree
        result = self.compiler.compile([self.schema(BASE)], extensions=[('unit', extension)])
        diagnostic = next(item for item in result.diagnostics if item.code == 'schema.extension_type')
        self.assertEqual(diagnostic.span.location, (3, 1))
        self.assertIs(diagnostic.span.source, source)

    def test_description_metadata_sections_and_nonempty_blocks(self):
        loader = DescriptionLoader(self.parser)
        metadata = 'Purpose: "Meaning"\nPlacement: "specs/main/<topic>.md"\n'
        good = wrapper('Registry', BASE, metadata)
        self.assertTrue(loader.parse(Source('format.md', good)).ok)
        extension = wrapper('Extension', 'Note: text {count=1}\n')
        self.assertTrue(loader.parse(Source('unit.md', extension)).ok)
        invalid = [good.replace(metadata, ''), good.replace(metadata, metadata + 'Purpose: "duplicate"\n'),
                   good.replace('Purpose: "Meaning"', 'Purpose: Meaning'),
                   good.replace('Placement: "specs/main/<topic>.md"', 'Other: "value"'),
                   good.replace('```lightspec', '```plain'),
                   extension.replace('## Extension\n', '## Extension\nPurpose: "forbidden"\n'),
                   extension.replace('## Extension\n', '## Extension\nPlacement: "forbidden"\n'),
                   extension.replace('## Extension\n', '## Extension\nTarget: "work.Unit"\n')]
        for text in invalid:
            with self.subTest(text=text):
                result = loader.parse(Source('invalid.md', text))
                self.assertFalse(result.ok)
                self.assertIsNone(result.tree)

    def test_description_roles_and_definition_kind_do_not_depend_on_section_titles(self):
        loader = DescriptionLoader(self.parser)
        metadata = 'Purpose: "Meaning"\nPlacement: "specs/main/<topic>.md"\n'
        full = wrapper('Extension', BASE, metadata).replace('## Содержание', '## Guidance').replace(
            '## Пример', '## Working sample')
        extension = wrapper('Registry', 'Note: text {count=1}\n').replace(
            '## Содержание', '## Extra rules').replace('## Пример', '## Complete sample')
        base = loader.parse(Source('format.md', full))
        added = loader.parse(Source('unit.md', extension))
        self.assertTrue(base.ok, base.diagnostics)
        self.assertTrue(added.ok, added.diagnostics)
        self.assertIsNotNone(base.tree.schema)
        self.assertIsNone(base.tree.extension)
        self.assertIsNotNone(added.tree.extension)
        self.assertIsNone(added.tree.schema)
        self.assertIn('## Guidance', base.tree.body)
        self.assertIn('## Working sample', base.tree.body)
        self.assertIn('## Complete sample', added.tree.body)

    def test_arbitrary_markdown_is_preserved_and_extension_is_only_appended(self):
        loader = DescriptionLoader(self.parser)
        prefix = '## First\n\nKeep these spaces.  \n\n```markdown\nOnly a fragment, not a document.\n```\n\n'
        suffix = '## Last\n\n### Nested\n\nFinal prose.\n'
        full = '# Format\n\n' + prefix + '''## Anything
Purpose: "Meaning"
Placement: "specs/main/<topic>.md"

```lightspec
''' + BASE + '```\n\n' + suffix
        addition_body = '## Extra\n\n```python\nprint("unchanged")\n```\n\n## Another\n\nMore prose.\n'
        addition = '# Extension\n\n' + addition_body + '\n## Technical\n\n```lightspec\nNote: text {count=1}\n```\n'
        base = loader.parse(Source('format.md', full))
        added = loader.parse(Source('unit.md', addition))
        self.assertTrue(base.ok, base.diagnostics)
        self.assertTrue(added.ok, added.diagnostics)
        self.assertEqual(base.tree.body, (prefix + suffix).rstrip('\n'))
        self.assertEqual(added.tree.body, addition_body.rstrip('\n'))
        rendered = present_format(base.tree, [added.tree])
        self.assertIn(base.tree.body, rendered)
        self.assertTrue(rendered.endswith('\n\n' + added.tree.body + '\n'))
        self.assertNotIn('```lightspec', rendered)


if __name__ == '__main__':
    unittest.main()
