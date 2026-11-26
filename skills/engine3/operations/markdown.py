"""Markdown-вход для создания материалов и правки черновых записей."""

from __future__ import annotations

from dataclasses import replace
from typing import Mapping, NoReturn

from ..core.delta.state import slots
from ..core.formats.annotations import Annotations
from ..core.identifiers import valid_id
from ..core.models.common import Diagnostic, Source
from ..core.models.common.builtins import (
    CHANGE_PROPERTY, DELTA_SERVICE_PROPERTIES, PARENT_PROPERTY, ChangeKind,
)
from ..core.models.delta import DeltaRecord, ObjectVersion
from ..core.models.formats import PartInput, PartSchema, SchemaCatalog
from ..core.models.syntax import (
    CodeBlockSyntax, PartSyntax, PropertySyntax, ReferenceSyntax, StringSyntax, SymbolSyntax, ValueSyntax,
)
from ..core.models.workspace import WorkspaceView
from ..core.syntax import Lexer, Parser
from ..core.workspace.content import own_part
from .models.errors import OperationDiagnosticsError
from .models.requests import (
    AddDeltaInput, DeltaChangeInput, DropDeltaInput, ModifyDeltaInput, MoveDeltaInput, RemoveDeltaInput,
)


def material_input(source: Source, catalog: SchemaCatalog, format_name: str) -> PartInput:
    reader = MarkdownAuthoring(source, catalog)
    if len(reader.parts) != 1:
        raise OperationDiagnosticsError([Diagnostic("author.markdown", "Expected one document heading", source.span())])
    root = reader.parts[0]
    _, explicit = reader.annotation(root, {"type"})
    if explicit is not None and explicit != format_name:
        reader.fail(root, f"Expected type={format_name}")
    return reader.part_input(replace(root, annotation=None), reader.schema(root, format_name))


class MarkdownAuthoring:
    """Использует обычный Parser и роли Registry для Markdown без сгенерированных полей."""

    def __init__(self, source: Source, catalog: SchemaCatalog) -> None:
        parsed = Parser(Lexer()).parse_document(source)
        if parsed.tree is None or parsed.diagnostics:
            raise OperationDiagnosticsError(parsed.diagnostics)
        if not parsed.tree.parts:
            raise OperationDiagnosticsError([Diagnostic("author.markdown", "Expected a Markdown heading", source.span())])
        self.parts = parsed.tree.parts
        self.catalog = catalog

    @staticmethod
    def fail(part: PartSyntax[PropertySyntax], message: str) -> NoReturn:
        raise OperationDiagnosticsError([Diagnostic("author.markdown", message, part.span)])

    def annotation(self, part: PartSyntax[PropertySyntax], allowed: set[str]) -> tuple[str | None, str | None]:
        diagnostics: list[Diagnostic] = []
        items = Annotations(diagnostics, "author").read(part.annotation, allowed, set(), part.span)
        if diagnostics:
            raise OperationDiagnosticsError(diagnostics)

        id_item = items.get("id")
        type_item = items.get("type")
        identifier = id_item.value.text if id_item and isinstance(id_item.value, StringSyntax) else None
        format_name = type_item.value.text if type_item and isinstance(type_item.value, SymbolSyntax) else None
        if id_item is not None and (identifier is None or not valid_id(identifier)):
            self.fail(part, "Expected a quoted object ID")
        if type_item is not None and format_name is None:
            self.fail(part, "Expected a format symbol for type")
        return identifier, format_name

    def schema(self, part: PartSyntax[PropertySyntax], format_name: str | None) -> PartSchema:
        schema = self.catalog.schemas.get(format_name) if format_name is not None else None
        if schema is None:
            raise OperationDiagnosticsError([Diagnostic("author.markdown", "Specify a known format with {type=...}", part.span)])
        return schema.root

    def properties(self, part: PartSyntax[PropertySyntax]) -> dict[str, ValueSyntax]:
        properties = {}
        for prop in part.properties:
            name = prop.name.text
            if prop.annotation is not None or name in properties:
                self.fail(part, f"Repeated or annotated property {name}")
            # Source spans have already served to locate parse errors. PartInput
            # contains compact values so journal intent does not copy the source.
            properties[name] = ValueSyntax([
                ReferenceSyntax(atom.label, atom.target) if isinstance(atom, ReferenceSyntax)
                else type(atom)(atom.text) for atom in prop.value.items
            ])
        return properties

    def part_input(self, part: PartSyntax[PropertySyntax], schema: PartSchema) -> PartInput:
        self.annotation(part, set())
        if schema.level != part.level:
            self.fail(part, f"{schema.label} needs heading level {schema.level}")
        children = []
        fixed = {child.title: child for child in schema.children if child.title is not None}
        free = next((child for child in schema.children if child.title is None), None)
        for child in part.children:
            declaration = fixed.get(child.title.text, free)
            if declaration is None:
                raise OperationDiagnosticsError([Diagnostic("author.markdown",
                    f"Unexpected heading {child.title.text} under {schema.label}", child.span)])
            children.append(self.part_input(child, declaration))
        body = "".join(item.raw if isinstance(item, CodeBlockSyntax) else item.text for item in part.body)
        return PartInput(schema.label, part.title.text, self.properties(part), body, children)

    def changes(self, current: WorkspaceView, previous: Mapping[str, DeltaRecord],
                path: str | None) -> list[DeltaChangeInput]:
        result: list[DeltaChangeInput] = []

        def visit(part: PartSyntax[PropertySyntax]) -> None:
            change = self._change(part, current, previous, path)
            result.append(change)
            if isinstance(change, ModifyDeltaInput):
                for child in part.children:
                    visit_independent(child)

        def visit_independent(part: PartSyntax[PropertySyntax]) -> None:
            if part.annotation and any(item.name.text == "id" for item in part.annotation.items):
                visit(part)
            else:
                for child in part.children:
                    visit_independent(child)

        for part in self.parts:
            visit(part)
        return result

    def _change(self, part: PartSyntax[PropertySyntax], current: WorkspaceView,
                previous: Mapping[str, DeltaRecord], path: str | None) -> DeltaChangeInput:
        identifier, format_name = self.annotation(part, {"id", "type"})
        props = self.properties(part)
        choice = props.get(CHANGE_PROPERTY)
        change: str = ChangeKind.MODIFIED if identifier is not None else ChangeKind.ADDED
        if choice is not None:
            value = choice.items[0] if len(choice.items) == 1 else None
            if not isinstance(value, SymbolSyntax) or value.text not in {*ChangeKind, "DROP"}:
                raise OperationDiagnosticsError([Diagnostic("author.markdown", "Expected ADDED, MODIFIED, MOVE, REMOVED or DROP", part.span)])
            change = value.text

        parent = None
        parent_value = props.get(PARENT_PROPERTY)
        if parent_value is not None:
            atom = parent_value.items[0] if len(parent_value.items) == 1 else None
            if not isinstance(atom, ReferenceSyntax) or not valid_id(atom.target):
                self.fail(part, "Parent needs one reference to an object ID")
            parent = atom.target

        content = replace(part, properties=[prop for prop in part.properties
                          if prop.name.text not in DELTA_SERVICE_PROPERTIES])
        if change == ChangeKind.ADDED and identifier is not None:
            existing = previous.get(identifier)
            if existing is not None and existing.change == ChangeKind.ADDED:
                change = ChangeKind.MODIFIED
        if change == ChangeKind.ADDED:
            if identifier is not None:
                self.fail(part, "Omit the ID on a new object")
            if parent is None:
                schema = self.schema(part, format_name)
            else:
                owner = self._parent(part, parent, current, previous, set())
                if format_name is not None and format_name != owner.format:
                    self.fail(part, f"Parent belongs to {owner.format}")
                format_name = owner.format
                path = path if path is not None else owner.path
                schema = self._slot(part, owner)
            if path is None or format_name is None:
                raise OperationDiagnosticsError([Diagnostic("author.markdown", "A new document needs --path and {type=...}", part.span)])
            data = self.part_input(replace(content, annotation=None), schema)
            return AddDeltaInput(path, format_name, data, schema.label, parent)

        if identifier is None:
            raise OperationDiagnosticsError([Diagnostic("author.markdown", "Keep the ID of the existing object", part.span)])
        if change == ChangeKind.MODIFIED:
            own = own_part(content)
            for child in own.children:
                self._check_owned(child)
            return ModifyDeltaInput(path, identifier, own, parent, format_name)
        if content.properties or content.children or any(
            (item.raw if isinstance(item, CodeBlockSyntax) else item.text).strip() for item in content.body
        ):
            self.fail(part, f"{change} only needs a heading with ID and operation metadata")
        if change == ChangeKind.MOVE:
            return MoveDeltaInput(path, identifier, parent, format_name)
        if change == ChangeKind.REMOVED:
            return RemoveDeltaInput(path, identifier, parent, format_name)
        if parent is not None:
            self.fail(part, "DROP only needs the ID of the draft record")
        return DropDeltaInput(identifier)

    def _check_owned(self, part: PartSyntax[PropertySyntax]) -> None:
        self.annotation(part, set())
        self.properties(part)
        for child in part.children:
            self._check_owned(child)

    def _slot(self, part: PartSyntax[PropertySyntax], parent: ObjectVersion) -> PartSchema:
        candidates = slots(parent, part)
        if len(candidates) != 1:
            raise OperationDiagnosticsError([Diagnostic("author.markdown", "Heading does not match a unique part under Parent", part.span)])
        return candidates[0][1]

    def _parent(self, part: PartSyntax[PropertySyntax], identifier: str, current: WorkspaceView,
                previous: Mapping[str, DeltaRecord], seen: set[str]) -> ObjectVersion:
        node = current.live.get(identifier)
        record = previous.get(identifier)
        if node is not None:
            content = record.part if record is not None and record.change == ChangeKind.MODIFIED else node.part
            path = record.path if record is not None else node.document.path
            return ObjectVersion(identifier, node.format, node.schema, own_part(content), node.parent_id, path, node.source, 0)
        if record is None or record.change != ChangeKind.ADDED or identifier in seen:
            raise OperationDiagnosticsError([Diagnostic("author.markdown", f"Unknown or cyclic Parent {identifier}", part.span)])
        if record.format is None and record.parent_id is not None:
            owner = self._parent(part, record.parent_id, current, previous, seen | {identifier})
            format_name, schema = owner.format, self._slot(record.part, owner)
        elif record.format is not None:
            format_name, schema = record.format, self.schema(record.part, record.format)
        else:
            raise OperationDiagnosticsError([Diagnostic("author.markdown", f"Unknown format for Parent {identifier}", part.span)])
        return ObjectVersion(identifier, format_name, schema, own_part(record.part), record.parent_id,
                             record.path, None, record.order)


def body_edit(source: Source, identifier: str, current: WorkspaceView,
              previous: Mapping[str, DeltaRecord]) -> ModifyDeltaInput:
    """Взять актуальную собственную версию и заменить только её тело."""
    draft = previous.get(identifier)
    node = current.live.get(identifier)
    if draft is not None and draft.change == ChangeKind.REMOVED:
        raise OperationDiagnosticsError([Diagnostic("author.markdown", "DROP the removal before editing its body", draft.part.span)])
    if draft is not None and draft.change != ChangeKind.ADDED and (node is None or draft.previous != node.source):
        raise OperationDiagnosticsError([Diagnostic(
            "delta.previous", "Review the conflicting record against target main and submit the whole object as Markdown.",
            draft.part.span)])
    if draft is not None and draft.change in {ChangeKind.ADDED, ChangeKind.MODIFIED}:
        original = draft.part
    elif node is not None:
        original = node.part
    else:
        raise OperationDiagnosticsError([Diagnostic("author.markdown", f"Object {identifier} was not found", None)])

    parsed = Parser(Lexer()).parse_document(Source(source.name, "# Body\n\n" + source.text))
    if parsed.tree is None or parsed.diagnostics:
        raise OperationDiagnosticsError(parsed.diagnostics)
    if len(parsed.tree.parts) != 1 or parsed.tree.parts[0].children:
        raise OperationDiagnosticsError([Diagnostic("author.markdown",
            "Body input accepts prose and fenced code. Use full Markdown to edit headings.", source.span())])

    part = own_part(original)
    part.body = parsed.tree.parts[0].body
    part.properties = [prop for prop in part.properties if prop.name.text not in DELTA_SERVICE_PROPERTIES]
    return ModifyDeltaInput(None, identifier, part)
