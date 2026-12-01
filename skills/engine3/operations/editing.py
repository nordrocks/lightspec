"""Подготовка полных .edit и атомарная сборка компактной delta.

Изменяемые проекции и их исходные версии живут рядом с delta. Никаких
вызовов CLI, временных каталогов или вложенных файловых транзакций нет.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from copy import deepcopy
import json
from typing import Mapping

from ..core.composition import FeatureWorkspaceComposer
from ..core.delta import DeltaCompiler
from ..core.editing import DocumentEditor, EditError, document_type
from ..core.formats import DocumentValidator
from ..core.formats.controls import MATERIALS
from ..core.models.common import Source
from ..core.models.common.builtins import PREVIOUS_PROPERTY, ChangeKind, Route, Stage
from ..core.models.process import ProcessConfiguration
from ..core.models.syntax import PropertySyntax, SymbolSyntax, ValueSyntax, ReferenceSyntax
from ..core.models.workspace import DocumentInput, Workspace, WorkspaceView
from ..core.process.checks import symbol
from ..core.process.machine import state_fields
from ..core.syntax import Serializer
from ..core.workspace.content import part_id, own_content_hash
from ..core.workspace.labels import synchronized
from .files import WorkspaceFiles, WorkspaceSnapshotReader
from .models.errors import OperationDiagnosticsError, OperationError
from .models.results import OperationResult, operation_failure
from .paths import component_name, relative_path
from .ports import FileChange, FileImage, FileSnapshot, FileTransaction, StorageError


EDIT_STATE = '.edit.json'
MATERIAL_EDITS = '.materials'


def reserved_edit_ids(reader: WorkspaceSnapshotReader) -> set[str]:
    """Учесть ID каркасов, ещё не вошедших в канонические материалы/дельту."""
    result: set[str] = set()
    for area in (reader.layout.active, reader.layout.archive):
        for path, image in reader.subtree(area).items():
            parts = path.split('/')
            if len(parts) != 3 or parts[1:] != [reader.layout.delta, EDIT_STATE]:
                continue
            try:
                state = json.loads(image.content)
                values = state['issued']
                if not isinstance(values, list) or not all(isinstance(item, str) for item in values):
                    raise ValueError('Invalid reserved IDs')
                result.update(values)
            except (KeyError, TypeError, ValueError, UnicodeError) as error:
                raise OperationError('edit.state', 'Invalid reserved editing IDs', area + '/' + path) from error
    return result


@dataclass(frozen=True)
class PreparedEdits:
    reader: WorkspaceSnapshotReader
    updates: Mapping[str, FileImage | None]
    data: dict[str, object]


def edit_path(path: str) -> str:
    relative_path(path)
    if not path.endswith('.md'):
        raise OperationError('edit.path', 'Document paths must end in .md', path)
    return path[:-3] + '.edit'


def edited_path(path: str) -> str:
    relative_path(path)
    if not path.endswith('.edit'):
        raise OperationError('edit.path', 'Editing inputs must end in .edit', path)
    return path[:-5] + '.md'


class DocumentEditingOperations:
    def __init__(self, validator: DocumentValidator, files: WorkspaceFiles,
                 composer: FeatureWorkspaceComposer, configuration: ProcessConfiguration) -> None:
        self.validator, self.files, self.composer, self.configuration = validator, files, composer, configuration
        self.editor = DocumentEditor(validator)
        self.layout, self.storage = files.layout, files.storage

    def root(self, feature: str) -> str:
        return self.layout.active + '/' + component_name(feature)

    def state(self, reader: WorkspaceSnapshotReader, root: str) -> dict[str, object]:
        image = reader.snapshot.files.get(root + '/' + self.layout.delta + '/' + EDIT_STATE)
        if image is None:
            return {'version': 1, 'bases': {}, 'selected': [], 'issued': []}
        try:
            state = json.loads(image.content)
            if (not isinstance(state, dict) or state.get('version') != 1
                    or not isinstance(state.get('bases'), dict)
                    or not all(isinstance(v, str) for v in state['bases'].values())
                    or not all(isinstance(state.get(k), list) and all(isinstance(v, str) for v in state[k])
                               for k in ('selected', 'issued'))):
                raise ValueError('Invalid editing state')
            return state
        except (ValueError, UnicodeError) as error:
            raise OperationError('edit.state', 'Invalid editing metadata', root) from error

    def occupied(self, reader: WorkspaceSnapshotReader) -> set[str]:
        occupied = {item.identifier for item in reader.declarations()}
        for document in reader.knowledge():
            occupied.update(self.editor.nodes([document]))
        occupied.update(reserved_edit_ids(reader))
        return occupied

    @staticmethod
    def strings(state: dict[str, object], key: str) -> set[str]:
        value = state[key]
        assert isinstance(value, list)
        return {item for item in value if isinstance(item, str)}

    @staticmethod
    def bases(state: dict[str, object]) -> dict[str, str]:
        value = state['bases']
        assert isinstance(value, dict)
        return {str(k): str(v) for k, v in value.items()}

    def state_image(self, state: dict[str, object], before: FileImage | None = None) -> FileImage:
        return FileImage((json.dumps(state, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode(),
                         before.mode if before else 0o644)

    def commit(self, identifier: str, intent: str, reader: WorkspaceSnapshotReader,
               updates: Mapping[str, FileImage | None], data: dict[str, object]) -> OperationResult:
        changes = tuple(FileChange(path, reader.snapshot.files.get(path), image)
                        for path, image in sorted(updates.items()) if reader.snapshot.files.get(path) != image)
        receipt = self.storage.commit(FileTransaction(identifier, intent, reader.snapshot, changes))
        return OperationResult(identifier, 'replayed' if receipt.replayed else receipt.status, data=data)

    def workspace(self, reader: WorkspaceSnapshotReader, root: str) -> Workspace:
        spec = reader.document(root + '/' + self.layout.spec)
        deltas = reader.deltas(root)
        if deltas:
            applied = self.composer.compose(reader.knowledge(), reader.completed(), spec, deltas,
                                          declarations=reader.declarations())
            if (self.files.target_main is not None and applied.diagnostics
                    and any(d.code == 'delta.previous' for d in applied.diagnostics)):
                # Только проекция для ручного согласования: намерение фичи на новой
                # цели. Исходные операции и Previous при get не переписываются.
                current = self.editor.nodes(reader.knowledge())
                preview = deepcopy(deltas)
                for document in preview:
                    for node in self.editor.nodes_for_records(document.tree):
                        original = current.get(part_id(node) or '')
                        if original is not None and original.source:
                            for prop in node.properties:
                                if prop.name.text == PREVIOUS_PROPERTY:
                                    prop.value = ValueSyntax([ReferenceSyntax(original.source, original.source)])
                applied = self.composer.compose(reader.knowledge(), reader.completed(), spec, preview,
                                               declarations=reader.declarations())
            view = part_id(spec.tree.parts[0])
            workspace, diagnostics = applied.workspace, applied.diagnostics
        else:
            built = self.composer.base([*reader.knowledge(), *reader.completed()], declarations=reader.declarations())
            view = 'main'
            workspace, diagnostics = built.workspace, built.diagnostics
        if workspace is None or diagnostics:
            raise OperationDiagnosticsError(diagnostics)
        return workspace

    def view(self, reader: WorkspaceSnapshotReader, root: str) -> WorkspaceView:
        workspace = self.workspace(reader, root)
        feature = part_id(reader.document(root + '/' + self.layout.spec).tree.parts[0])
        return workspace.views[feature if feature is not None and feature in workspace.views else 'main']

    def get(self, identifier: str, feature: str, paths: list[str]) -> OperationResult:
        """Выдать проекции и сохранить их .edit один раз; повтор сохраняет правки."""
        try:
            intent = json.dumps({'get': feature, 'paths': paths})
            if self.storage.replay(identifier, intent):
                return OperationResult(identifier, 'replayed')
            root = self.root(feature)
            reader = self.files.open()
            reader.document(root + '/' + self.layout.spec)
            state = self.state(reader, root)
            updates: dict[str, FileImage | None] = {}
            results: list[dict[str, str]] = []
            view = None
            base = {part_id(doc.tree.parts[0]): doc for doc in reader.knowledge()}
            bases = self.bases(state)
            selected = self.strings(state, 'selected')
            for path in dict.fromkeys(paths):
                relative_path(path)
                explicit_main = path.startswith(self.layout.main + '/')
                if explicit_main:
                    path = path[len(self.layout.main) + 1:]
                elif path.startswith(root + '/'):
                    path = path[len(root) + 1:]
                material_kind = None if explicit_main else next((kind for kind in MATERIALS
                    if path in (kind, getattr(self.layout, kind))), None)
                physical = root + '/' + getattr(self.layout, material_kind) if material_kind else ''
                if material_kind:
                    path = getattr(self.layout, material_kind)
                destination = root + '/' + self.layout.delta + '/' + (
                    MATERIAL_EDITS + '/' + material_kind + '.edit' if material_kind else edit_path(path))
                if any(item['edit'] == destination for item in results):
                    continue
                existing = reader.snapshot.files.get(destination)
                if existing is not None:
                    text = existing.content.decode('utf-8')
                else:
                    if physical:
                        tree = reader.document(physical).tree
                        state['issued'] = sorted(self.strings(state, 'issued')
                            | set(self.editor.nodes([DocumentInput(path, tree)])))
                    else:
                        if view is None:
                            view = self.view(reader, root)
                        document = next((doc for doc in view.documents if doc.path == path), None)
                        if document is None:
                            raise OperationError('edit.path', 'Document not found in feature', path)
                        tree = synchronized(document.tree, view)
                        if part_id(tree.parts[0]) in selected:
                            raise OperationError('edit.missing_projection',
                                'The working .edit was moved or deleted; use its current path or explicitly restore the file', path)
                        selected.update(self.editor.nodes([DocumentInput(path, tree)]))
                        original = base.get(part_id(tree.parts[0]))
                        if original is not None:
                            bases.setdefault(original.path, Serializer().document(original.tree))
                    text = self.editor.guided(tree)
                    updates[destination] = FileImage(text.encode())
                results.append({'path': path, 'edit': destination, 'markdown': text})
            state.update(bases=bases, selected=sorted(selected))
            state_path = root + '/' + self.layout.delta + '/' + EDIT_STATE
            updates[state_path] = self.state_image(state, reader.snapshot.files.get(state_path))
            return self.commit(identifier, intent, reader, updates,
                               {'documents': results})
        except (EditError, OperationError, StorageError, OperationDiagnosticsError) as error:
            return self.failure(identifier, error)

    def create(self, identifier: str, feature: str, kind: str, path: str | None,
               title: str | None) -> OperationResult:
        try:
            intent = json.dumps({'create': feature, 'format': kind, 'path': path, 'title': title})
            if self.storage.replay(identifier, intent):
                return OperationResult(identifier, 'replayed')
            root = self.root(feature)
            reader = self.files.open()
            spec = reader.document(root + '/' + self.layout.spec)
            if symbol(spec.tree.parts[0], self.configuration.names['stage']) == Stage.CLOSED:
                raise OperationError('edit.stage', 'Closed features cannot create documents')
            if kind in MATERIALS:
                if kind == 'spec':
                    raise OperationError('edit.material', 'Use new to create a feature and spec')
                path = getattr(self.layout, kind)
                destination = root + '/' + self.layout.delta + '/' + MATERIAL_EDITS + '/' + kind + '.edit'
                occupied_path = root + '/' + path
            else:
                if path is None:
                    raise OperationError('edit.path', 'Provide the logical path of the new document')
                if path.startswith(MATERIAL_EDITS + '/'):
                    raise OperationError('edit.path', 'Reserved material editing directory', path)
                destination = root + '/' + self.layout.delta + '/' + edit_path(path)
                occupied_path = self.layout.main + '/' + path
            if destination in reader.snapshot.files or occupied_path in reader.snapshot.files:
                raise OperationError('edit.occupied', 'Document already exists; use get', path)
            state = self.state(reader, root)
            occupied = self.occupied(reader)
            tree = self.editor.skeleton(kind, title, occupied)
            ids = set(self.editor.nodes([DocumentInput(path, tree)]))
            text = self.editor.guided(tree)
            state['issued'] = sorted(self.strings(state, 'issued') | ids)
            state_path = root + '/' + self.layout.delta + '/' + EDIT_STATE
            updates = {destination: FileImage(text.encode()),
                       state_path: self.state_image(state, reader.snapshot.files.get(state_path))}
            return self.commit(identifier, intent,
                               reader, updates, {'ids': sorted(ids), 'path': path, 'edit': destination, 'markdown': text})
        except (EditError, OperationError, StorageError, OperationDiagnosticsError) as error:
            return self.failure(identifier, error)

    def new(self, identifier: str, feature: str, route: str, title: str | None) -> OperationResult:
        try:
            intent = json.dumps({'new': feature, 'route': route, 'title': title})
            if self.storage.replay(identifier, intent):
                return OperationResult(identifier, 'replayed')
            root = self.root(feature)
            reader = self.files.open_current() if self.files.target_main is None else self.files.open()
            if reader.subtree(root) or reader.subtree(self.layout.archive + '/' + component_name(feature)):
                raise OperationError('edit.occupied', 'Feature already exists', feature)
            occupied = self.occupied(reader)
            tree = self.editor.skeleton('spec', title or feature, occupied)
            fields = {'stage': Stage.DRAFT.value, 'route': route}
            for key, value in fields.items():
                name = self.configuration.names[key]
                tree.parts[0].properties = [p for p in tree.parts[0].properties if p.name.text != name]
                tree.parts[0].properties.append(PropertySyntax(SymbolSyntax(name), ValueSyntax([SymbolSyntax(value)])))
            ranks = {prop.name: i for i, prop in enumerate(self.editor.schema('spec').properties)}
            tree.parts[0].properties.sort(key=lambda prop: ranks.get(prop.name.text, len(ranks)))
            state = {'version': 1, 'bases': {}, 'selected': [],
                     'issued': list(self.editor.nodes([DocumentInput(self.layout.spec, tree)]))}
            target = root + '/' + self.layout.delta + '/' + MATERIAL_EDITS + '/spec.edit'
            text = self.editor.guided(tree)
            updates = {root + '/' + self.layout.spec: FileImage(Serializer().document(tree).encode()),
                       target: FileImage(text.encode()),
                       root + '/' + self.layout.delta + '/' + EDIT_STATE: self.state_image(state)}
            return self.commit(identifier, intent, reader, updates,
                {'ids': state['issued'], 'path': root + '/' + self.layout.spec, 'edit': target,
                 'markdown': text, **state_fields(Route(route), Stage.DRAFT)})
        except (EditError, OperationError, StorageError, OperationDiagnosticsError) as error:
            return self.failure(identifier, error)

    def prepare(self, reader: WorkspaceSnapshotReader, feature: str) -> PreparedEdits:
        """Подготовить весь набор в памяти; вызывающий проверяет/фиксирует транзакцию."""
        root = self.root(feature)
        prefix = root + '/' + self.layout.delta
        inputs = {path: image for path, image in reader.subtree(prefix).items() if path.endswith('.edit')}
        state_path = prefix + '/' + EDIT_STATE
        if not inputs and state_path not in reader.snapshot.files:
            return PreparedEdits(reader, {}, {'ids': [], 'paths': []})
        state = self.state(reader, root)
        spec = reader.document(root + '/' + self.layout.spec)
        feature_id = part_id(spec.tree.parts[0])
        if feature_id is None:
            raise OperationError('edit.feature', 'Feature has no ID')
        bases = [DocumentInput(path, self.editor.parse(Source(path, text))) for path, text in self.bases(state).items()]
        known = self.editor.nodes(bases)
        for name in (self.layout.spec, self.layout.plan, self.layout.testrun):
            physical = root + '/' + name
            if physical in reader.snapshot.files:
                material_document = reader.document(physical)
                kind = document_type(material_document.tree)
                if (part_id(material_document.tree.parts[0]) in self.strings(state, 'issued')
                        and MATERIAL_EDITS + '/' + kind + '.edit' not in inputs):
                    raise EditError('Restore the working .edit of saved feature material: ' + name)
                known.update(self.editor.nodes([material_document]))
        previous = DeltaCompiler().compile(feature_id, reader.deltas(root))
        if previous.batch is None or previous.diagnostics:
            raise OperationDiagnosticsError(previous.diagnostics)
        allowed = self.strings(state, 'issued') | {r.identifier for r in previous.batch.records if r.change == ChangeKind.ADDED}
        occupied = self.occupied(reader) | allowed
        issued_before = set(allowed)
        desired: list[DocumentInput] = []
        all_documents: list[DocumentInput] = []
        material_updates: dict[str, FileImage | None] = {}
        work_trees = {}
        for path, image in sorted(inputs.items()):
            logical = edited_path(path)
            tree = self.editor.parse(Source(prefix + '/' + path, image.content.decode('utf-8')))
            kind = document_type(tree)
            material = kind in MATERIALS
            if material and logical != MATERIAL_EDITS + '/' + kind + '.md':
                raise EditError('Material edits retain their .materials/<format>.edit path')
            if not material and path.startswith(MATERIAL_EDITS + '/'):
                raise EditError('The .materials directory contains only feature materials')
            tree = self.editor.normalize(tree, feature_id, known, occupied, allowed, material=material)
            if kind == 'spec':
                if part_id(tree.parts[0]) != feature_id:
                    raise EditError('Keep the feature spec ID')
                for role in ('stage', 'route'):
                    name = self.configuration.names[role]
                    original_control = next(p for p in spec.tree.parts[0].properties if p.name.text == name)
                    tree.parts[0].properties = [p for p in tree.parts[0].properties if p.name.text != name] + [original_control]
                ranks = {prop.name: i for i, prop in enumerate(self.editor.schema('spec').properties)}
                tree.parts[0].properties.sort(key=lambda prop: ranks.get(prop.name.text, len(ranks)))
            validated = self.validator.validate(tree)
            if validated.diagnostics:
                raise OperationDiagnosticsError(validated.diagnostics)
            all_documents.append(DocumentInput(logical, tree))
            if material:
                material_path = root + '/' + getattr(self.layout, kind)
                before = reader.snapshot.files.get(material_path)
                material_updates[material_path] = FileImage(Serializer().document(tree).encode(), before.mode if before else 0o644)
            else:
                desired.append(DocumentInput(logical, tree))
            work_trees[prefix + '/' + path] = tree
        self.editor.nodes(all_documents)  # Включая коллизии между материалами и знаниями.
        nodes = self.editor.nodes(desired)
        original_nodes = self.editor.nodes(bases)
        current_nodes = self.editor.nodes(reader.knowledge())
        selected = self.strings(state, 'selected') | set(original_nodes) | set(nodes)
        local_changed = set(nodes) - set(original_nodes)
        for key, original in list(original_nodes.items()):
            wanted, current = nodes.get(key), current_nodes.get(key)
            local_body = wanted is not None and own_content_hash(wanted.part) != own_content_hash(original.part)
            local_place = wanted is not None and (wanted.path, wanted.parent) != (original.path, original.parent)
            if wanted is not None and not local_body and not local_place:
                continue
            if wanted is not None:
                local_changed.add(key)
            if current is None:
                if wanted is None:
                    del original_nodes[key]  # Уже удалено целевой стороной.
                    continue
                raise EditError(f'Object {key} was deleted from target main', 'edit.conflict')
            remote_body = own_content_hash(current.part) != own_content_hash(original.part)
            remote_place = (current.path, current.parent) != (original.path, original.parent)
            overlap = (wanted is None and (remote_body or remote_place)
                or local_body and remote_body and wanted is not None
                    and own_content_hash(wanted.part) != own_content_hash(current.part)
                or local_place and remote_place and wanted is not None
                    and (wanted.path, wanted.parent) != (current.path, current.parent))
            if overlap and self.files.target_main is None:
                raise EditError(f'Object {key} changed in target main; review target and submit merged documents with --target-main-root', 'edit.conflict')
            if wanted is not None and not local_place and remote_place:
                nodes[key] = replace(wanted, path=current.path, parent=current.parent)
            if wanted is not None and (own_content_hash(wanted.part) == own_content_hash(current.part)
                    and (wanted.path, wanted.parent) == (current.path, current.parent)):
                original_nodes[key] = current  # Совпавшее изменение уже есть в цели.
        def effective_path(key: str, seen: frozenset[str] = frozenset()) -> str:
            if key in seen:
                raise EditError('Cyclic object placement')
            wanted = nodes[key]
            if wanted.parent in nodes:
                assert wanted.parent is not None
                return effective_path(wanted.parent, seen | {key})
            original, current = original_nodes.get(key), current_nodes.get(key)
            if original and current and (wanted.path, wanted.parent) == (original.path, original.parent):
                return current.path
            return wanted.path
        for key in local_changed:
            nodes[key] = replace(nodes[key], path=effective_path(key))
        documents = self.editor.changes(original_nodes, nodes, previous.batch.records, selected, feature_id, current_nodes)
        updates: dict[str, FileImage | None] = {prefix + '/' + path: None for path in reader.subtree(prefix) if path.endswith('.md')}
        updates.update({prefix + '/' + doc.path: FileImage(Serializer().document(doc.tree).encode()) for doc in documents})
        updates.update(material_updates)
        # После успешной сборки рабочая проекция будет содержать также независимые
        # изменения цели, поэтому следующая сборка сравнивается с этой версией T.
        state.update(selected=sorted(selected), issued=sorted(allowed), bases={
            doc.path: Serializer().document(doc.tree) for doc in reader.knowledge()
            if part_id(doc.tree.parts[0]) in selected})
        updates[state_path] = self.state_image(state, reader.snapshot.files.get(state_path))
        virtual = dict(reader.snapshot.files)
        for path, replacement in updates.items():
            if replacement is None:
                virtual.pop(path, None)
            else:
                virtual[path] = replacement
        prepared_reader = WorkspaceSnapshotReader(FileSnapshot(reader.snapshot.scopes, virtual), self.layout, reader.target_main)
        current_spec = prepared_reader.document(root + '/' + self.layout.spec)
        composed = self.composer.compose(prepared_reader.knowledge(), prepared_reader.completed(), current_spec,
            prepared_reader.deltas(root), declarations=prepared_reader.declarations())
        if composed.workspace is None or composed.diagnostics:
            raise OperationDiagnosticsError(composed.diagnostics)
        view = composed.workspace.views[feature_id]
        materials = [prepared_reader.document(root + '/' + getattr(self.layout, name)) for name in ('plan', 'testrun')
                     if root + '/' + getattr(self.layout, name) in virtual]
        attached = self.composer.attach(view, materials, declarations=prepared_reader.declarations(),
            current={'spec': feature_id, **{document_type(d.tree): part_id(d.tree.parts[0]) or '' for d in materials}})
        if attached.workspace is None or attached.diagnostics:
            raise OperationDiagnosticsError(attached.diagnostics)
        projected = {part_id(doc.tree.parts[0]): doc for doc in view.documents}
        work_updates: dict[str, FileImage | None] = {path: None for path in work_trees}
        work_replacements: dict[str, FileImage] = {}
        for path, tree in work_trees.items():
            if document_type(tree) not in MATERIALS:
                result_document = projected.get(part_id(tree.parts[0]))
                if result_document is None:
                    continue
                tree = result_document.tree
                destination = prefix + '/' + edit_path(result_document.path)
                if destination != path:
                    path = destination
            text = self.editor.guided(synchronized(tree, attached.workspace.views['main']))
            original_image = reader.snapshot.files.get(path)
            work_replacements[path] = FileImage(text.encode(), original_image.mode if original_image else 0o644)
        updates.update(work_updates)
        updates.update(work_replacements)
        # Синхронизация подписей в compact-дельте также не меняет собственные версии.
        for doc in documents:
            compact_path = prefix + '/' + doc.path
            before = reader.snapshot.files.get(compact_path)
            updates[compact_path] = FileImage(Serializer().document(synchronized(doc.tree, view)).encode(),
                                            before.mode if before else 0o644)
        for path, replacement in updates.items():
            if replacement is None:
                virtual.pop(path, None)
            else:
                virtual[path] = replacement
        prepared_reader = WorkspaceSnapshotReader(FileSnapshot(reader.snapshot.scopes, virtual), self.layout, reader.target_main)
        assigned_nodes = dict(nodes)
        for tree in work_trees.values():
            kind = document_type(tree)
            if kind in MATERIALS:
                assigned_nodes.update(self.editor.nodes([DocumentInput(getattr(self.layout, kind), tree)]))
        return PreparedEdits(prepared_reader, updates,
            {'ids': sorted(allowed - issued_before), 'paths': [d.path for d in documents], 'documents': sorted(inputs),
             'assigned': [{'id': key, 'path': doc.path, 'title': doc.part.title.text, 'part': doc.schema.label}
                          for key, doc in sorted(assigned_nodes.items())
                          if key in allowed - issued_before]})

    def compile(self, identifier: str, feature: str) -> OperationResult:
        try:
            intent = json.dumps({'documents': feature})
            if self.storage.replay(identifier, intent):
                return OperationResult(identifier, 'replayed')
            reader = self.files.open()
            root = self.root(feature)
            spec = reader.document(root + '/' + self.layout.spec)
            if symbol(spec.tree.parts[0], self.configuration.names['stage']) == Stage.CLOSED:
                raise OperationError('edit.stage', 'A closed feature cannot be edited')
            prepared = self.prepare(reader, feature)
            updates = dict(prepared.updates)
            updates.update(self.files.target_updates(reader))
            return self.commit(identifier, intent, reader, updates, prepared.data)
        except (EditError, OperationError, StorageError, OperationDiagnosticsError) as error:
            return self.failure(identifier, error)

    @staticmethod
    def failure(identifier: str, error: EditError | OperationError | StorageError | OperationDiagnosticsError) -> OperationResult:
        if isinstance(error, EditError):
            return OperationResult(identifier, 'failed', diagnostics=error.diagnostics)
        return operation_failure(identifier, error)
