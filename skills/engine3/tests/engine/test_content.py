"""Сравнение собственного содержания с учётом независимых границ объектов."""

from __future__ import annotations

from copy import deepcopy
import unittest

from skills.engine3 import Lexer, Parser, Source
from skills.engine3.core.workspace.content import own_content_hash


class OwnContentTests(unittest.TestCase):
    def part(self, text):
        parsed = Parser(Lexer()).parse_document(Source("content.md", text))
        self.assertTrue(parsed.ok, parsed.diagnostics)

        return parsed.tree.parts[0]

    def test_same_content_with_different_metadata_layout_and_independent_children(self):
        old = self.part('''# API {type=contract, id="0000000000000001"}
Source: [Old](ref:00000000000000a1)
Type: operation
Input: [Old label](ref:0000000000000002)

Own body.

## Group

Own group.

### Child {id="0000000000000002"}

Independent body.
''')
        new = self.part('''# API {type=contract, id="0000000000000003"}
Input: [New label](ref:0000000000000002)
Previous: [Old](ref:00000000000000a1)
Change: MODIFIED
Parent: [Parent](ref:0000000000000004)
Type: operation
Source: [New](ref:00000000000000b1)

Own body.
## Group

Own group.
'''.replace("\n", "\r\n"))
        before = deepcopy(old)
        self.assertEqual(own_content_hash(old), own_content_hash(new))
        self.assertEqual(old, before)

    def test_authored_changes_are_detected(self):
        text = '''# API
Type: operation
Input: [Target](ref:0000000000000002), [Other](ref:0000000000000003)

Own body.

## Format

JSON.
'''
        original = own_content_hash(self.part(text))

        for old, new in [("# API", "# Renamed"), ("operation", "event"),
                         ("0000000000000002", "0000000000000004"),
                         ("Own body.", "New body."), ("JSON.", "XML."),
                         ("## Format", "## Notes"),
                         ("0000000000000002), [Other](ref:0000000000000003",
                          "0000000000000003), [Other](ref:0000000000000002")]:
            with self.subTest(change=new):
                self.assertNotEqual(original, own_content_hash(self.part(text.replace(old, new))))

    def test_markdown_and_code_whitespace_inside_body_remains_significant(self):
        text = "# API\n\nLine  \nnext\n\n```python\n  code\n\n```\n"
        original = own_content_hash(self.part(text))

        for old, new in [("Line  ", "Line"), ("  code", " code"), ("code\n\n", "code\n")]:
            with self.subTest(change=new):
                self.assertNotEqual(original, own_content_hash(self.part(text.replace(old, new))))

    def test_doc_labels_are_derived_but_addresses_and_surrounding_markdown_are_content(self):
        text = '# API\n\nSee [old [nested]](doc:0000000000000001) and [other](doc:0000000000000002).\n'
        original = own_content_hash(self.part(text))
        new = text.replace("old [nested]", "new \\[label\\] with `code`").replace("[other]", "[renamed]")
        self.assertEqual(original, own_content_hash(self.part(new)))

        for old, new in [("0000000000000001", "0000000000000003"), ("See", "Read"), (" and ", " or ")]:
            with self.subTest(change=new):
                self.assertNotEqual(original, own_content_hash(self.part(text.replace(old, new))))

    def test_doc_literals_in_code_images_and_escaped_links_remain_content(self):
        for body in ['`[old](doc:0000000000000001)`', '![old](doc:0000000000000001)',
                     '\\[old](doc:0000000000000001)', '```md\n[old](doc:0000000000000001)\n```']:
            with self.subTest(body=body):
                text = '# API\n\n' + body + '\n'
                self.assertNotEqual(own_content_hash(self.part(text)), own_content_hash(self.part(text.replace("old", "new"))))


if __name__ == "__main__":
    unittest.main()
