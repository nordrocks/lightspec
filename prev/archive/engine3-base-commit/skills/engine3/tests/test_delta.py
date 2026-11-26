"""Delta, точная база и архив: поведение на независимых объектах и поддеревьях."""

from __future__ import annotations

import unittest

from skills.engine3 import (
    DeltaApplier, DeltaCompiler, DocumentValidator, HistoryChecker, Lexer, Parser,
    SchemaCompiler, Serializer, Source, WorkspaceBuilder, WorkspaceQueries,
)
from skills.engine3.core.models.delta import BaseSnapshot, FeatureHistory
from skills.engine3.core.models.common.builtins import ChangeKind
from skills.engine3.core.models.workspace import DocumentInput
from skills.engine3.tests import test_formats as format_tests


A, F, G, Q = (f"{value:016x}" for value in (101, 102, 103, 104))
H, X, Y, J, Z, N = (f"{value:016x}" for value in range(1, 7))
SHA = "a" * 40
SPEC = """{type=spec}
# <text> {label=Header, identifiable, count=1, body=none}
Based-on: list(ref(spec)) {count=0..1}
Base-commit: text {count=1}
"""
DOCS = """{type=docs}
# <text> {label=Header, identifiable, count=1, body=required}
Source: ref(spec) {count=1}

## <text> {label=Item, identifiable, count=0..*, body=required}
Source: ref(spec) {count=1}
Name: text {count=0..1}
Related: list(ref(docs.Item)) {count=0..1}

### Notes {label=Notes, count=0..1, body=required}
"""


def block(identifier, title, *, parent=None, feature=A, change=None, previous=None,
          body=None, extra="", level=None):
    """Фикстура обычного объекта либо записи операции, с одинаковым оформлением тела."""
    level = level or (1 if parent is None else 2)
    annotation = f'type=docs, id="{identifier}"' if level == 1 else f'id="{identifier}"'
    text = "#" * level + f" {title} {{{annotation}}}\n"
    if change:
        text += f"Change: {change}\n"
        if parent is not None:
            text += f"Parent: [parent](ref:{parent})\n"
        if previous is not None:
            text += f"Previous: [previous](ref:{previous})\n"
    if change != "REMOVED":
        text += f"Source: [feature](ref:{feature})\n"
    text += extra
    if change not in {"MOVE", "REMOVED"}:
        text += "\n" + (body if body is not None else title + " description.") + "\n\n"
    return text


class DeltaCase(unittest.TestCase):
    """Реальная сборка схем, полного Workspace и отдельной базы без моков ядра."""

    def setUp(self):
        self.parser = Parser(Lexer())
        definitions = [self.parser.parse_schema(Source("registry", value)).tree for value in (SPEC, DOCS)]
        catalog = SchemaCompiler().compile(definitions).catalog
        self.validator = DocumentValidator(catalog)
        self.builder = WorkspaceBuilder(self.validator)
        self.applier = DeltaApplier(self.validator)
        self.spec_a = self.spec(A)
        self.spec_f = self.spec(F, (A,))
        self.spec_g = self.spec(G, (A,))
        self.doc_h = self.document("h.md", block(H, "Header") + block(X, "X", parent=H) + block(Y, "Y", parent=H))
        self.doc_j = self.document("j.md", block(J, "Other") + block(Z, "Z", parent=J))
        self.workspace = self.build([self.spec_a, self.spec_f, self.spec_g, self.doc_h, self.doc_j])
        self.base = BaseSnapshot(self.workspace.views["main"], SHA)

    def document(self, path, text):
        parsed = self.parser.parse_document(Source(path, text))
        self.assertTrue(parsed.ok, [str(item) for item in parsed.diagnostics])
        return DocumentInput(path, parsed.tree)

    def spec(self, identifier, based_on=()):
        text = f'# Feature {identifier} {{type=spec, id="{identifier}"}}\n'
        if based_on:
            text += "Based-on: " + ", ".join(f"[feature](ref:{item})" for item in based_on) + "\n"
        text += f'Base-commit: "{SHA}"\n'
        return self.document(f"features/{identifier}/spec.md", text)

    def build(self, documents):
        built = self.builder.build(documents)
        self.assertTrue(built.ok, [str(item) for item in built.diagnostics])
        return built.workspace

    def apply(self, *documents, workspace=None, base=None):
        return self.applier.apply(workspace or self.workspace, F, documents, base=base or self.base)

    def assert_ok(self, result):
        self.assertTrue(result.ok, [str(item) for item in result.diagnostics])
        return result.workspace.views[F]

    def assert_error(self, result, code):
        self.assertFalse(result.ok)
        self.assertIn(code, {item.code for item in result.diagnostics}, [str(item) for item in result.diagnostics])

    def initial_history(self):
        h = block(H, "Header", change="ADDED") + block(X, "X", parent=H, change="ADDED") + block(Y, "Y", parent=H, change="ADDED")
        j = block(J, "Other", change="ADDED") + block(Z, "Z", parent=J, change="ADDED")
        return FeatureHistory(self.spec_a, (self.document("h.md", h), self.document("j.md", j)))


class MatrixTests(DeltaCase):
    def test_minimal_matrix_and_no_context_header(self):
        examples = [
            (block(X, "X", parent=H, change="MOVE", previous=A, feature=F), True),
            (block(X, "X", parent=H, change="REMOVED", previous=A), True),
            (block(N, "N", parent=H, change="ADDED", feature=F), True),
            (block(X, "X", parent=H, change="MODIFIED", previous=A, feature=F), True),
            (f'# Header {{type=docs, id="{H}"}}\n', False),
        ]
        for text, valid in examples:
            result = DeltaCompiler().compile(F, [self.document("h.md", text)])
            self.assertEqual(result.ok, valid, result.diagnostics)
        self.assertTrue(DeltaCompiler().compile(F, []).ok)

    def test_bad_service_shapes_and_minimal_content_are_rejected(self):
        value = block(X, "X", parent=H, change="MODIFIED", previous=A, feature=F)
        cases = [
            (value.replace("Change: MODIFIED", 'Change: "MODIFIED"'), "delta.field_value"),
            (value.replace(f"Parent: [parent](ref:{H})\n", ""), "delta.missing_field"),
            (value.replace(f"ref:{F}", f"ref:{A}"), "delta.source"),
            (value.replace("Change: MODIFIED", "Change: ADDED"), "delta.added_previous"),
            (value.replace("Change: MODIFIED", "Change: MOVE"), "delta.minimal_content"),
            (value.replace("Change: MODIFIED", "Change: REMOVED"), "delta.removed_source"),
            (value + value, "delta.duplicate_record"),
            (value.replace("Change: MODIFIED", "Change: MODIFIED\nChange: MODIFIED"), "delta.duplicate_property"),
        ]
        for text, code in cases:
            with self.subTest(code=code):
                self.assert_error(DeltaCompiler().compile(F, [self.document("h.md", text)]), code)
        self.assert_error(DeltaCompiler().compile(F, [self.document("../h.md", value)]), "delta.path")


class ApplyTests(DeltaCase):
    def test_modify_without_ancestors_preserves_independent_sources_and_input(self):
        before = Serializer().document(self.doc_h.tree)
        delta = self.document("h.md", block(X, "Renamed", parent=H, feature=F, change="MODIFIED", previous=A, body="Changed."))
        raw = Serializer().document(delta.tree)
        result = self.apply(delta)
        view = self.assert_ok(result)
        self.assertEqual(view.objects[X].title, "Renamed")
        self.assertEqual(view.objects[X].source, F)
        self.assertEqual(view.objects[H].source, A)
        self.assertEqual(view.objects[Y].source, A)
        self.assertEqual([child.title.text for child in view.objects[H].part.children], ["Renamed", "Y"])
        self.assertEqual(Serializer().document(self.doc_h.tree), before)
        self.assertEqual(Serializer().document(delta.tree), raw)
        self.assertIn("Previous:", Serializer().document(result.batch.documents[0].tree))
        self.assertNotIn("Previous:", Serializer().document(view.objects[H].document.tree))

    def test_shared_arrival_queue_keeps_modified_position_and_schema_order(self):
        delta = self.document("h.md", block(N, "new", parent=H, feature=F, change="ADDED")
            + block(Y, "Y changed", parent=H, feature=F, change="MODIFIED", previous=A)
            + block(Z, "Z", parent=H, feature=F, change="MOVE", previous=A))
        view = self.assert_ok(self.apply(delta))
        self.assertEqual([child.title.text for child in view.objects[H].part.children], ["X", "Y changed", "new", "Z"])
        self.assertEqual(view.objects[J].part.children, [])

    def test_modify_parent_keeps_children_and_modify_child_is_independent(self):
        text = block(H, "New header", change="MODIFIED", previous=A, feature=F, body="Own new body.")
        text += block(X, "New X", parent=H, change="MODIFIED", previous=A, feature=F)
        view = self.assert_ok(self.apply(self.document("h.md", text)))
        self.assertEqual([child.title.text for child in view.objects[H].part.children], ["New X", "Y"])
        self.assertEqual(view.objects[Y].source, A)

    def test_add_document_with_forward_parent_and_independent_child_records(self):
        new_root = "0000000000000010"
        text = block(new_root, "New", feature=F, change="ADDED")
        text += block(N, "N", parent=new_root, feature=F, change="ADDED")
        reversed_records = block(N, "N", parent=new_root, feature=F, change="ADDED") + block(new_root, "New", feature=F, change="ADDED")
        for value in (text, reversed_records):
            view = self.assert_ok(self.apply(self.document("new.md", value)))
            self.assertEqual(view.objects[N].parent_id, new_root)
            self.assertEqual(view.objects[N].document.path, "new.md")
            self.assertEqual(view.objects[new_root].source, F)

    def test_move_parent_uses_current_descendants_and_leaves_other_versions_unchanged(self):
        current_h = self.document("h.md", block(H, "Header") + block(X, "Changed by G", parent=H, feature=G)
                                  + block(Y, "Y", parent=H) + block(N, "Added by G", parent=H, feature=G))
        current = self.build([self.spec_a, self.spec_f, self.spec_g, current_h, self.doc_j])
        delta = self.document("moved/h.md", block(H, "Header", change="MOVE", previous=A, feature=F))
        view = self.assert_ok(self.apply(delta, workspace=current))
        self.assertEqual(view.objects[X].title, "Changed by G")
        self.assertEqual(view.objects[X].source, G)
        self.assertEqual(view.objects[N].source, G)
        self.assertEqual(view.objects[X].document.path, "moved/h.md")
        self.assertEqual(view.objects[H].source, F)

    def test_stale_path_after_foreign_document_move_is_detected(self):
        current_h = self.document("moved/h.md", block(H, "Header", feature=G)
                                  + block(X, "X", parent=H) + block(Y, "Y", parent=H))
        current = self.build([self.spec_a, self.spec_f, self.spec_g, current_h, self.doc_j])
        delta = self.document("h.md", block(X, "New X", parent=H, feature=F, change="MODIFIED", previous=A))
        self.assert_error(self.apply(delta, workspace=current), "delta.path")

    def test_previous_and_own_content_conflicts_do_not_rewrite_metadata(self):
        text = block(X, "new", parent=H, feature=F, change="MODIFIED", previous=G)
        delta = self.document("h.md", text)
        before = Serializer().document(delta.tree)
        self.assert_error(self.apply(delta), "delta.previous")
        self.assertEqual(Serializer().document(delta.tree), before)
        changed_h = self.document("h.md", block(H, "Header") + block(X, "Manual edit", parent=H) + block(Y, "Y", parent=H))
        current = self.build([self.spec_a, self.spec_f, self.spec_g, changed_h, self.doc_j])
        proper = self.document("h.md", block(X, "new", parent=H, feature=F, change="MODIFIED", previous=A))
        self.assert_error(self.apply(proper, workspace=current), "delta.version_content")

    def test_cascade_removal_preserves_original_objects_for_analysis(self):
        delta = self.document("h.md", block(H, "Header", change="REMOVED", previous=A))
        result = self.apply(delta)
        view = self.assert_ok(result)
        self.assertFalse({H, X, Y} & view.live.keys())
        self.assertEqual(set(result.removed), {H, X, Y})
        self.assertEqual(result.removed[X].part.title.text, "X")
        self.assertTrue({H, X, Y} <= result.workspace.ids.occupied_ids)

    def test_explicit_move_out_of_removed_parent_saves_descendant(self):
        removed = self.document("h.md", block(H, "Header", change="REMOVED", previous=A))
        moved = self.document("j.md", block(X, "X", parent=J, feature=F, change="MOVE", previous=A))
        result = self.apply(removed, moved)
        view = self.assert_ok(result)
        self.assertEqual(view.objects[X].parent_id, J)
        self.assertEqual(view.objects[X].source, F)
        self.assertEqual(set(result.removed), {H, Y})
        self.assertEqual([child.title.text for child in view.objects[J].part.children], ["Z", "X"])

    def test_tree_and_index_share_marked_nodes_and_preserve_original_state(self):
        delta = self.document("h.md", block(X, "X", parent=H, change="REMOVED", previous=A))
        view = self.assert_ok(self.apply(delta))
        root = next(node for node in view.roots if node.identifier == H)
        self.assertEqual([node.identifier for node in root.children], [X, Y])
        self.assertIs(root, view.objects[H])
        self.assertIs(root.children[0], view.objects[X])
        self.assertEqual(root.children[0].change, ChangeKind.REMOVED)
        self.assertIs(view.removed[X], root.children[0])
        self.assertIsNone(view.objects[Y].change)
        self.assertIsNone(self.workspace.views["main"].objects[X].change)
        self.assertIsNot(view.objects[X], self.workspace.views["main"].objects[X])
        projected = next(doc.tree for doc in view.documents if doc.path == "h.md")
        self.assertNotIn(X, Serializer().document(projected))
        self.assertIn(Y, Serializer().document(projected))

    def test_cascade_tree_and_index_contain_identical_nodes_after_move_out(self):
        removed = self.document("h.md", block(H, "Header", change="REMOVED", previous=A))
        moved = self.document("j.md", block(X, "X", parent=J, feature=F, change="MOVE", previous=A))
        view = self.assert_ok(self.apply(removed, moved))
        tree_nodes = {node.identifier: node for root in view.roots for node in root.walk()}
        self.assertEqual(set(tree_nodes), set(view.objects))
        for identifier, node in tree_nodes.items():
            self.assertIs(node, view.objects[identifier])
        self.assertEqual([node.identifier for node in view.objects[H].children], [Y])
        self.assertEqual(view.objects[H].change, ChangeKind.REMOVED)
        self.assertEqual(view.objects[Y].change, ChangeKind.REMOVED)
        self.assertIs(view.objects[J].children[-1], view.objects[X])
        self.assertEqual(view.objects[X].change, ChangeKind.MOVE)
        self.assertFalse(view.objects[X].removed)

    def test_deleted_document_can_share_its_path_with_a_new_live_document(self):
        delta = self.document("h.md", block(H, "Header", change="REMOVED", previous=A)
                              + block(N, "Replacement", feature=F, change="ADDED"))
        view = self.assert_ok(self.apply(delta))
        self.assertTrue(view.objects[H].removed)
        self.assertEqual(view.objects[N].change, ChangeKind.ADDED)
        roots = {node.identifier for node in view.roots}
        self.assertTrue({H, N} <= roots)
        projected = [doc for doc in view.documents if doc.path == "h.md"]
        self.assertEqual(len(projected), 1)
        self.assertEqual(projected[0].tree.parts[0].title.text, "Replacement")
        self.assertNotIn(H, Serializer().document(projected[0].tree))

    def test_context_does_not_restrict_knowledge_provenance_links_to_current_spec(self):
        schema = DOCS.replace('Source: ref(spec) {count=1}',
                              'Source: ref(spec) {count=1}\nOrigin: ref(spec) {count=0..1}')
        definitions = [self.parser.parse_schema(Source("registry", value)).tree for value in (SPEC, schema)]
        validator = DocumentValidator(SchemaCompiler().compile(definitions).catalog)
        document = self.document("h.md", block(H, "Header", extra=f"Origin: [origin](ref:{A})\n"))
        built = WorkspaceBuilder(validator).build([self.spec_a, self.spec_f, document], current={"spec": F})
        self.assertTrue(built.ok, [str(item) for item in built.diagnostics])
        relation = next(item for item in built.workspace.views["main"].relations if item.property.name.text == "Origin")
        self.assertEqual(relation.target.identifier, A)

    def test_live_projection_counts_do_not_include_marked_children(self):
        definitions = [self.parser.parse_schema(Source("registry", value)).tree for value in
                       (SPEC, DOCS.replace("count=0..*, body=required", "count=1..*, body=required"))]
        validator = DocumentValidator(SchemaCompiler().compile(definitions).catalog)
        workspace = WorkspaceBuilder(validator).build([self.spec_a, self.spec_f, self.doc_h, self.doc_j]).workspace
        delta = self.document("j.md", block(Z, "Z", parent=J, change="REMOVED", previous=A))
        result = DeltaApplier(validator).apply(workspace, F, [delta], base=BaseSnapshot(workspace.views["main"], SHA))
        self.assert_error(result, "doc.part_count")
        self.assertIsNone(workspace.views["main"].objects[Z].change)

    def test_removed_subtree_detects_both_sides_of_foreign_changes(self):
        deletion = self.document("h.md", block(H, "Header", change="REMOVED", previous=A))
        variants = [
            (block(H, "Header") + block(Y, "Y", parent=H), self.doc_j),
            (block(H, "Header") + block(X, "G changed X", parent=H, feature=G) + block(Y, "Y", parent=H), self.doc_j),
            (block(H, "Header") + block(X, "X", parent=H) + block(Y, "Y", parent=H) + block(N, "new", parent=H, feature=G), self.doc_j),
            (block(H, "Header") + block(Y, "Y", parent=H), self.document("j.md", block(J, "Other") + block(Z, "Z", parent=J) + block(X, "X", parent=J, feature=G))),
        ]
        for text, other in variants:
            current = self.build([self.spec_a, self.spec_f, self.spec_g, self.document("h.md", text), other])
            self.assert_error(self.apply(deletion, workspace=current), "delta.subtree_conflict")

    def test_invalid_result_schema_links_path_or_placement_is_rejected(self):
        empty = self.document("h.md", block(X, "X", parent=H, feature=F, change="MODIFIED", previous=A, body=""))
        self.assert_error(self.apply(empty), "doc.missing_body")
        occupied_path = self.document("j.md", block(H, "Header", feature=F, change="MOVE", previous=A))
        self.assert_error(self.apply(occupied_path), "workspace.duplicate_path")
        self_reference = self.document("h.md", block(X, "X", parent=X, feature=F, change="MOVE", previous=A))
        self.assert_error(self.apply(self_reference), "delta.parent_cycle")
        noop = self.document("h.md", block(X, "X", parent=H, feature=F, change="MOVE", previous=A))
        self.assert_error(self.apply(noop), "delta.move_placement")
        duplicate = self.document("h.md", block(X, "X", parent=H, feature=F, change="ADDED"))
        self.assert_error(self.apply(duplicate), "delta.occupied_id")

    def test_unrelated_current_changes_survive_and_removed_descendants_are_not_restored_on_move(self):
        other = self.document("j.md", block(J, "Other") + block(Z, "G Z", parent=J, feature=G))
        current_h = self.document("h.md", block(H, "Header") + block(Y, "Y", parent=H))
        current = self.build([self.spec_a, self.spec_f, self.spec_g, current_h, other])
        delta = self.document("new/h.md", block(H, "Header", feature=F, change="MOVE", previous=A))
        view = self.assert_ok(self.apply(delta, workspace=current))
        self.assertNotIn(X, view.objects)
        self.assertNotIn(X, view.live)
        self.assertEqual(view.objects[Z].source, G)
        self.assertEqual(view.objects[Z].title, "G Z")

    def test_ambiguous_added_parent_cycles_and_foreign_schema_are_rejected(self):
        a = block(N, "N", parent="0000000000000010", feature=F, change="ADDED")
        b = block("0000000000000010", "other", parent=N, feature=F, change="ADDED")
        self.assert_error(self.apply(self.document("h.md", a + b)), "delta.parent_cycle")
        foreign = block(X, "X", parent=A, feature=F, change="MOVE", previous=A)
        self.assert_error(self.apply(self.document(self.spec_a.path, foreign)), "delta.placement")

    def test_projection_keeps_original_source_positions_and_body_line_endings(self):
        text = block(X, "New X", parent=H, feature=F, change="MODIFIED", previous=A, body="Line one.\nLine two.").replace("\n", "\r\n")
        delta = self.document("h.md", text)
        view = self.assert_ok(self.apply(delta))
        self.assertIs(view.objects[X].part.title.span.source, delta.tree.source)
        raw = Serializer().document(view.objects[H].document.tree)
        self.assertIn("Line one.\r\nLine two.\r\n", raw)
        self.assertIs(view.objects[Y].part.title.span.source, self.doc_h.tree.source)

    def test_base_sha_must_match_spec_and_must_be_full(self):
        self.assert_error(self.apply(base=BaseSnapshot(self.base.view, "b" * 40)), "delta.base_commit")
        self.assert_error(self.apply(base=BaseSnapshot(self.base.view, "abc")), "delta.base_commit")

    def test_grouping_without_id_and_forward_references_do_not_require_context_headers(self):
        grouped = DOCS.replace('## <text> {label=Item', '## Group {label=Group, count=1, body=none}\n\n### <text> {label=Item')
        grouped = grouped.replace("### Notes", "#### Notes")
        definitions = [self.parser.parse_schema(Source("registry", value)).tree for value in (SPEC, grouped)]
        validator = DocumentValidator(SchemaCompiler().compile(definitions).catalog)
        old = block(H, "Header") + "## Group\n" + block(X, "X", parent=H, level=3)
        document = self.document("h.md", old)
        built = WorkspaceBuilder(validator).build([self.spec_a, self.spec_f, document])
        self.assertTrue(built.ok, built.diagnostics)
        delta = self.document("h.md", block(N, "N", parent=H, feature=F, change="ADDED", level=3))
        result = DeltaApplier(validator).apply(built.workspace, F, [delta], base=BaseSnapshot(built.workspace.views["main"], SHA))
        view = self.assert_ok(result)
        group = view.objects[H].part.children[0]
        self.assertEqual(group.title.text, "Group")
        self.assertEqual([child.title.text for child in group.children], ["X", "N"])
        self.assertEqual(view.objects[N].parent_id, H)

    def test_missing_reference_to_deleted_object_blocks_ordinary_content(self):
        text = block(H, "Header") + block(X, "X", parent=H, extra=f"Related: [Y](ref:{Y})\n") + block(Y, "Y", parent=H)
        current = self.build([self.spec_a, self.spec_f, self.spec_g, self.document("h.md", text), self.doc_j])
        delta = self.document("h.md", block(Y, "Y", parent=H, change="REMOVED", previous=A))
        self.assert_error(self.apply(delta, workspace=current, base=BaseSnapshot(current.views["main"], SHA)), "workspace.reference_missing")

    def test_task_can_reference_removed_element_and_context_requires_explicit_opt_in(self):
        plan_schema = """{type=plan}
# <text> {label=Header, identifiable, count=1, body=none}
## <text> {label=Task, identifiable, count=1..*, body=none}
Implements: list(ref(docs.Item)) {count=1}
"""
        definitions = [self.parser.parse_schema(Source("registry", value)).tree for value in (SPEC, DOCS, plan_schema)]
        validator = DocumentValidator(SchemaCompiler().compile(definitions).catalog)
        plan_id, task_id = "0000000000000020", "0000000000000021"
        plan = self.document("plan.md", f'# Plan {{type=plan, id="{plan_id}"}}\n## Remove X {{id="{task_id}"}}\nImplements: [X](ref:{X})\n')
        built = WorkspaceBuilder(validator).build([self.spec_a, self.spec_f, self.doc_h, self.doc_j, plan])
        self.assertTrue(built.ok, built.diagnostics)
        delta = self.document("h.md", block(X, "X", parent=H, change="REMOVED", previous=A))
        result = DeltaApplier(validator).apply(built.workspace, F, [delta], base=BaseSnapshot(built.workspace.views["main"], SHA))
        view = self.assert_ok(result)
        self.assertIn(X, view.objects)
        self.assertTrue(view.objects[X].removed)
        self.assertNotIn(X, view.live)
        self.assertIn(X, view.removed)
        queries = WorkspaceQueries(result.workspace, F)
        self.assertEqual(len(queries.context(task_id, properties={"Implements"}).objects), 1)
        context = queries.context(task_id, properties={"Implements"}, include_removed=True)
        self.assertEqual([item.object.identifier for item in context.objects], [task_id, X])
        self.assertTrue(context.objects[-1].removed)
        self.assertTrue(context.relations[0].target_removed)
        self.assertNotIn(X, [hit.object.identifier for hit in queries.search("X").items])


class HistoryTests(DeltaCase):
    def check(self, completed, main=None):
        return HistoryChecker(self.validator).check(main or self.workspace.views["main"], completed)

    def test_main_matches_initial_archive_and_independent_sources(self):
        result = self.check([self.initial_history()])
        self.assertTrue(result.ok, [str(item) for item in result.diagnostics])
        self.assertEqual(set(result.expected), {H, X, Y, J, Z})
        self.assertEqual(result.heads, (A,))

    def test_history_move_recovers_content_and_quick_keeps_sources(self):
        moved = self.document("j.md", block(X, "X", parent=J, feature=F, change="MOVE", previous=A))
        applied = self.apply(moved)
        main = self.assert_ok(applied)
        quick = self.spec(Q, (F,))
        history = [FeatureHistory(quick), FeatureHistory(self.spec_f, (moved,)), self.initial_history()]
        result = self.check(history, main)
        self.assertTrue(result.ok, [str(item) for item in result.diagnostics])
        self.assertEqual(result.expected[X].source, F)
        self.assertEqual(result.expected[Y].source, A)
        self.assertEqual(result.heads, (Q,))

    def test_old_source_manual_body_missing_and_extra_objects_conflict(self):
        changed = self.document("h.md", block(X, "Changed", parent=H, feature=F, change="MODIFIED", previous=A))
        history = [self.initial_history(), FeatureHistory(self.spec_f, (changed,))]
        self.assert_error(self.check(history), "history.main_version")
        manual = self.build([self.spec_a, self.spec_f, self.spec_g,
            self.document("h.md", block(H, "Header") + block(X, "manual", parent=H) + block(Y, "Y", parent=H)), self.doc_j])
        self.assert_error(self.check([self.initial_history()], manual.views["main"]), "history.main_version")
        missing = self.build([self.spec_a, self.spec_f, self.spec_g, self.doc_j])
        self.assert_error(self.check([self.initial_history()], missing.views["main"]), "history.missing_object")

    def test_parallel_independent_changes_merge_but_same_object_conflicts(self):
        f_delta = self.document("h.md", block(X, "F X", parent=H, feature=F, change="MODIFIED", previous=A))
        g_delta = self.document("h.md", block(Y, "G Y", parent=H, feature=G, change="MODIFIED", previous=A))
        main_h = self.document("h.md", block(H, "Header") + block(X, "F X", parent=H, feature=F) + block(Y, "G Y", parent=H, feature=G))
        main = self.build([self.spec_a, self.spec_f, self.spec_g, main_h, self.doc_j])
        history = [FeatureHistory(self.spec_g, (g_delta,)), self.initial_history(), FeatureHistory(self.spec_f, (f_delta,))]
        result = self.check(history, main.views["main"])
        self.assertTrue(result.ok, [str(item) for item in result.diagnostics])
        self.assertEqual(set(result.heads), {F, G})
        g_conflict = self.document("h.md", block(X, "G X", parent=H, feature=G, change="MODIFIED", previous=A))
        self.assert_error(self.check([self.initial_history(), FeatureHistory(self.spec_f, (f_delta,)),
                                     FeatureHistory(self.spec_g, (g_conflict,))]), "history.parallel_versions")

    def test_bad_based_on_previous_cycles_and_independent_creations_are_errors(self):
        missing = self.spec(F, (Q,))
        self.assert_error(self.check([FeatureHistory(missing)]), "history.missing_feature")
        self.assert_error(self.check([FeatureHistory(self.spec(A, (F,))), FeatureHistory(self.spec_f)]), "history.cycle")
        wrong = self.document("h.md", block(X, "new", parent=H, feature=F, change="MODIFIED", previous=G))
        self.assert_error(self.check([self.initial_history(), FeatureHistory(self.spec_f, (wrong,))]), "delta.previous")
        new = self.document("h.md", block(H, "again", feature=F, change="ADDED"))
        self.assert_error(self.check([self.initial_history(), FeatureHistory(self.spec_f, (new,))]), "history.id_collision")

    def test_cascade_history_preserves_saved_child_and_detects_resurrection(self):
        removed = self.document("h.md", block(H, "Header", change="REMOVED", previous=A))
        moved = self.document("j.md", block(X, "X", parent=J, feature=F, change="MOVE", previous=A))
        result = self.apply(removed, moved)
        main = self.assert_ok(result)
        history = [self.initial_history(), FeatureHistory(self.spec_f, (removed, moved))]
        checked = self.check(history, main)
        self.assertTrue(checked.ok, [str(item) for item in checked.diagnostics])
        self.assertEqual(set(checked.removed), {H, Y})
        self.assertEqual(checked.expected[X].parent_id, J)
        self.assert_error(self.check(history), "history.unexpected_object")

    def test_independent_parent_move_and_child_change_merge_without_reverting_child(self):
        moved = self.document("moved/h.md", block(H, "Header", feature=F, change="MOVE", previous=A))
        changed = self.document("h.md", block(X, "G X", parent=H, feature=G, change="MODIFIED", previous=A))
        main_h = self.document("moved/h.md", block(H, "Header", feature=F) + block(X, "G X", parent=H, feature=G) + block(Y, "Y", parent=H))
        main = self.build([self.spec_a, self.spec_f, self.spec_g, main_h, self.doc_j])
        history = [FeatureHistory(self.spec_g, (changed,)), FeatureHistory(self.spec_f, (moved,)), self.initial_history()]
        checked = self.check(history, main.views["main"])
        self.assertTrue(checked.ok, [str(item) for item in checked.diagnostics])
        self.assertEqual(checked.expected[X].source, G)
        self.assertEqual(checked.expected[X].path, "moved/h.md")


class PrototypeDeltaTests(format_tests.FormatTestCase):
    """Применение к настоящему прототипу contract с enum/when и обязательными Fields."""

    def test_contract_new_variant_requires_its_own_conditional_sections(self):
        definitions, examples = self.prototypes()
        validator = DocumentValidator(self.compiler.compile(definitions).catalog)
        source = "v2q5z8q4v8s3c6h5"
        feature = "r3d7k2m9v8s4c6h5"
        header = "b4n8w3q4v8s3c6h5"
        login = "t6c9h2q4v8s3c6h5"
        base_spec = self.document(Serializer().document(examples["spec"]).replace(feature, source))
        documents = [DocumentInput("spec.md", examples["spec"]), DocumentInput("base/spec.md", base_spec),
                     DocumentInput("contract.md", examples["contracts"])]
        built = WorkspaceBuilder(validator).build(documents)
        self.assertTrue(built.ok, built.diagnostics)
        commit = next(prop.value.items[0].text for prop in examples["spec"].parts[0].properties if prop.name.text == "Base-commit")
        text = f"""## login {{id="{login}"}}
Change: MODIFIED
Parent: [API](ref:{header})
Previous: [base](ref:{source})
Source: [feature](ref:{feature})
Type: model

Модель входа.
"""
        applier = DeltaApplier(validator)
        base = BaseSnapshot(built.workspace.views["main"], commit)
        invalid = applier.apply(built.workspace, feature, [DocumentInput("contract.md", self.document(text))], base=base)
        self.assertFalse(invalid.ok)
        self.assertIn("doc.part_count", {item.code for item in invalid.diagnostics})
        text += "\n### Fields\n\n| Поле | Тип |\n|---|---|\n| token | text |\n"
        valid = applier.apply(built.workspace, feature, [DocumentInput("contract.md", self.document(text))], base=base)
        self.assertTrue(valid.ok, [str(item) for item in valid.diagnostics])
        self.assertEqual(valid.workspace.views[feature].objects[login].part.children[0].title.text, "Fields")
        self.assertEqual(valid.workspace.views[feature].objects[header].source, source)


if __name__ == "__main__":
    unittest.main()
