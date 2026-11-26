"""Сквозные проверки индексов, разрешения ссылок и запросов выбранного состояния."""

from __future__ import annotations

from dataclasses import replace
import unittest
from unittest.mock import patch

from skills.engine3 import (
    DocumentFactory, DocumentValidator, Lexer, Parser, QueryError, SchemaCompiler, Serializer,
    Source, WorkspaceBuilder, WorkspaceQueries,
)
from skills.engine3.core.models.formats import PartInput
from skills.engine3.core.models.workspace import DocumentInput, HistoryInput, IdentityDeclaration
from skills.engine3.tests import test_formats as format_tests


ROOT = "0000000000000001"
ONE = "0000000000000002"
TWO = "0000000000000003"
THREE = "0000000000000004"
FEATURE_A = "00000000000000a1"
FEATURE_B = "00000000000000b1"
FEATURE_C = "00000000000000c1"
SPEC = """{type=spec}
# <text> {label=Header, identifiable, count=1, body=none}
"""
DOCS = """{type=docs}
# <text> {label=Header, identifiable, count=1, body=optional}
Source: ref(spec) {count=0..1}
Related: list(ref(docs, docs.Item)) {count=0..1}

## <text> {label=Item, identifiable, count=0..*, body=required}
Source: ref(spec) {count=0..1}
Related: list(ref(docs.Item)) {count=0..1}

### <text> {label=Scenario, count=0..*, body=optional}
Contracts: list(ref(docs.Item)) {count=0..1}
"""


class WorkspaceTestCase(unittest.TestCase):
    """Реальные Parser и SchemaCompiler вместо подмены проверенных деревьев."""

    def setUp(self):
        self.parser = Parser(Lexer())
        definitions = [self.parser.parse_schema(Source("registry", value)).tree for value in (SPEC, DOCS)]
        compiled = SchemaCompiler().compile(definitions)
        self.assertTrue(compiled.ok, compiled.diagnostics)
        self.builder = WorkspaceBuilder(DocumentValidator(compiled.catalog))
        self.origin = self.document("archive/a/spec.md", f'# Origin {{type=spec, id="{FEATURE_A}"}}\n')

    def document(self, path, text):
        result = self.parser.parse_document(Source(path, text))
        self.assertTrue(result.ok, [str(item) for item in result.diagnostics])
        return DocumentInput(path, result.tree)

    def plain(self, *, title="Guide", source=FEATURE_A, item_title="one", item_source=FEATURE_A):
        return self.document("main/guide.md", f"""# {title} {{type=docs, id="{ROOT}"}}
Source: [Origin](ref:{source})

Root description.

## {item_title} {{id="{ONE}"}}
Source: [Origin](ref:{item_source})

Item description.
""")

    def graph(self):
        guide = self.document("main/guide.md", f"""# Guide {{type=docs, id="{ROOT}"}}
Source: [Origin](ref:{FEATURE_A})
Related: [two](ref:{TWO})

Root description.

## one {{id="{ONE}"}}
Source: [Origin](ref:{FEATURE_A})
Related: [two](ref:{TWO})

Hiddenneedle appears only in this independent child.

### Scenario
Contracts: [two](ref:{TWO})

Подробнее [авторская подпись](doc:{ROOT}).

## two {{id="{TWO}"}}
Source: [Origin](ref:{FEATURE_A})
Related: [one](ref:{ONE})

Other description.
""")
        result = self.builder.build([guide, self.origin])
        self.assertTrue(result.ok, [str(item) for item in result.diagnostics])
        return result.workspace

    def assert_codes(self, result, *expected):
        self.assertFalse(result.ok)
        self.assertIsNone(result.workspace)
        self.assertEqual({item.code for item in result.diagnostics}, set(expected),
                         [str(item) for item in result.diagnostics])


class WorkspaceBuildTests(WorkspaceTestCase):
    def test_graph_keeps_schema_context_and_nearest_identified_owner(self):
        workspace = self.graph()
        view = workspace.views["main"]
        self.assertEqual(set(view.objects), {ROOT, ONE, TWO, FEATURE_A})
        self.assertEqual(len(view.relations), 7)
        scenario = next(relation for relation in view.relations if relation.schema.label == "Scenario")
        self.assertEqual(scenario.source.identifier, ONE)
        self.assertEqual(scenario.target.identifier, TWO)
        self.assertEqual(scenario.property_key, "docs.Scenario.Contracts")
        self.assertEqual(scenario.owner.title.text, "Scenario")
        self.assertEqual(scenario.value.span.location[0], 14)
        self.assertEqual(scenario.source.heading_path, ("Guide", "one"))
        self.assertEqual(view.objects[ONE].parent_id, ROOT)
        self.assertEqual(len(view.navigation), 1)
        self.assertEqual(view.objects[ONE].source, FEATURE_A)

    def test_reference_target_type_is_checked_for_part_and_whole_document(self):
        guide = self.plain()
        original = Serializer().document(guide.tree)
        # Item.Related разрешает Item, а не корень docs.
        bad = original.replace(f"## one {{id=\"{ONE}\"}}\n", f"## one {{id=\"{ONE}\"}}\nRelated: [Guide](ref:{ROOT})\n")
        # Строгий порядок: Source прежде Related.
        bad = bad.replace(f"Related: [Guide](ref:{ROOT})\nSource: [Origin](ref:{FEATURE_A})", f"Source: [Origin](ref:{FEATURE_A})\nRelated: [Guide](ref:{ROOT})")
        self.assert_codes(self.builder.build([self.origin, self.document("main/guide.md", bad)]), "workspace.reference_type")
        wrong_source = original.replace(f"ref:{FEATURE_A}", f"ref:{ONE}")
        self.assert_codes(self.builder.build([self.origin, self.document("main/guide.md", wrong_source)]), "workspace.reference_type")

    def test_history_does_not_make_a_removed_target_live(self):
        guide = self.plain()
        value = Serializer().document(guide.tree).replace("Root description.", f"[gone](doc:{THREE})")
        declarations = [IdentityDeclaration(THREE, "ADDED", FEATURE_A),
                        IdentityDeclaration(THREE, "REMOVED", FEATURE_B, FEATURE_A)]
        self.assert_codes(self.builder.build([self.origin, self.document(guide.path, value)], declarations=declarations),
                          "workspace.navigation_missing")
        value = Serializer().document(guide.tree).replace("\n\nRoot description.", f"\nRelated: [gone](ref:{THREE})\n\nRoot description.", 1)
        self.assert_codes(self.builder.build([self.origin, self.document(guide.path, value)], declarations=declarations),
                          "workspace.reference_missing")

    def test_target_in_another_view_is_not_visible(self):
        main = self.plain()
        main_text = Serializer().document(main.tree).replace("\n\nRoot description.", f"\nRelated: [future](ref:{TWO})\n\nRoot description.", 1)
        future = self.document("main/future.md", f'# future {{type=docs, id="{TWO}"}}\n')
        self.assert_codes(self.builder.build([self.origin, self.document(main.path, main_text)],
                                            views={FEATURE_B: [self.origin, future]}), "workspace.reference_missing")

    def test_stale_labels_are_reported_without_mutation_or_loss_of_the_edge(self):
        guide = self.plain()
        value = Serializer().document(guide.tree).replace("[Origin]", "[Old title]")
        guide = self.document(guide.path, value)
        result = self.builder.build([self.origin, guide])
        self.assertTrue(result.ok, result.diagnostics)
        updates = result.workspace.views["main"].label_updates
        self.assertEqual(len(updates), 2)
        self.assertEqual({item.expected for item in updates}, {"Origin"})
        self.assertEqual(len(result.workspace.views["main"].relations), 2)
        self.assertEqual(Serializer().document(guide.tree), value)

    def test_invalid_documents_paths_and_in_view_id_repetition_block_publication(self):
        plain = self.plain()
        same_id = self.document("main/other.md", f'# Other {{type=docs, id="{ROOT}"}}\n')
        self.assert_codes(self.builder.build([self.origin, plain, same_id]), "workspace.duplicate_id")
        self.assert_codes(self.builder.build([self.origin, plain, plain]), "workspace.duplicate_path")
        self.assert_codes(self.builder.build([], views={"main": []}), "workspace.view_name")
        self.assert_codes(self.builder.build([], views={"unknown": []}), "workspace.view_id")
        bad = self.document("invalid.md", '# Invalid {type=docs, id="bad"}\n')
        self.assert_codes(self.builder.build([bad]), "doc.invalid_id")

    def test_build_order_does_not_change_objects_relations_or_search_order(self):
        plain = self.plain()
        one = self.builder.build([plain, self.origin]).workspace
        two = self.builder.build([self.origin, plain]).workspace
        self.assertEqual(list(one.views["main"].objects), list(two.views["main"].objects))
        self.assertEqual([item.property_key for item in one.views["main"].relations],
                         [item.property_key for item in two.views["main"].relations])
        self.assertEqual([item.object.identifier for item in WorkspaceQueries(one, "main").search("").items],
                         [item.object.identifier for item in WorkspaceQueries(two, "main").search("").items])


class IdentityTests(WorkspaceTestCase):
    def test_versions_merge_by_provenance_without_updating_parent_version(self):
        main = self.plain()
        changed = self.plain(item_title="renamed", item_source=FEATURE_B)
        feature = self.document("new/b/spec.md", f'# Change {{type=spec, id="{FEATURE_B}"}}\n')
        before = Serializer().document(main.tree)
        history = [IdentityDeclaration(ONE, "ADDED", FEATURE_A),
                   IdentityDeclaration(ONE, "MODIFIED", FEATURE_B, FEATURE_A)]
        result = self.builder.build([self.origin, main], views={FEATURE_B: [feature, changed, self.origin]}, declarations=history)
        self.assertTrue(result.ok, [str(item) for item in result.diagnostics])
        workspace = result.workspace
        self.assertEqual(WorkspaceQueries(workspace, "main").get(ONE).object.title, "one")
        self.assertEqual(WorkspaceQueries(workspace, FEATURE_B).get(ONE).object.title, "renamed")
        self.assertEqual(len(workspace.ids.occurrences[ONE]), 2)
        self.assertEqual(Serializer().document(main.tree), before)
        # История не подтверждает версию B без связи previous с A.
        unproven = self.builder.build([self.origin, main], views={FEATURE_B: [feature, changed, self.origin]})
        self.assert_codes(unproven, "workspace.identity_unproven")

    def test_independent_creations_are_collisions_even_if_only_history_remains(self):
        source = Source("history.md", "one\ntwo\n")
        declarations = [IdentityDeclaration(ONE, "ADDED", FEATURE_A, span=source.span(0, 3)),
                        IdentityDeclaration(ONE, "ADDED", FEATURE_B, span=source.span(4, 7))]
        result = self.builder.build([], declarations=declarations)
        self.assert_codes(result, "workspace.id_collision")
        self.assertEqual(result.diagnostics[0].related, (source.span(0, 3),))

    def test_removed_ids_remain_occupied_and_reference_only_ids_are_not_declarations(self):
        result = self.builder.build([], declarations=[IdentityDeclaration(ONE, "ADDED", FEATURE_A),
            IdentityDeclaration(ONE, "REMOVED", FEATURE_B, FEATURE_A)])
        self.assertTrue(result.ok, result.diagnostics)
        self.assertEqual(result.workspace.ids.occupied_ids, {ONE})
        self.assertNotIn(FEATURE_A, result.workspace.ids.occupied_ids)
        self.assertNotIn(FEATURE_B, result.workspace.ids.occupied_ids)
        self.assertEqual(result.workspace.views["main"].objects, {})

    def test_history_links_are_load_order_independent_and_cycles_are_rejected(self):
        history = [IdentityDeclaration(ONE, "ADDED", FEATURE_A),
                   IdentityDeclaration(ONE, "MODIFIED", FEATURE_B, FEATURE_A),
                   IdentityDeclaration(ONE, "MOVE", FEATURE_C, FEATURE_B)]
        result = self.builder.build([], declarations=reversed(history))
        self.assertTrue(result.ok, result.diagnostics)
        cyclic = [IdentityDeclaration(ONE, "MODIFIED", FEATURE_A, FEATURE_B),
                  IdentityDeclaration(ONE, "MOVE", FEATURE_B, FEATURE_A)]
        self.assert_codes(self.builder.build([], declarations=cyclic), "workspace.history_cycle")

    def test_one_source_cannot_hide_a_changed_own_version_but_labels_are_derived(self):
        main = self.plain()
        changed = self.plain(item_title="renamed")
        self.assert_codes(self.builder.build([self.origin, main], views={FEATURE_B: [self.origin, changed]}),
                          "workspace.version_content")
        value = Serializer().document(main.tree).replace("[Origin]", "[Old label]")
        changed = self.document(main.path, value)
        result = self.builder.build([self.origin, main], views={FEATURE_B: [self.origin, changed]})
        self.assertTrue(result.ok, result.diagnostics)

    def test_unversioned_distinct_objects_are_not_merged_by_title_or_path(self):
        copy = self.document(self.origin.path, Serializer().document(self.origin.tree))
        self.assert_codes(self.builder.build([self.origin], views={FEATURE_B: [copy]}), "workspace.identity_unproven")
        self.assertTrue(self.builder.build([self.origin], views={FEATURE_B: [self.origin]}).ok)
        self.assert_codes(self.builder.build([self.origin], declarations=[
            IdentityDeclaration(FEATURE_A, "ADDED", FEATURE_B)]), "workspace.identity_unproven")

    def test_bad_history_shape_and_repeated_versions_have_diagnostics(self):
        for records, code in [
            ([IdentityDeclaration("bad", "ADDED", FEATURE_A)], "workspace.history_id"),
            ([IdentityDeclaration(ONE, "ADDED", FEATURE_A, FEATURE_B)], "workspace.history_previous"),
            ([IdentityDeclaration(ONE, "MODIFIED", FEATURE_B)], "workspace.history_previous"),
            ([IdentityDeclaration(ONE, "MODIFIED", FEATURE_B, FEATURE_A),
              IdentityDeclaration(ONE, "MOVE", FEATURE_B, FEATURE_A)], "workspace.duplicate_version"),
        ]:
            with self.subTest(code=code):
                self.assert_codes(self.builder.build([], declarations=records), code)

    def test_raw_history_records_supply_provenance_and_keep_original_trees(self):
        added = self.document("archive/a/change.md", f"""## one {{id="{ONE}"}}
Change: ADDED
Source: [Origin](ref:{FEATURE_A})
""")
        changed_record = self.document("new/b/change.md", f"""## renamed {{id="{ONE}"}}
Change: MODIFIED
Previous: [Origin](ref:{FEATURE_A})
Source: [Change](ref:{FEATURE_B})
""")
        spec_b = self.document("new/b/spec.md", f'# Change {{type=spec, id="{FEATURE_B}"}}\n')
        history = [HistoryInput(FEATURE_A, added), HistoryInput(FEATURE_B, changed_record)]
        result = self.builder.build([self.origin, self.plain()],
            views={FEATURE_B: [self.origin, spec_b, self.plain(item_title="renamed", item_source=FEATURE_B)]},
            history=history)
        self.assertTrue(result.ok, [str(item) for item in result.diagnostics])
        self.assertEqual(result.workspace.history, tuple(history))
        self.assertEqual(len(result.workspace.ids.declarations[ONE]), 2)
        self.assertIs(result.workspace.ids.declarations[ONE][0].span.source, added.tree.source)

    def test_minimal_removed_history_reserves_ids_for_future_creation(self):
        removed = self.document("archive/b/change.md", f"""### removed {{id="{ONE}"}}
Change: REMOVED
Previous: [Origin](ref:{FEATURE_A})
""")
        result = self.builder.build([], history=[HistoryInput(FEATURE_B, removed)])
        self.assertTrue(result.ok, result.diagnostics)
        self.assertIn(ONE, result.workspace.ids.occupied_ids)
        factory = DocumentFactory(self.builder.validator, self.parser)
        with patch("skills.engine3.core.identifiers.secrets.randbits", side_effect=[2, 5]):
            created = factory.create("docs", PartInput("Header", "new"), result.workspace.ids.occupied_ids)
        self.assertTrue(created.ok)
        self.assertEqual(created.ids, ("0000000000000005",))

    def test_invalid_history_identity_fields_are_not_guessed(self):
        for body, code in [
            (f"Change: MOVE\nPrevious: [A](ref:{FEATURE_A})\n", "workspace.history_source"),
            (f"Change: ADDED\nSource: [wrong](ref:{FEATURE_B})\n", "workspace.history_source"),
            (f"Change: REMOVED\nSource: [A](ref:{FEATURE_A})\nPrevious: [A](ref:{FEATURE_A})\n", "workspace.history_source"),
            (f"Change: ADDED\nChange: ADDED\nSource: [A](ref:{FEATURE_A})\n", "workspace.history_field"),
            (f"Source: [A](ref:{FEATURE_A})\n", "workspace.history_change"),
        ]:
            with self.subTest(code=code):
                document = self.document("history.md", f'## one {{id="{ONE}"}}\n' + body)
                self.assert_codes(self.builder.build([], history=[HistoryInput(FEATURE_A, document)]), code)

    def test_same_history_path_cannot_be_loaded_twice(self):
        document = self.document("history.md", f'## one {{id="{ONE}"}}\nChange: REMOVED\nPrevious: [A](ref:{FEATURE_A})\n')
        entry = HistoryInput(FEATURE_B, document)
        self.assert_codes(self.builder.build([], history=[entry, entry]), "workspace.duplicate_history")


class NavigationTests(WorkspaceTestCase):
    def test_doc_links_skip_code_escapes_and_images_and_preserve_author_labels(self):
        guide = self.document("main/guide.md", f"""# Guide {{type=docs, id="{ROOT}"}}

[Авторская [подпись]](doc:{ROOT})
`[example](doc:bad)`
``code ` [example](doc:bad)``
`multiline
[example](doc:bad)`
\\[escaped](doc:bad)
![image](doc:bad)

```markdown
[example](doc:bad)
```
""")
        result = self.builder.build([guide])
        self.assertTrue(result.ok, result.diagnostics)
        view = result.workspace.views["main"]
        self.assertEqual(len(view.navigation), 1)
        self.assertEqual(view.navigation[0].label, "Авторская [подпись]")
        self.assertEqual(view.navigation[0].span.location, (3, 1))
        self.assertFalse(view.relations)

    def test_navigation_checks_id_and_document_role_with_original_positions(self):
        for address, code in [("bad", "workspace.navigation_id"),
                              (THREE, "workspace.navigation_missing"),
                              (ONE, "workspace.navigation_type")]:
            guide = self.plain()
            value = Serializer().document(guide.tree).replace("Root description.", f"See [link](doc:{address}).")
            result = self.builder.build([self.origin, self.document(guide.path, value)])
            self.assert_codes(result, code)
            self.assertEqual(result.diagnostics[0].span.location, (4, 5))

    def test_unmatched_backticks_do_not_hide_a_real_link(self):
        guide = self.document("main/guide.md", f'# Guide {{type=docs, id="{ROOT}"}}\n\n`literal [link](doc:bad)\n')
        self.assert_codes(self.builder.build([guide]), "workspace.navigation_id")

    def test_code_in_labels_and_nested_external_destinations_are_distinguished(self):
        guide = self.document("main/guide.md", f"""# Guide {{type=docs, id="{ROOT}"}}

[метка с `]` внутри](doc:{ROOT})
[external](https://example.com/[example](doc:bad))
\\![literal bang then a link](doc:{ROOT})
""")
        result = self.builder.build([guide])
        self.assertTrue(result.ok, result.diagnostics)
        self.assertEqual(len(result.workspace.views["main"].navigation), 2)


class QueryTests(WorkspaceTestCase):
    def test_get_returns_own_nonidentified_parts_and_lists_independent_children(self):
        workspace = self.graph()
        queries = WorkspaceQueries(workspace, "main")
        root = queries.get(ROOT)
        self.assertNotIn("Hiddenneedle", root.text)
        self.assertEqual([node.identifier for node in root.children], [ONE, TWO])
        one = queries.get(ONE)
        self.assertIn("Scenario", one.text)
        self.assertIn("Contracts:", one.text)
        self.assertEqual(one.children, ())
        self.assertEqual(len(workspace.views["main"].objects[ROOT].part.children), 2)

    def test_search_uses_exact_title_words_then_own_body_with_filters(self):
        entries = [self.origin]
        for identifier, title, body in [(ROOT, "Needle", "description"), (ONE, "Needle words", "description"),
                                         (TWO, "Other", "needle body")]:
            entries.append(self.document(f"main/{identifier}.md", f'# {title} {{type=docs, id="{identifier}"}}\n\n{body}\n'))
        result = self.builder.build(entries)
        self.assertTrue(result.ok, result.diagnostics)
        queries = WorkspaceQueries(result.workspace, "main")
        page = queries.search("NEEDLE", limit=2)
        self.assertEqual([item.object.identifier for item in page.items], [ROOT, ONE])
        self.assertEqual(page.items[0].reference.target, ROOT)
        self.assertEqual(page.next_offset, 2)
        rest = queries.search("NEEDLE", limit=2, offset=page.next_offset)
        self.assertEqual([item.object.identifier for item in rest.items], [TWO])
        self.assertIsNone(rest.next_offset)
        self.assertEqual(queries.search("needle", formats={"spec"}).items, ())
        self.assertEqual(len(queries.search("needle", parts={"Header"}).items), 3)
        self.assertEqual(queries.search("needle", parts={"Item"}).items, ())
        graph_queries = WorkspaceQueries(self.graph(), "main")
        self.assertEqual([item.object.identifier for item in graph_queries.search("Hiddenneedle").items], [ONE])

    def test_incoming_outgoing_context_filters_and_cycles(self):
        queries = WorkspaceQueries(self.graph(), "main")
        outgoing = queries.relations(ONE, properties={"docs.Scenario.Contracts"})
        self.assertEqual(len(outgoing), 1)
        incoming = queries.relations(TWO, direction="incoming", properties={"Contracts"})
        self.assertEqual(incoming, outgoing)
        context = queries.context(ONE, properties={"Related", "Contracts"}, depth=10)
        self.assertEqual([item.object.identifier for item in context.objects], [ONE, TWO])
        self.assertFalse(context.incomplete)
        self.assertEqual(len(context.relations), 3)
        incoming_context = queries.context(TWO, properties={"Contracts"}, direction="incoming")
        self.assertEqual([item.object.identifier for item in incoming_context.objects], [TWO, ONE])
        self.assertEqual(len(queries.context(ONE, depth=0).objects), 1)

    def test_context_continuation_deduplicates_and_respects_both_budgets(self):
        queries = WorkspaceQueries(self.graph(), "main")
        first = queries.context(ONE, properties={"Related", "Contracts"}, depth=5, max_objects=1)
        self.assertTrue(first.incomplete)
        self.assertEqual([item.object.identifier for item in first.objects], [ONE])
        second = queries.continue_context(first.cursor, max_objects=1)
        self.assertEqual([item.object.identifier for item in second.objects], [TWO])
        self.assertFalse(second.incomplete)
        self.assertEqual(len(second.relations), 3)
        tiny = queries.context(ONE, properties={"Related"}, max_characters=1)
        self.assertEqual(tiny.objects, ())
        self.assertEqual(tiny.required_characters, len(queries.get(ONE).text))
        self.assertEqual(tiny.cursor.offset, 0)
        resumed = queries.continue_context(tiny.cursor, max_characters=20_000)
        self.assertFalse(resumed.incomplete)
        self.assertEqual(len(resumed.objects), 2)

    def test_default_twenty_objects_and_search_pagination(self):
        entries = [self.origin]
        target_ids = [f"{value:016x}" for value in range(10, 34)]
        links = ", ".join(f"[Item {index}](ref:{identifier})" for index, identifier in enumerate(target_ids))
        root = self.document("main/root.md", f'# Root {{type=docs, id="{ROOT}"}}\nRelated: {links}\n')
        entries.append(root)
        for index, identifier in enumerate(target_ids):
            entries.append(self.document(f"main/{index}.md", f'# Item {index} {{type=docs, id="{identifier}"}}\n'))
        result = self.builder.build(entries)
        self.assertTrue(result.ok, result.diagnostics)
        queries = WorkspaceQueries(result.workspace, "main")
        self.assertEqual(len(queries.search("").items), 20)
        page = queries.context(ROOT)
        self.assertEqual(len(page.objects), 20)
        self.assertTrue(page.incomplete)
        last = queries.continue_context(page.cursor)
        self.assertEqual(len(last.objects), 5)
        self.assertFalse(last.incomplete)

    def test_bad_queries_and_cross_snapshot_cursors_have_diagnostics(self):
        workspace = self.graph()
        queries = WorkspaceQueries(workspace, "main")
        cursor = queries.context(ROOT, max_objects=1).cursor
        others = WorkspaceQueries(self.graph(), "main")
        for operation, code in [
            (lambda: WorkspaceQueries(workspace, "unknown"), "query.view"),
            (lambda: queries.get(THREE), "query.object"),
            (lambda: queries.search("", limit=0), "query.limit"),
            (lambda: queries.search("", offset=-1), "query.offset"),
            (lambda: queries.context(ROOT, depth=-1), "query.depth"),
            (lambda: queries.context(ROOT, max_characters=0), "query.limit"),
            (lambda: queries.relations(ROOT, direction="invalid"), "query.direction"),
            (lambda: others.continue_context(cursor), "query.cursor"),
            (lambda: queries.continue_context(replace(cursor, offset=-1)), "query.cursor"),
        ]:
            with self.subTest(code=code):
                with self.assertRaises(QueryError) as caught:
                    operation()
                self.assertEqual(caught.exception.diagnostic.code, code)


class PrototypeWorkspaceTests(format_tests.FormatTestCase):
    """Четыре согласованных примера работают как связанный набор документов."""

    def test_agreed_prototypes_resolve_links_and_support_context_queries(self):
        definitions, examples = self.prototypes()
        validator = DocumentValidator(self.compiler.compile(definitions).catalog)
        documents = [DocumentInput(name + ".md", tree) for name, tree in examples.items()]
        # В примерах Source и Based-on ведут к базовой фиче, показанной отдельно.
        spec = Serializer().document(examples["spec"])
        base = self.document(spec.replace("r3d7k2m9v8s4c6h5", "v2q5z8q4v8s3c6h5")
                             .replace("Уточнение авторизации", "Базовая авторизация"))
        documents.append(DocumentInput("archive/base/spec.md", base))
        result = WorkspaceBuilder(validator).build(documents)
        self.assertTrue(result.ok, [str(item) for item in result.diagnostics])
        queries = WorkspaceQueries(result.workspace, "main")
        login = "t6c9h2q4v8s3c6h5"
        task = "d4n8w3q4v8s3c6h5"
        incoming = queries.relations(login, direction="incoming", properties={"Implements"})
        self.assertEqual([edge.source.identifier for edge in incoming], [task])
        context = queries.context(task, properties={"Implements"})
        self.assertEqual([item.object.identifier for item in context.objects], [task, login])
        self.assertEqual(queries.search("login", formats={"contract"}, parts={"Element"}).items[0].object.identifier, login)
        plan = queries.get("p4n8w3q4v8s3c6h5")
        self.assertNotIn("Expected:", plan.text)
        self.assertEqual([child.identifier for child in plan.children], [task])


if __name__ == "__main__":
    unittest.main()
