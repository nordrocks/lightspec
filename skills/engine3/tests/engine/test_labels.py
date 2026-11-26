"""Общие цели ref/doc, сохранение идентичности содержания и корректная запись."""

from __future__ import annotations

from copy import deepcopy
import unittest

from skills.engine3 import Serializer
from skills.engine3.core.models.syntax import TextSyntax
from skills.engine3.core.workspace.content import own_content_hash
from skills.engine3.core.workspace.labels import synchronized
from skills.engine3.tests.engine import test_workspace as examples


class LabelTests(examples.WorkspaceTestCase):
    def test_ref_and_doc_labels_update_recursively_without_mutation_or_source_changes(self):
        workspace = self.graph()
        view = workspace.views["main"]
        old = view.objects[examples.ROOT].document.tree
        before = deepcopy(old)
        updated = synchronized(old, view)
        text = Serializer().document(updated)
        self.assertIn(f'[Guide](doc:{examples.ROOT})', text)
        self.assertEqual(old, before)
        self.assertEqual(own_content_hash(old.parts[0]), own_content_hash(updated.parts[0]))
        built = self.builder.build([self.origin, examples.DocumentInput("updated.md", updated)])
        self.assertTrue(built.ok, built.diagnostics)

        for identifier in (examples.ROOT, examples.ONE, examples.TWO):
            self.assertEqual(built.workspace.views["main"].objects[identifier].source, examples.FEATURE_A)

    def test_special_titles_nested_labels_and_code_round_trip_and_are_idempotent(self):
        title = 'Guide [x] \\ path `tick`'
        guide = self.plain(title=title)
        guide.tree.parts[0].body[0].text += f'''
[nested [old] with `]`](doc:{examples.ROOT})
[second](doc:{examples.ROOT})
`[code](doc:bad)`
``code ` [example](doc:bad)``
\\[escaped](doc:bad)
![image](doc:bad)
[external](https://example.com/[example](doc:bad))
'''
        # Разбор полного исходника отделяет блоки кода от обычного текста.
        raw = Serializer().document(guide.tree) + '\n```md\n[example](doc:bad)\n```\n'
        guide = self.document(guide.path, raw)
        built = self.builder.build([self.origin, guide])
        self.assertTrue(built.ok, built.diagnostics)
        view = built.workspace.views["main"]
        first = Serializer().document(synchronized(guide.tree, view))
        reparsed = self.document(guide.path, first)
        checked = self.builder.build([self.origin, reparsed])
        self.assertTrue(checked.ok, checked.diagnostics)
        self.assertEqual(len(checked.workspace.views["main"].navigation), 2)
        self.assertIn(r'\[x\]', first)
        self.assertIn(r'\`tick\`', first)

        for literal in ('`[code](doc:bad)`', r'\[escaped](doc:bad)', '![image](doc:bad)',
                        '[external](https://example.com/[example](doc:bad))', '```md\n[example](doc:bad)\n```'):
            self.assertIn(literal, first)

        self.assertEqual(first, Serializer().document(synchronized(reparsed.tree, checked.workspace.views["main"])))

    def test_doc_rewriting_also_works_for_generated_fragments_without_source_positions(self):
        view = self.graph().views["main"]
        tree = deepcopy(view.objects[examples.ROOT].document.tree)
        tree.parts[0].body = [TextSyntax(f'See [first](doc:{examples.ROOT}) and [second](doc:{examples.ROOT}).')]
        updated = synchronized(tree, view)
        self.assertEqual(updated.parts[0].body[0].text,
                         f'See [Guide](doc:{examples.ROOT}) and [Guide](doc:{examples.ROOT}).')
        self.assertIsNone(updated.parts[0].body[0].span)


if __name__ == "__main__":
    unittest.main()
