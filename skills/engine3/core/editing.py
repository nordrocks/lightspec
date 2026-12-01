"""Полные редактируемые документы и компактные изменения по устойчивым ID.

Файлов, стадий и названий проектных разделов здесь нет. Подсказки строятся
из итоговой схемы; отдельный маркированный комментарий не является содержанием.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, replace
import re
from typing import Iterable, Mapping

from .identifiers import issue_id, valid_id
from .models.common import Diagnostic, Source
from .models.common.builtins import (
    CHANGE_PROPERTY, DELTA_SERVICE_PROPERTIES, PARENT_PROPERTY, PREVIOUS_PROPERTY,
    SOURCE_PROPERTY, ChangeKind,
)
from .models.delta import DeltaRecord
from .models.formats import EnumType, PartSchema, PropertySchema, ReferenceListType, ReferenceType
from .models.syntax import (
    AnnotationItemSyntax, AnnotationSyntax, DocumentSyntax, PartSyntax, PropertySyntax,
    ReferenceSyntax, StringSyntax, SymbolSyntax, TextSyntax, ValueSyntax,
)
from .models.workspace import DocumentInput
from .formats import DocumentValidator
from .formats.annotations import Annotations
from .syntax import Lexer, Parser, Serializer
from .workspace.content import own_content_hash, own_part, part_id


GUIDE = '<!-- lightspec:guide\n'


class EditError(ValueError):
    def __init__(self, message: str, code: str = 'edit.input') -> None:
        self.diagnostics = [Diagnostic(code, message, None)]
        super().__init__(message)


def strip_guidance(text: str) -> str:
    """Удалить только подсказки движка, сохранив обычные комментарии и код."""
    lines = text.splitlines(keepends=True)
    output: list[str] = []
    fence = ''
    width = 0
    in_guide = False
    for line in lines:
        mark = re.match(r'^ {0,3}(`{3,}|~{3,})', line)
        if not in_guide and mark:
            run = mark.group(1)
            if not fence:
                fence, width = run[0], len(run)
            elif run[0] == fence and len(run) >= width and not line[mark.end():].strip():
                fence = ''
            output.append(line)
            continue
        if not fence and not in_guide and line.strip() == '<!-- lightspec:guide':
            in_guide = True
            output.append('\r\n' if line.endswith('\r\n') else '\n' if line.endswith('\n') else '\r' if line.endswith('\r') else '')
        elif in_guide:
            output.append('\r\n' if line.endswith('\r\n') else '\n' if line.endswith('\n') else '\r' if line.endswith('\r') else '')
            if line.strip() == '-->':
                in_guide = False
        else:
            output.append(line)
    if in_guide:
        raise EditError('Unclosed editing guidance comment')
    return ''.join(output)


def explanation(text: str) -> str:
    return re.sub(r'<!--|-->', '', text).strip()


def guide(text: str) -> str:
    return GUIDE + text.replace('-->', '-- >').strip() + '\n-->\n'


def annotation(kind: str | None, identifier: str | None) -> AnnotationSyntax | None:
    items = []
    if kind is not None:
        items.append(AnnotationItemSyntax(SymbolSyntax('type'), SymbolSyntax(kind)))
    if identifier is not None:
        items.append(AnnotationItemSyntax(SymbolSyntax('id'), StringSyntax(identifier)))
    return AnnotationSyntax(items) if items else None


def document_type(tree: DocumentSyntax) -> str:
    if len(tree.parts) != 1 or tree.parts[0].level != 1:
        raise EditError('An edited file must contain one complete level-1 document')
    root = tree.parts[0]
    return next((item.value.text for item in (root.annotation.items if root.annotation else ())
                 if item.name.text == 'type' and isinstance(item.value, SymbolSyntax)), '')


def property_text(prop: PropertySchema) -> str:
    kind = prop.value_type
    if isinstance(kind, EnumType):
        value = ' | '.join(kind.members)
    elif isinstance(kind, (ReferenceType, ReferenceListType)):
        reference = kind.reference if isinstance(kind, ReferenceListType) else kind
        targets = ', '.join(t.format + ('.' + t.part if t.part else '') for t in reference.targets)
        value = ('список ссылок' if isinstance(kind, ReferenceListType) else 'ссылка') + ' на ' + targets
    else:
        value = 'текст в кавычках'
    condition = '' if prop.when is None else f'; при {prop.when.property}: {" | ".join(prop.when.alternatives)}'
    return f'{prop.name}: {value}; {"обязательно" if prop.count.minimum else "необязательно"}{condition}. ' + explanation(prop.description)


@dataclass(frozen=True)
class EditNode:
    path: str
    kind: str
    part: PartSyntax[PropertySyntax]
    schema: PartSchema
    parent: str | None

    @property
    def source(self) -> str | None:
        return next((atom.target for prop in self.part.properties if prop.name.text == SOURCE_PROPERTY
                     for atom in prop.value.items if isinstance(atom, ReferenceSyntax)), None)


class DocumentEditor:
    def __init__(self, validator: DocumentValidator) -> None:
        self.validator = validator
        self.parser = Parser(Lexer())

    def parse(self, source: Source) -> DocumentSyntax:
        parsed = self.parser.parse_document(Source(source.name, strip_guidance(source.text)))
        if parsed.tree is None or parsed.diagnostics:
            error = EditError('Invalid edited Markdown')
            error.diagnostics = parsed.diagnostics
            raise error
        document_type(parsed.tree)
        return parsed.tree

    def schema(self, kind: str) -> PartSchema:
        schema = self.validator.catalog.schemas.get(kind)
        if schema is None:
            raise EditError(f'Unknown document format {kind}')
        return schema.root

    def nodes_for_records(self, tree: DocumentSyntax) -> Iterable[PartSyntax[PropertySyntax]]:
        """Обход сырых записей, включая части без корня полного документа."""
        def walk(part: PartSyntax[PropertySyntax]) -> Iterable[PartSyntax[PropertySyntax]]:
            if part_id(part):
                yield part
            for child in part.children:
                yield from walk(child)
        for part in tree.parts:
            yield from walk(part)

    def child_schema(self, parent: PartSchema, part: PartSyntax[PropertySyntax]) -> PartSchema:
        fixed = next((child for child in parent.children if child.title == part.title.text), None)
        result = fixed or next((child for child in parent.children if child.title is None), None)
        if result is None or result.level != part.level:
            raise EditError(f'Unexpected heading {part.title.text} under {parent.label}')
        return result

    def skeleton(self, kind: str, title: str | None, occupied: set[str]) -> DocumentSyntax:
        root = self._skeleton(self.schema(kind), occupied, identifiers=True)
        root.title = TextSyntax(title or root.title.text)
        root.annotation = annotation(kind, part_id(root))
        return DocumentSyntax(parts=[root])

    def _skeleton(self, schema: PartSchema, occupied: set[str], *, identifiers: bool) -> PartSyntax[PropertySyntax]:
        identifier = issue_id(occupied) if schema.identifiable and identifiers else None
        if identifier:
            occupied.add(identifier)
        part: PartSyntax[PropertySyntax] = PartSyntax(schema.level,
            TextSyntax(schema.title or f'<Название {schema.label}>'), annotation(None, identifier))
        values: dict[str, str] = {}
        for prop in schema.properties:
            if prop.name in DELTA_SERVICE_PROPERTIES or not prop.count.minimum:
                continue
            if prop.when and values.get(prop.when.property) not in prop.when.alternatives:
                continue
            if isinstance(prop.value_type, EnumType):
                value = prop.value_type.members[0]
                values[prop.name] = value
                part.properties.append(PropertySyntax(SymbolSyntax(prop.name), ValueSyntax([SymbolSyntax(value)])))
            elif not isinstance(prop.value_type, (ReferenceType, ReferenceListType)):
                part.properties.append(PropertySyntax(SymbolSyntax(prop.name), ValueSyntax([StringSyntax('')])))
        for child in schema.children:
            if child.when and values.get(child.when.property) not in child.when.alternatives:
                continue
            for _ in range(child.count.minimum):
                part.children.append(self._skeleton(child, occupied, identifiers=identifiers))
        return part

    def guided(self, tree: DocumentSyntax) -> str:
        kind = document_type(tree)
        def render(part: PartSyntax[PropertySyntax], schema: PartSchema) -> str:
            clean = replace(deepcopy(part), children=[],
                            properties=[p for p in part.properties if p.name.text not in DELTA_SERVICE_PROPERTIES])
            notes = [explanation(schema.description)] if schema.description else []
            notes.extend(property_text(p) for p in schema.properties if p.name not in DELTA_SERVICE_PROPERTIES)
            if schema.body == 'required':
                notes.append('Собственный текст раздела обязателен.')
            if schema.count.maximum is None or schema.count.maximum > 1:
                notes.append(f'Число разделов этой роли: {schema.count}.')
            if notes:
                clean.body.insert(0, TextSyntax(guide('\n'.join(notes))))
            text = Serializer().document(DocumentSyntax(parts=[clean])).rstrip() + '\n'
            for child_schema in schema.children:
                matching = [c for c in part.children if self.child_schema(schema, c) is child_schema]
                if matching:
                    for child in matching:
                        text += '\n' + render(child, child_schema)
                else:
                    sample = self._skeleton(child_schema, set(), identifiers=False)
                    sample_text = Serializer().document(DocumentSyntax(parts=[sample]))
                    condition = '' if child_schema.when is None else f' При {child_schema.when.property}: {" | ".join(child_schema.when.alternatives)}.'
                    fields = '\n'.join(property_text(p) for p in child_schema.properties if p.name not in DELTA_SERVICE_PROPERTIES)
                    text += '\n' + guide(f'{"Необязательный" if not child_schema.count.minimum else "Обязательный"} раздел; число: {child_schema.count}.{condition}\n'
                        + explanation(child_schema.description) + '\n' + fields + '\n\n' + sample_text)
            return text
        return render(tree.parts[0], self.schema(kind))

    def normalize(self, tree: DocumentSyntax, feature: str, known: Mapping[str, EditNode],
                  occupied: set[str], allowed: set[str], *, material: bool = False) -> DocumentSyntax:
        result = deepcopy(tree)
        kind = document_type(result)
        def visit(part: PartSyntax[PropertySyntax], schema: PartSchema, root: bool = False) -> None:
            diagnostics: list[Diagnostic] = []
            Annotations(diagnostics, 'edit').read(part.annotation,
                ({'type'} if root else set()) | ({'id'} if schema.identifiable else set()), set(), part.span)
            if diagnostics:
                error = EditError('Invalid document annotation')
                error.diagnostics = diagnostics
                raise error
            identifier = part_id(part)
            if (identifier is None and part.annotation
                    and any(item.name.text == 'id' for item in part.annotation.items)):
                raise EditError('Object IDs must be quoted valid IDs')
            if schema.identifiable:
                if identifier is None:
                    identifier = issue_id(occupied)
                    occupied.add(identifier)
                    allowed.add(identifier)
                elif not valid_id(identifier):
                    raise EditError(f'Invalid ID {identifier}')
                elif identifier not in known and identifier in occupied and identifier not in allowed:
                    raise EditError(f'ID {identifier} belongs outside the edited document set')
                elif identifier not in known and identifier not in allowed:
                    # Адрес нового объекта можно задать до появления ссылок на него.
                    # Коллизии с чужими объектами проверены выше, внутри пакета — nodes.
                    allowed.add(identifier)
                    occupied.add(identifier)
                old = known.get(identifier)
                if old and (old.kind != kind or old.schema.label != schema.label):
                    raise EditError(f'Object {identifier} must retain its format and role')
                part.annotation = annotation(kind if root else None, identifier)
            else:
                if identifier:
                    raise EditError(f'{schema.label} does not allow an ID')
                part.annotation = annotation(kind if root else None, None)
            part.properties = [p for p in part.properties if p.name.text not in DELTA_SERVICE_PROPERTIES]
            # Подсказки добавляют разделяющие пустые строки, но не содержание.
            # Убираются только граничные переводы; внутренний Markdown остаётся.
            for edge in (0, -1):
                while part.body:
                    fragment = part.body[edge]
                    if not isinstance(fragment, TextSyntax) or fragment.text.strip('\r\n'):
                        break
                    part.body.pop(edge)
            if part.body and isinstance(part.body[0], TextSyntax):
                part.body[0] = TextSyntax(part.body[0].text.lstrip('\r\n'))
            if part.body and isinstance(part.body[-1], TextSyntax):
                part.body[-1] = TextSyntax(part.body[-1].text.rstrip('\r\n') + '\n')
            if schema.identifiable and not material and any(p.name == SOURCE_PROPERTY for p in schema.properties):
                old = known.get(identifier or '')
                source = old.source if old and old.source else feature
                part.properties.insert(0, PropertySyntax(SymbolSyntax(SOURCE_PROPERTY), ValueSyntax([ReferenceSyntax(source, source)])))
            for child in part.children:
                visit(child, self.child_schema(schema, child))
        visit(result.parts[0], self.schema(kind), True)
        return result

    def nodes(self, documents: Iterable[DocumentInput]) -> dict[str, EditNode]:
        result: dict[str, EditNode] = {}
        for doc in documents:
            kind = document_type(doc.tree)
            def visit(part: PartSyntax[PropertySyntax], schema: PartSchema, parent: str | None) -> None:
                identifier = part_id(part)
                if identifier:
                    if identifier in result:
                        raise EditError(f'Duplicate ID {identifier} in edited documents')
                    result[identifier] = EditNode(doc.path, kind, part, schema, parent)
                for child in part.children:
                    visit(child, self.child_schema(schema, child), identifier or parent)
            visit(doc.tree.parts[0], self.schema(kind), None)
        return result

    def changes(self, base: Mapping[str, EditNode], desired: Mapping[str, EditNode],
                previous: Iterable[DeltaRecord], selected: set[str], feature: str,
                versions: Mapping[str, EditNode] | None = None) -> tuple[DocumentInput, ...]:
        records = {r.identifier: (r.path, deepcopy(r.part)) for r in previous if r.identifier not in selected}
        groups: dict[tuple[str, str, str], list[str]] = {}
        for key, node in desired.items():
            if node.parent is not None:
                groups.setdefault((node.parent, node.kind, node.schema.label), []).append(key)
        for group, wanted_order in groups.items():
            before = [key for key, node in base.items()
                      if (node.parent, node.kind, node.schema.label) == group and key in wanted_order]
            expected_order = before + [key for key in wanted_order if key not in before]
            if wanted_order != expected_order:
                raise EditError('Existing sibling order is retained; append new or moved objects after existing siblings', 'edit.order')
        absent = set(base) - set(desired)
        for identifier in dict.fromkeys([*desired, *base]):
            old, new = base.get(identifier), desired.get(identifier)
            if new is None:
                assert old is not None
                if old.parent in absent:
                    continue  # Удаление владельца включает оставшихся внутри детей.
                kind = ChangeKind.REMOVED
                target = old
                part = replace(deepcopy(old.part), properties=[], children=[], body=[])
            else:
                target = new
                same_body = old is not None and own_content_hash(old.part) == own_content_hash(new.part)
                same_place = old is not None and (old.path, old.parent) == (new.path, new.parent)
                if same_body and same_place:
                    continue
                if (same_body and old is not None and old.parent is not None and new.parent is not None
                        and old.parent == new.parent and new.parent in desired
                        and old.parent in base and base[old.parent].path != desired[new.parent].path):
                    continue  # Путь неизменённого ребёнка следует за перенесённым владельцем.
                kind = ChangeKind.ADDED if old is None else ChangeKind.MOVE if same_body else ChangeKind.MODIFIED
                part = own_part(deepcopy(new.part))
                if kind == ChangeKind.MOVE:
                    part.properties, part.children, part.body = [], [], []
            props = [p for p in part.properties if p.name.text not in DELTA_SERVICE_PROPERTIES]
            service = [PropertySyntax(SymbolSyntax(CHANGE_PROPERTY), ValueSyntax([SymbolSyntax(kind.value)]))]
            if target.parent:
                service.append(PropertySyntax(SymbolSyntax(PARENT_PROPERTY), ValueSyntax([ReferenceSyntax(target.parent, target.parent)])))
            if old is not None:
                expected = versions.get(identifier, old) if versions is not None else old
                if expected.source is None:
                    raise EditError(f'Base object {identifier} has no source revision')
                service.append(PropertySyntax(SymbolSyntax(PREVIOUS_PROPERTY), ValueSyntax([ReferenceSyntax(expected.source, expected.source)])))
            if kind != ChangeKind.REMOVED:
                service.append(PropertySyntax(SymbolSyntax(SOURCE_PROPERTY), ValueSyntax([ReferenceSyntax(feature, feature)])))
            part.properties = service + props
            records[identifier] = target.path, part
        paths: dict[str, list[PartSyntax[PropertySyntax]]] = {}
        for path, part in records.values():
            paths.setdefault(path, []).append(part)
        return tuple(DocumentInput(path, DocumentSyntax(parts=parts)) for path, parts in sorted(paths.items()))
