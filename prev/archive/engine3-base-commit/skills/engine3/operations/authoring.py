"""Создание материалов и подготовка delta с ID/метаданными из контекста."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, replace
import json

from ..core.delta import DeltaApplier, DeltaCompiler
from ..core.delta.applier import full_commit
from ..core.formats import DocumentFactory
from ..core.history import HistoryChecker
from ..core.history.checker import version_data
from ..core.delta.state import versions
from ..core.identifiers import issue_id
from ..core.models.common.builtins import ChangeKind, Route
from ..core.models.formats import PartInput, ReferenceType
from ..core.models.syntax import (
    DocumentSyntax, PropertySyntax, ReferenceSyntax, StringSyntax, SymbolSyntax, ValueSyntax,
)
from ..core.models.workspace import DocumentInput, HistoryInput
from ..core.process.checks import symbol
from ..core.syntax import Lexer, Parser
from ..core.workspace import WorkspaceBuilder
from ..core.workspace.content import part_id
from .loader import InvalidDocuments, SnapshotReader
from .models.results import OperationResult
from .paths import relative_path
from .ports import FileChange, FileImage, FileTransaction, StorageError


SERVICE = {"Change", "Parent", "Previous", "Source"}


def value(atom):
    return ValueSyntax([atom])


class Authoring:
    """Данные содержания — PartInput; поля процесса и идентичность задаёт ядро.

    Все записи используют тот же StoragePort/журнал. Правка содержания
    существующих материалов допускается агентом с сохранением их ID;
    согласования снимаются отдельным событием StateMachine.
    """

    def __init__(self, operations):
        self.operations = operations
        self.validator, self.storage, self.layout = operations.validator, operations.storage, operations.layout
        self.factory = DocumentFactory(self.validator, Parser(Lexer()))

    def _snapshot(self):
        snapshot = self.storage.snapshot((self.layout.main, self.layout.archive, self.layout.active))
        return SnapshotReader(snapshot, self.layout)

    def _context(self, reader, spec=None):
        completed = reader.completed()
        history = tuple(HistoryInput(part_id(entry.spec.tree.parts[0]), doc) for entry in completed for doc in entry.deltas)
        docs = [*reader.knowledge(), *(entry.spec for entry in completed)]
        if spec is not None:
            docs.append(spec)
        built = WorkspaceBuilder(self.validator).build(docs, history=history)
        if not built.ok:
            raise InvalidDocuments(built.diagnostics)
        checked = HistoryChecker(self.validator).check(built.workspace.views["main"], completed)
        if not checked.ok:
            raise InvalidDocuments(checked.diagnostics)
        return built.workspace, checked

    def _occupied(self, reader):
        result = set()
        for path in reader.snapshot.files:
            if not path.endswith(".md"):
                continue
            known = path.startswith(self.layout.main + "/")
            for root in (self.layout.archive, self.layout.active):
                if path.startswith(root + "/"):
                    parts = path[len(root) + 1:].split("/")
                    known |= (len(parts) == 2 and parts[1] in {self.layout.spec, self.layout.plan, self.layout.testrun}) or (len(parts) > 2 and parts[1] == self.layout.delta)
            if known:
                def visit(part):
                    if part_id(part) is not None:
                        result.add(part_id(part))
                    for child in part.children:
                        visit(child)
                for part in reader.document(path).tree.parts:
                    visit(part)
        return result

    def _spec(self, reader, slug):
        root = self.layout.active + "/" + self.operations._name(slug)
        return root, reader.document(root + "/" + self.layout.spec)

    def _current_base(self, reader, workspace, base):
        current = {key: version_data(unit) for key, unit in versions(workspace.views["main"]).items() if unit.format not in {"spec", "plan", "testrun"}}
        initial = {key: version_data(unit) for key, unit in versions(base.view).items() if unit.format not in {"spec", "plan", "testrun"}}
        archived = {part_id(entry.spec.tree.parts[0]) for entry in reader.completed()}
        base_features = {key for key, node in base.view.objects.items() if node.format == "spec" and node.is_document}
        if current != initial or archived != base_features:
            raise StorageError("author.base", "The supplied new base must match the checked current context")

    def identifiers(self, count=1):
        if type(count) is not int or not 1 <= count <= 10_000:
            raise StorageError("author.count", "ID count must be between 1 and 10000")
        occupied = self._occupied(self._snapshot())
        issued = []
        for _ in range(count):
            identifier = issue_id(occupied)
            issued.append(identifier)
            occupied.add(identifier)
        return issued

    def _controls(self):
        if self.operations.machine.control_diagnostics:
            raise InvalidDocuments(self.operations.machine.control_diagnostics)
        return self.operations.machine.controls

    def _editable(self, spec, kind):
        status = symbol(spec.tree.parts[0], self._controls()["stage"])
        allowed = {"DRAFT"} if kind == "delta" else {"DRAFT", "SPEC_APPROVED"}
        if status not in allowed:
            raise StorageError("author.stage", "Return to the appropriate stage before changing approved materials")

    def _apply(self, reader, spec, documents, base):
        workspace, _ = self._context(reader, spec)
        if base is None:
            if documents:
                raise StorageError("operation.base_required", "Delta requires an exact BaseSnapshot")
            return workspace, workspace.views["main"]
        applied = DeltaApplier(self.validator).apply(workspace, part_id(spec.tree.parts[0]), documents, base=base)
        if not applied.ok:
            raise InvalidDocuments(applied.diagnostics)
        return applied.workspace, applied.workspace.views[part_id(spec.tree.parts[0])]

    def _extras(self, reader, root, view, history, replacements):
        documents = [DocumentInput(doc.path, doc.tree, doc.origins) for doc in view.documents]
        for name in (self.layout.plan, self.layout.testrun):
            path = root + "/" + name
            if path in replacements:
                documents.append(replacements[path])
            elif path in reader.snapshot.files:
                documents.append(reader.document(path))
        current = {}
        for document in documents:
            root_part = document.tree.parts[0]
            kind = next(item.value.text for item in root_part.annotation.items if item.name.text == "type")
            if kind in {"plan", "testrun"} or (kind == "spec" and document.path == root + "/" + self.layout.spec):
                current[kind] = part_id(root_part)
        checked = WorkspaceBuilder(self.validator).build(documents, history=history,
            previous={"main": view}, current=current)
        if not checked.ok:
            raise InvalidDocuments(checked.diagnostics)

    def _sources(self, data, schema, feature, title):
        data = deepcopy(data)
        def visit(item, declaration):
            if set(item.properties) & SERVICE:
                raise StorageError("author.service_field", "Operation metadata is filled by the engine")
            if any(prop.name == "Source" for prop in declaration.properties):
                item.properties["Source"] = value(ReferenceSyntax(title, feature))
            children = {part.label: part for part in declaration.children}
            for child in item.children:
                if child.label in children:
                    visit(child, children[child.label])
        visit(data, schema)
        return data

    def _commit(self, identifier, intent, reader, updates, data):
        changes = tuple(FileChange(path, reader.snapshot.files.get(path), image) for path, image in sorted(updates.items())
                        if reader.snapshot.files.get(path) != image)
        receipt = self.storage.commit(FileTransaction(identifier, intent, reader.snapshot, changes))
        return OperationResult(identifier, "replayed" if receipt.replayed else receipt.status, data=data)

    def _intent(self, kind, slug, data, base, extra=None):
        self.operations._name(slug)
        return json.dumps({"kind": kind, "slug": slug, "input": data, "base": base.commit if base else None,
                           "extra": extra, "layout": asdict(self.layout)}, sort_keys=True, ensure_ascii=True)

    def create_feature(self, identifier, slug, data: PartInput, *, route="full", base):
        try:
            if base is None:
                raise StorageError("operation.base_required", "Feature creation requires an exact BaseSnapshot")
            intent = self._intent("new", slug, asdict(data), base, route)
            if self.storage.replay(identifier, intent):
                return OperationResult(identifier, "replayed")
            if route not in {item.value for item in Route} or not full_commit(base.commit):
                raise StorageError("author.base", "A valid route and full base commit are required")
            reader = self._snapshot()
            root = self.layout.active + "/" + slug
            if reader.subtree(root) or reader.subtree(self.layout.archive + "/" + slug):
                raise StorageError("author.occupied", "Feature path is occupied", slug)
            workspace, checked = self._context(reader)
            self._current_base(reader, workspace, base)
            data = deepcopy(data)
            controls = self._controls()
            if set(data.properties) & {controls["stage"], controls["route"], "Based-on", "Base-commit"}:
                raise StorageError("author.service_field", "Feature metadata is filled by the engine")
            data.properties.update({controls["stage"]: value(SymbolSyntax("DRAFT")), controls["route"]: value(SymbolSyntax(route)),
                                    "Base-commit": value(StringSyntax(base.commit))})
            if checked.heads:
                data.properties["Based-on"] = ValueSyntax([ReferenceSyntax(workspace.views["main"].objects[key].title, key) for key in checked.heads])
            created = self.factory.create("spec", data, self._occupied(reader))
            if not created.ok:
                raise InvalidDocuments(created.diagnostics)
            path = root + "/" + self.layout.spec
            return self._commit(identifier, intent, reader, {path: FileImage(self.operations.serializer.document(created.document).encode())},
                                {"ids": list(created.ids), "path": path})
        except (StorageError, InvalidDocuments) as error:
            return self.operations._failure(identifier, error)

    def create_material(self, identifier, slug, kind, data: PartInput, *, base=None):
        try:
            intent = self._intent("create-" + kind, slug, asdict(data), base)
            if self.storage.replay(identifier, intent):
                return OperationResult(identifier, "replayed")
            if kind not in {"plan", "testrun"}:
                raise StorageError("author.kind", "Only plan and testrun are feature materials")
            reader = self._snapshot()
            root, spec = self._spec(reader, slug)
            status = symbol(spec.tree.parts[0], self._controls()["stage"])
            if kind == "plan":
                self._editable(spec, "plan")
            elif status not in {"DRAFT", "SPEC_APPROVED", "PLAN_APPROVED"}:
                raise StorageError("author.stage", "Return to implementation before changing checks")
            path = root + "/" + getattr(self.layout, kind)
            if path in reader.snapshot.files:
                raise StorageError("author.occupied", "Material already exists; preserve its ID when editing", path)
            data = deepcopy(data)
            target_kind = "spec" if kind == "plan" else "plan"
            names = [prop.name for prop in self.validator.catalog.schemas[kind].root.properties
                     if isinstance(prop.value_type, ReferenceType) and prop.name not in SERVICE | {"Based-on"}
                     and prop.count.minimum == 1 and len(prop.value_type.targets) == 1 and prop.value_type.targets[0].format == target_kind
                     and prop.value_type.targets[0].part is None]
            if len(names) != 1:
                raise StorageError("author.schema", f"{kind} needs one required header link to {target_kind}")
            name = names[0]
            linked = spec if kind == "plan" else reader.document(root + "/" + self.layout.plan)
            if name in data.properties:
                raise StorageError("author.service_field", f"{name} is filled by the engine")
            data.properties[name] = value(ReferenceSyntax(linked.tree.parts[0].title.text, part_id(linked.tree.parts[0])))
            created = self.factory.create(kind, data, self._occupied(reader))
            if not created.ok:
                raise InvalidDocuments(created.diagnostics)
            workspace, view = self._apply(reader, spec, reader.deltas(root), base)
            self._extras(reader, root, view, workspace.history, {path: DocumentInput(path, created.document)})
            return self._commit(identifier, intent, reader, {path: FileImage(self.operations.serializer.document(created.document).encode())},
                                {"ids": list(created.ids), "path": path})
        except (StorageError, InvalidDocuments) as error:
            return self.operations._failure(identifier, error)

    def delta(self, identifier, slug, changes, *, base):
        try:
            if base is None:
                raise StorageError("operation.base_required", "Delta requires an exact BaseSnapshot")
            intent = self._intent("delta", slug, [asdict(change) for change in changes], base)
            if self.storage.replay(identifier, intent):
                return OperationResult(identifier, "replayed")
            reader = self._snapshot()
            root, spec = self._spec(reader, slug)
            self._editable(spec, "delta")
            feature, title = part_id(spec.tree.parts[0]), spec.tree.parts[0].title.text
            occupied = self._occupied(reader)
            documents = {doc.path: deepcopy(doc) for doc in reader.deltas(root)}
            issued = []
            touched = set()
            for request in changes:
                relative_path(request.path)
                if not request.path.endswith(".md"):
                    raise StorageError("author.path", "Knowledge documents use .md paths")
                if request.change not in {item.value for item in ChangeKind}:
                    raise StorageError("author.change", "Unknown delta action")
                if request.change == "ADDED":
                    if request.identifier is not None or request.data is None:
                        raise StorageError("author.input", "ADDED needs data and receives its ID from the engine")
                    schema = self.validator.catalog.schemas.get(request.format)
                    selected = next((part for part in schema.root.walk() if part.label == request.label), None) if schema else None
                    if selected is None or request.format in {"spec", "plan", "testrun"}:
                        raise StorageError("author.format", "A knowledge format and identifiable label are required")
                    data = self._sources(request.data, selected, feature, title)
                    created = (self.factory.create(request.format, data, occupied) if selected is schema.root
                               else self.factory.compose_object(request.format, request.label, data, occupied))
                else:
                    node = base.view.objects.get(request.identifier)
                    if node is None or node.source is None:
                        raise StorageError("author.object", "The original version must exist in the exact base")
                    if request.format is not None and request.format != node.format:
                        raise StorageError("author.format", "An existing object retains its format")
                    if request.change == "MODIFIED":
                        if request.data is None:
                            raise StorageError("author.input", "MODIFIED requires a full own version")
                        data = self._sources(request.data, node.schema, feature, title)
                        created = self.factory.compose_object(node.format, node.schema.label, data, occupied, identifier=node.identifier)
                    else:
                        if request.data is not None:
                            raise StorageError("author.input", "MOVE/REMOVED cannot copy ordinary content")
                        created = None
                        part = replace(node.part, properties=[], body=[], children=[])
                if created is not None:
                    if not created.ok:
                        raise InvalidDocuments(created.diagnostics)
                    part = created.document.parts[0]
                    issued.extend(created.ids)
                    occupied.update(created.ids)
                parent = request.parent if request.parent is not None else (None if request.change == "ADDED" else node.parent_id)
                def decorate(item, parent_id):
                    current_id = part_id(item)
                    if current_id is not None:
                        props = [PropertySyntax(SymbolSyntax("Change"), value(SymbolSyntax(request.change)))]
                        if item.level != 1:
                            if parent_id is None:
                                raise StorageError("author.parent", "An object part requires Parent")
                            props.append(PropertySyntax(SymbolSyntax("Parent"), value(ReferenceSyntax("parent", parent_id))))
                        elif parent_id is not None:
                            raise StorageError("author.parent", "A document cannot have Parent")
                        if request.change != "ADDED":
                            previous = base.view.objects[current_id].source
                            props.append(PropertySyntax(SymbolSyntax("Previous"), value(ReferenceSyntax("previous", previous))))
                        if request.change != "REMOVED":
                            props.append(PropertySyntax(SymbolSyntax("Source"), value(ReferenceSyntax(title, feature))))
                        item.properties = props + [prop for prop in item.properties if prop.name.text not in SERVICE]
                    for child in item.children:
                        decorate(child, current_id or parent_id)
                decorate(part, parent)
                if request.path not in documents:
                    documents[request.path] = DocumentInput(request.path, DocumentSyntax())
                documents[request.path].tree.parts.append(part)
                touched.add(request.path)
            if not changes:
                raise StorageError("author.input", "At least one delta record is required")
            workspace, view = self._apply(reader, spec, tuple(documents.values()), base)
            self._extras(reader, root, view, workspace.history, {})
            updates = {root + "/" + self.layout.delta + "/" + path:
                       FileImage(self.operations.serializer.document(documents[path].tree).encode()) for path in touched}
            return self._commit(identifier, intent, reader, updates, {"ids": issued, "paths": sorted(touched)})
        except (StorageError, InvalidDocuments) as error:
            return self.operations._failure(identifier, error)

    def refresh(self, identifier, slug, *, base, new_base, reviewed=False):
        """Явная актуализация после проверки нового контекста; без управления Git.

        Для смены исходной версии объекта агент сначала пересматривает delta
        в DRAFT, затем передаёт reviewed=True. До успешной проверки полного
        результата прежние Previous/контекст остаются в файлах.
        """
        try:
            if base is None or new_base is None:
                raise StorageError("operation.base_required", "Refresh requires both old and new BaseSnapshots")
            intent = self._intent("refresh", slug, {"new_commit": new_base.commit, "reviewed": reviewed}, base)
            if self.storage.replay(identifier, intent):
                return OperationResult(identifier, "replayed")
            reader = self._snapshot()
            root, spec = self._spec(reader, slug)
            if symbol(spec.tree.parts[0], self._controls()["stage"]) == "CLOSED":
                raise StorageError("author.stage", "Closed materials must be reopened before refresh")
            old_commit = next((prop.value.items[0] for prop in spec.tree.parts[0].properties if prop.name.text == "Base-commit"), None)
            if not isinstance(old_commit, StringSyntax) or old_commit.text != base.commit or not full_commit(new_base.commit):
                raise StorageError("author.base", "Old base must match spec; the new base needs a full commit")
            workspace, checked = self._context(reader, spec)
            self._current_base(reader, workspace, new_base)
            documents = deepcopy(reader.deltas(root))
            batch = DeltaCompiler().compile(part_id(spec.tree.parts[0]), documents)
            if not batch.ok:
                raise InvalidDocuments(batch.diagnostics)
            original_application = DeltaApplier(self.validator).apply(
                workspace, part_id(spec.tree.parts[0]), documents, base=base)
            changed = []
            for record in batch.batch.records:
                if record.change == "ADDED":
                    continue
                before, after = base.view.objects.get(record.identifier), new_base.view.objects.get(record.identifier)
                if before is None or before.source != record.previous or after is None or after.source is None:
                    raise StorageError("author.previous", "Cannot establish original/current source; review the affected record")
                if before.source != after.source:
                    changed.append(record.identifier)
                for prop in record.part.properties:
                    if prop.name.text == "Previous":
                        prop.value = value(ReferenceSyntax(new_base.view.objects[after.source].title, after.source))
            if (changed or not original_application.ok) and (not reviewed or symbol(spec.tree.parts[0], self._controls()["stage"]) != "DRAFT"):
                raise StorageError("author.review_required", "Changed source versions require reviewed delta in DRAFT before refresh")
            updated = deepcopy(spec)
            header = updated.tree.parts[0]
            header.properties = [prop for prop in header.properties if prop.name.text not in {"Based-on", "Base-commit"}]
            if checked.heads:
                header.properties.append(PropertySyntax(SymbolSyntax("Based-on"), ValueSyntax([
                    ReferenceSyntax(workspace.views["main"].objects[key].title, key) for key in checked.heads])))
            header.properties.append(PropertySyntax(SymbolSyntax("Base-commit"), value(StringSyntax(new_base.commit))))
            candidate, view = self._apply(reader, updated, documents, new_base)
            self._extras(reader, root, view, candidate.history, {})
            updates = {updated.path: self.operations._render(reader, updated.path, updated.tree, view)}
            for document in documents:
                physical = root + "/" + self.layout.delta + "/" + document.path
                updates[physical] = self.operations._render(reader, physical, document.tree, view)
            return self._commit(identifier, intent, reader, updates, {"base_commit": new_base.commit, "reviewed_objects": changed})
        except (StorageError, InvalidDocuments) as error:
            return self.operations._failure(identifier, error)
