"""Создание материалов и подготовка delta с ID/метаданными из контекста."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, replace
import json
from typing import Iterable, Iterator, Mapping, Sequence

from ..core.composition import FeatureWorkspaceComposer
from ..core.delta import DeltaCompiler
from ..core.formats import DocumentFactory, DocumentValidator
from ..core.identifiers import issue_id
from ..core.models.common import Source
from ..core.models.common.builtins import CHANGE_PROPERTY, PARENT_PROPERTY, ChangeKind, Route, Stage
from ..core.models.formats import PartInput
from ..core.models.process import ProcessConfiguration
from ..core.models.syntax import (
    AtomSyntax, DocumentSyntax, PartSyntax, PropertySyntax, ReferenceSyntax, SymbolSyntax,
    ValueSyntax,
)
from ..core.models.workspace import (
    DocumentInput, IdentityDeclaration, Workspace, WorkspaceDocument, WorkspaceView,
)
from ..core.process.checks import symbol
from ..core.process.machine import state_fields
from ..core.syntax import Lexer, Parser
from ..core.workspace.content import own_part, part_id
from .files import DocumentRender, render_document, WorkspaceFiles, WorkspaceSnapshotReader
from .editing import reserved_edit_ids
from .markdown import MarkdownAuthoring, body_edit
from .models.errors import OperationDiagnosticsError, OperationError
from .models.requests import AddDeltaInput, DeltaChangeInput, DropDeltaInput, ModifyDeltaInput, RemoveDeltaInput
from .models.results import operation_failure, OperationResult
from .paths import component_name, relative_path
from .ports import FileChange, FileImage, FileTransaction, StorageError
from .preparation import DeltaInputPreparer


def _value(atom: AtomSyntax) -> ValueSyntax:
    return ValueSyntax([atom])


class AuthoringOperations:
    """Данные содержания — PartInput; поля процесса и идентичность задаёт ядро.

    Все записи используют тот же StoragePort/журнал. Правка содержания
    существующих материалов допускается агентом с сохранением их ID;
    согласования снимаются отдельным событием ProcessStateMachine.
    """

    def __init__(
        self,
        validator: DocumentValidator,
        files: WorkspaceFiles,
        composer: FeatureWorkspaceComposer,
        configuration: ProcessConfiguration,
        *,
        render: DocumentRender = render_document,
        factory: DocumentFactory | None = None,
    ) -> None:
        self.validator, self.files, self.composer = validator, files, composer
        self.storage, self.layout = files.storage, files.layout
        self.configuration, self.render = configuration, render
        self.factory = DocumentFactory(validator, Parser(Lexer())) if factory is None else factory

    def _snapshot(self) -> WorkspaceSnapshotReader:
        self._controls()

        return self.files.open()

    def _context(
        self,
        reader: WorkspaceSnapshotReader,
        spec: DocumentInput | None = None,
    ) -> Workspace:
        """Проверить исходный main и метаданные фич, затем вернуть их Workspace."""
        completed = reader.completed()
        docs = [*reader.knowledge(), *completed]

        if spec is not None:
            docs.append(spec)

        built = self.composer.base(docs, declarations=reader.declarations())

        if built.workspace is None or built.diagnostics:
            raise OperationDiagnosticsError(built.diagnostics)

        return built.workspace

    def _occupied(self, reader: WorkspaceSnapshotReader) -> set[str]:
        return reserved_edit_ids(reader) | {record.identifier for record in reader.declarations()} | {
            identifier for document in reader.knowledge()
            for part in document.tree.parts for identifier in self._ids(part)}

    def _ids(self, part: PartSyntax[PropertySyntax]) -> Iterator[str]:
        identifier = part_id(part)

        if identifier is not None:
            yield identifier

        for child in part.children:
            yield from self._ids(child)

    def _spec(self, reader: WorkspaceSnapshotReader, slug: str) -> tuple[str, DocumentInput]:
        root = self.layout.active + "/" + component_name(slug)

        return root, reader.document(root + "/" + self.layout.spec)

    def identifiers(self, count: int = 1) -> list[str]:
        """Выдать свободные ID по текущему снимку без записи резерва на диск.

        Внутри возвращённого списка повторы исключаются. Другая операция
        проверит занятость заново при создании материалов.
        """
        self._controls()

        if type(count) is not int or not 1 <= count <= 10_000:
            raise OperationError("author.count", "ID count must be between 1 and 10000")

        occupied = self._occupied(self._snapshot())
        issued = []

        for _ in range(count):
            identifier = issue_id(occupied)
            issued.append(identifier)
            occupied.add(identifier)

        return issued

    def _controls(self) -> Mapping[str, str]:
        if self.configuration.diagnostics:
            raise OperationDiagnosticsError(self.configuration.diagnostics)

        return self.configuration.names

    def _editable(self, spec: DocumentInput, kind: str) -> None:
        status = symbol(spec.tree.parts[0], self._controls()["stage"])
        allowed = set(Stage) - {Stage.CLOSED} if kind == "delta" else {Stage.DRAFT, Stage.SPEC_APPROVED}

        if status not in allowed:
            message = ("Delta can only be written for an active feature" if kind == "delta"
                       else "Return to the appropriate stage before changing approved materials")
            raise OperationError("author.stage", message)

    def _apply(
        self,
        reader: WorkspaceSnapshotReader,
        spec: DocumentInput,
        documents: Iterable[DocumentInput],
    ) -> tuple[Workspace, WorkspaceView]:
        """Применить переданные delta-документы к T и вернуть состояние фичи.

        При ошибках бросает OperationDiagnosticsError; частичный Workspace
        дальше в сценарий не передаётся.
        """
        applied = self.composer.compose(reader.knowledge(), reader.completed(), spec, documents,
                                        declarations=reader.declarations())

        if applied.workspace is None or applied.diagnostics:
            raise OperationDiagnosticsError(applied.diagnostics)

        feature = part_id(spec.tree.parts[0])
        assert feature is not None  # compose уже проверил корень spec.

        return applied.workspace, applied.workspace.views[feature]

    def _extras(
        self,
        reader: WorkspaceSnapshotReader,
        root: str,
        view: WorkspaceView,
        declarations: Iterable[IdentityDeclaration],
        replacements: Mapping[str, DocumentInput],
    ) -> WorkspaceView:
        """Проверить plan/testrun в контексте вычисленного результата фичи.

        replacements подменяет ещё не записанные материалы. Исходный view
        не меняется; возвращается новое состояние с разрешёнными ссылками.
        """
        materials = []

        for name in (self.layout.plan, self.layout.testrun):
            path = root + "/" + name

            if path in replacements:
                materials.append(replacements[path])
            elif path in reader.snapshot.files:
                materials.append(reader.document(path))

        current: dict[str, str] = {}
        documents: tuple[WorkspaceDocument | DocumentInput, ...] = (*view.documents, *materials)

        for document in documents:
            root_part = document.tree.parts[0]
            kind = next((item.value.text
                         for item in (root_part.annotation.items if root_part.annotation else ())
                         if item.name.text == "type" and isinstance(item.value, SymbolSyntax)), None)

            if kind in {"plan", "testrun"} or (kind == "spec" and document.path == root + "/" + self.layout.spec):
                material_id = part_id(root_part)

                if material_id is not None:
                    current[kind] = material_id

        checked = self.composer.attach(view, materials,
                                       declarations=declarations, current=current)

        if checked.workspace is None or checked.diagnostics:
            raise OperationDiagnosticsError(checked.diagnostics)

        return checked.workspace.views["main"]

    def _commit(
        self,
        identifier: str,
        intent: str,
        reader: WorkspaceSnapshotReader,
        updates: Mapping[str, FileImage | None],
        data: dict[str, object],
    ) -> OperationResult:
        """Вычислить отличия от снимка и записать их одной транзакцией.

        updates содержит только затронутые пути. Остальные файлы проекта
        в этот набор изменений не попадают.
        """
        changes = tuple(FileChange(path, reader.snapshot.files.get(path), image) for path, image in sorted(updates.items())
                        if reader.snapshot.files.get(path) != image)
        receipt = self.storage.commit(FileTransaction(identifier, intent, reader.snapshot, changes))

        return OperationResult(identifier, "replayed" if receipt.replayed else receipt.status, data=data)

    def _intent(self, kind: str, slug: str, data: object, extra: object = None) -> str:
        component_name(slug)

        return json.dumps({"kind": kind, "slug": slug, "input": data,
                           "extra": extra, "layout": asdict(self.layout),
                           "target_main": self.files.target_input()}, sort_keys=True, ensure_ascii=True)

    def create_feature(
        self,
        identifier: str,
        slug: str,
        data: PartInput,
        *,
        route: str = Route.FULL.value,
    ) -> OperationResult:
        """Создать spec с новыми ID и начальной стадией DRAFT.

        Содержательные данные копируются. Поля процесса заполняет движок;
        после проверки контекста файл сохраняется через журнал транзакций.
        """
        try:
            intent = self._intent("new", slug, asdict(data), route)

            if self.storage.replay(identifier, intent):
                return OperationResult(identifier, "replayed")

            if route not in {item.value for item in Route}:
                raise OperationError("author.route", "A valid route is required")

            self._controls()
            reader = self.files.open_current() if self.files.target_main is None else self.files.open()
            root = self.layout.active + "/" + slug

            if reader.subtree(root) or reader.subtree(self.layout.archive + "/" + slug):
                raise OperationError("author.occupied", "Feature path is occupied", slug)

            self._controls()
            self._context(reader)
            data = deepcopy(data)
            controls = self._controls()

            if set(data.properties) & {controls["stage"], controls["route"]}:
                raise OperationError("author.service_field", "Feature metadata is filled by the engine")

            data.properties.update({controls["stage"]: _value(SymbolSyntax(Stage.DRAFT.value)), controls["route"]: _value(SymbolSyntax(route))})
            created = self.factory.create("spec", data, self._occupied(reader))

            if created.document is None or created.diagnostics:
                raise OperationDiagnosticsError(created.diagnostics)

            path = root + "/" + self.layout.spec
            context = self._context(reader, DocumentInput(path, created.document))

            updates = self.files.target_updates(reader, clear=True)
            updates[path] = self.render(reader, path, created.document, context.views["main"])
            return self._commit(identifier, intent, reader, updates, {
                "ids": list(created.ids), "path": path, "id": part_id(created.document.parts[0]), "feature": slug,
                **state_fields(Route(route), Stage.DRAFT)})
        except (OperationError, StorageError, OperationDiagnosticsError) as error:
            return operation_failure(identifier, error)

    def create_material(
        self,
        identifier: str,
        slug: str,
        kind: str,
        data: PartInput,
    ) -> OperationResult:
        """Создать plan или testrun в папке выбранной фичи.

        Новый материал проверяется вместе с результатом применения delta.
        Существующий файл этим методом не перезаписывается.
        """
        try:
            intent = self._intent("create-" + kind, slug, asdict(data))

            if self.storage.replay(identifier, intent):
                return OperationResult(identifier, "replayed")

            if kind not in {"plan", "testrun"}:
                raise OperationError("author.kind", "Only plan and testrun are feature materials")

            reader = self._snapshot()
            root, spec = self._spec(reader, slug)
            status = symbol(spec.tree.parts[0], self._controls()["stage"])

            if kind == "plan":
                self._editable(spec, "plan")
            elif status not in {Stage.DRAFT, Stage.SPEC_APPROVED, Stage.PLAN_APPROVED}:
                raise OperationError("author.stage", "Return to implementation before changing checks")

            path = root + "/" + getattr(self.layout, kind)

            if path in reader.snapshot.files:
                raise OperationError("author.occupied", "Material already exists; preserve its ID when editing", path)

            if kind == "testrun":
                # Отчёт создаётся для существующего плана, без отдельной ссылки на него.
                reader.document(root + "/" + self.layout.plan)

            created = self.factory.create(kind, data, self._occupied(reader))

            if created.document is None or created.diagnostics:
                raise OperationDiagnosticsError(created.diagnostics)

            workspace, view = self._apply(reader, spec, reader.deltas(root))
            material_view = self._extras(reader, root, view, reader.declarations(), {path: DocumentInput(path, created.document)})

            return self._commit(identifier, intent, reader, {path: self.render(reader, path, created.document, material_view)},
                                {"ids": list(created.ids), "path": path})
        except (OperationError, StorageError, OperationDiagnosticsError) as error:
            return operation_failure(identifier, error)

    def delta(
        self,
        identifier: str,
        slug: str,
        changes: Sequence[DeltaChangeInput] | Source,
        *,
        path: str | None = None,
        body_id: str | None = None,
    ) -> OperationResult:
        """Подготовить, заменить или убрать записи в delta активной фичи.

        Исходные AST копируются. Сначала собираются собственные версии
        и служебные поля, затем весь пакет применяется к T для проверки
        размещения и ссылок. Только после этого записываются затронутые файлы.
        """
        try:
            if isinstance(changes, Source):
                payload: object = {"markdown": changes.text, "path": path, "body_id": body_id}
            else:
                payload = [{"change": change.change, **asdict(change)} for change in changes]
            intent = self._intent("delta", slug, payload)

            if self.storage.replay(identifier, intent):
                return OperationResult(identifier, "replayed")

            reader = self._snapshot()
            root, spec = self._spec(reader, slug)
            self._editable(spec, "delta")
            feature, title = part_id(spec.tree.parts[0]), spec.tree.parts[0].title.text
            current = self._context(reader, spec).views["main"]
            assert feature is not None  # Контекст включает проверенный spec.
            occupied = self._occupied(reader)
            documents = {doc.path: doc for doc in reader.deltas(root)}
            compiled = DeltaCompiler().compile(feature, documents.values())
            if compiled.batch is None or compiled.diagnostics:
                raise OperationDiagnosticsError(compiled.diagnostics)

            previous = {record.identifier: record for record in compiled.batch.records}
            if isinstance(changes, Source):
                if body_id is not None:
                    changes = [body_edit(changes, body_id, current, previous)]
                else:
                    changes = MarkdownAuthoring(changes, self.validator.catalog).changes(current, previous, path)
            records = {key: (record.path, record.part) for key, record in previous.items()}
            issued: list[str] = []
            touched: set[str] = set()
            requested: set[str] = set()
            preparer = DeltaInputPreparer(self.validator, self.factory, current, occupied, feature, title)
            unchanged: list[tuple[str, str]] = []

            for request in changes:
                record = None
                if not isinstance(request, AddDeltaInput):
                    if request.identifier in requested:
                        raise OperationError("author.duplicate_record", "Only one edit per delta record is allowed")
                    requested.add(request.identifier)
                    record = previous.get(request.identifier)

                if isinstance(request, DropDeltaInput):
                    if record is None:
                        raise OperationError("author.delta_record", "DROP needs an existing delta record", request.identifier)
                    touched.add(record.path)
                    del records[request.identifier]
                    continue

                path = request.path
                if path is None and not isinstance(request, AddDeltaInput):
                    node = current.live.get(request.identifier)
                    if record is not None and not isinstance(request, RemoveDeltaInput):
                        path = record.path
                    elif node is not None:
                        path = node.document.path
                if path is None:
                    raise OperationError("author.path", "Provide the path or the ID of a known object")
                relative_path(path)

                if not path.endswith(".md"):
                    raise OperationError("author.path", "Knowledge documents use .md paths")

                change = request.change
                if record is not None and record.change == ChangeKind.ADDED:
                    if not isinstance(request, ModifyDeltaInput):
                        raise OperationError("author.delta_record", "Use MODIFIED or DROP for a draft addition", record.identifier)
                    prepared = preparer.revise_added(request, record, previous)
                    change = ChangeKind.ADDED
                else:
                    request = replace(request, path=path)
                    if (isinstance(request, ModifyDeltaInput) and request.parent is None
                            and record is not None and record.change != ChangeKind.REMOVED):
                        request = replace(request, parent=record.parent_id)
                    prepared = preparer.prepare(request)
                issued.extend(prepared.ids)

                if prepared.unchanged:
                    assert isinstance(request, ModifyDeltaInput)
                    if record is not None and isinstance(request.data, PartSyntax):
                        touched.add(record.path)
                        del records[request.identifier]
                    unchanged.append((request.identifier, path))
                    continue

                part = prepared.part
                preparer.decorate(change, part, prepared.parent)
                if record is not None:
                    touched.add(record.path)
                touched.add(path)
                for key, own in self._delta_parts(part):
                    records[key] = (path, own)

            if not changes:
                raise OperationError("author.input", "At least one delta record is required")

            self._relocate_drafts(records, current, set(previous) - requested, touched)
            rewritten: dict[str, list[PartSyntax[PropertySyntax]]] = {}
            for path, part in records.values():
                if path in touched:
                    rewritten.setdefault(path, []).append(own_part(part))
            for path in touched:
                if path in rewritten:
                    original = documents.get(path)
                    tree = original.tree if original else DocumentSyntax()
                    documents[path] = DocumentInput(path, replace(tree, parts=rewritten[path]))
                else:
                    documents.pop(path, None)

            _, view = self._apply(reader, spec, tuple(documents[path] for path in sorted(documents)))

            for object_id, path in unchanged:
                node = view.live.get(object_id)

                if node is not None and node.document.path != path:
                    raise OperationError("delta.path", f"Delta belongs at {node.document.path}, not {path}")

            self._extras(reader, root, view, reader.declarations(), {})
            updates = {root + "/" + self.layout.delta + "/" + path:
                       self.render(reader, root + "/" + self.layout.delta + "/" + path, documents[path].tree, view)
                       if path in documents else None for path in touched}
            updates.update(self.files.target_updates(reader))

            return self._commit(identifier, intent, reader, updates, {"ids": issued, "paths": sorted(touched)})
        except (OperationError, StorageError, OperationDiagnosticsError) as error:
            return operation_failure(identifier, error)

    def _relocate_drafts(
        self,
        records: dict[str, tuple[str, PartSyntax[PropertySyntax]]],
        current: WorkspaceView,
        candidates: set[str],
        touched: set[str],
    ) -> None:
        """Переместить прежние черновики потомков вместе с их новым владельцем.

        Явно переданные записи проверяются по указанным путям. REMOVED
        остаётся по исходному пути, как требует матрица удаления.
        """
        def destination(identifier: str, walking: frozenset[str] = frozenset()) -> str | None:
            if identifier in walking:
                return None  # Цикл диагностируется при применении всего пакета.
            if identifier in records:
                path, part = records[identifier]
                parent = next((atom.target for prop in part.properties if prop.name.text == PARENT_PROPERTY
                               for atom in prop.value.items if isinstance(atom, ReferenceSyntax)), None)
            elif identifier in current.live:
                node = current.live[identifier]
                path, parent = node.document.path, node.parent_id
            else:
                return None
            return path if parent is None else destination(parent, walking | {identifier})

        for identifier in candidates & records.keys():
            old_path, part = records[identifier]
            if symbol(part, CHANGE_PROPERTY) == ChangeKind.REMOVED:
                continue
            path = destination(identifier)
            if path is not None and path != old_path:
                records[identifier] = path, part
                touched.update((old_path, path))

    def _delta_parts(self, part: PartSyntax[PropertySyntax]) -> Iterator[tuple[str, PartSyntax[PropertySyntax]]]:
        identifier = part_id(part)
        if identifier is not None:
            yield identifier, part
        for child in part.children:
            yield from self._delta_parts(child)
