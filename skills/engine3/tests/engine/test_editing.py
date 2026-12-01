"""Описание в Registry, локальные подсказки и независимость от имён разделов."""
import unittest

from skills.engine3.core.editing import DocumentEditor, EditError, strip_guidance
from skills.engine3.core.formats import DocumentValidator, SchemaCompiler
from skills.engine3.core.models.common import Source
from skills.engine3.core.syntax import Lexer, Parser, Serializer


class EditingGuidanceTests(unittest.TestCase):
    def setUp(self):
        self.parser = Parser(Lexer())

    def test_comments_belong_to_parts_and_properties_and_survive_schema_roundtrip(self):
        text = '''{type=custom}
# <text> {label=Root, identifiable, count=1, body=none}
<!-- Общее правило. -->
Choice: text {count=0..1}
<!-- Пояснение поля. -->

## Звёзды {label=Stars, count=1, body=required}
<!-- Особое содержание звёзд. -->

## Луна {label=Moon, count=0..1, body=required}
<!-- Необязательный раздел. -->
'''
        parsed = self.parser.parse_schema(Source('registry', text))
        self.assertTrue(parsed.ok, parsed.diagnostics)
        compiled = SchemaCompiler().compile([parsed.tree])
        self.assertTrue(compiled.ok, compiled.diagnostics)
        schema = compiled.catalog.schemas['custom']
        self.assertIn('Общее правило', schema.root.description)
        self.assertIn('Пояснение поля', schema.root.properties[0].description)
        self.assertIn('Особое содержание', schema.root.children[0].description)
        rendered = Serializer().schema(parsed.tree)
        reparsed = self.parser.parse_schema(Source('roundtrip', rendered))
        self.assertTrue(reparsed.ok, reparsed.diagnostics)
        recompiled = SchemaCompiler().compile([reparsed.tree])
        self.assertEqual(recompiled.catalog.schemas['custom'].root.description, schema.root.description)
        editor = DocumentEditor(DocumentValidator(compiled.catalog))
        skeleton = editor.skeleton('custom', 'Custom document', set())
        guided = editor.guided(skeleton)
        self.assertIn('## Звёзды', guided)
        self.assertIn('## Луна', guided)
        self.assertIn('Choice', guided)
        self.assertIn('Пояснение поля', guided)
        self.assertIn('Особое содержание', guided)
        clean = editor.parse(Source('document', guided))
        self.assertEqual([p.title.text for p in clean.parts[0].children], ['Звёзды'])
        self.assertEqual(clean.parts[0].properties, [])
        self.assertNotIn('lightspec:guide', Serializer().document(clean))

    def test_hint_stripping_preserves_user_comments_fenced_examples_and_property_like_body(self):
        text = '''# T

<!-- A meaningful user comment -->

```markdown
<!-- lightspec:guide
## This is code
-->
```

<!-- lightspec:guide
## This is a suggestion
-->

Status: prose in the body
'''
        clean = strip_guidance(text)
        self.assertIn('A meaningful user comment', clean)
        self.assertIn('## This is code', clean)
        self.assertNotIn('## This is a suggestion', clean)
        self.assertIn('Status: prose', clean)
        with self.assertRaises(EditError):
            strip_guidance('# T\n\n<!-- lightspec:guide\nUnfinished')
