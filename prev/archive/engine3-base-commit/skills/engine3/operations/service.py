"""Загрузка, вызов ядра и подготовленные записи update/close/reopen."""

from __future__ import annotations

from dataclasses import replace
import json
from typing import Mapping

from ..core.formats import DocumentValidator
from ..core.delta import DeltaApplier
from ..core.history import HistoryChecker
from ..core.models.common import Diagnostic
from ..core.models.delta import BaseSnapshot
from ..core.models.process import StageEvidence, TransitionRequest
from ..core.models.syntax import ReferenceSyntax
from ..core.models.workspace import DocumentInput, HistoryInput, WorkspaceResult
from ..core.process import StateMachine
from ..core.syntax import Serializer
from ..core.workspace import WorkspaceBuilder
from ..core.workspace.content import part_id
from .loader import InvalidDocuments, SnapshotReader
from .models.layout import WorkspaceLayout
from .models.results import OperationResult, PreparedOperation
from .paths import relative_path
from .ports import FileChange, FileImage, FileTransaction, StorageError, StoragePort


def synchronized(tree, view):
    """Копия ref-подписей по целям; тело/doc и входной AST остаются прежними."""
    if view is None:
        return tree
    targets = view.objects

    def visit(part):
        properties = [replace(prop, value=replace(prop.value, items=[
            replace(atom, label=targets[atom.target].title)
            if isinstance(atom, ReferenceSyntax) and atom.target in targets else atom
            for atom in prop.value.items])) for prop in part.properties]
        return replace(part, properties=properties, children=[visit(child) for child in part.children])

    return replace(tree, parts=[visit(part) for part in tree.parts])


class Operations:
    """Сервис не знает файловой реализации. Все изменения сохраняет StoragePort.

    operation_id — явный ключ безопасного повтора. Для нового запроса нужен
    новый ID. prepare только читает; execute сначала проверяет квитанцию,
    затем готовит и передаёт весь набор в commit. Git-базу даёт агент.
    """

    def __init__(self, validator: DocumentValidator, storage: StoragePort,
                 layout: WorkspaceLayout | None = None, *, profile=None):
        self.validator, self.storage = validator, storage
        self.layout = layout or WorkspaceLayout()
        self.machine = StateMachine(validator, profile)
        self.serializer = Serializer()
        roots = (self.layout.main, self.layout.active, self.layout.archive)
        for root in roots:
            relative_path(root)
            if any(other != root and root.startswith(other + "/") for other in roots) or roots.count(root) > 1:
                raise StorageError("operation.layout", "Workspace roots must be distinct and disjoint")
        names = (self.layout.spec, self.layout.plan, self.layout.testrun, self.layout.delta)
        if len(set(names)) != len(names):
            raise StorageError("operation.layout", "Material names must be distinct")
        for name in names:
            self._name(name)

    @staticmethod
    def _name(name):
        relative_path(name)
        if "/" in name:
            raise StorageError("operation.name", "A feature or material name must be one path component", name)
        return name

    def _intent(self, feature, request, base, reopen_main):
        self._name(feature)
        # Null сохраняет ключ обычных intent v1 для повтора прежних квитанций.
        return json.dumps({"feature": feature, "event": request.event, "confirmed": request.confirmed,
            "reopen": None,
            "base_commit": base.commit if base else None,
            "layout": vars(self.layout),
            "reopen_main": None if reopen_main is None else {
                path: {"data": image.content.hex(), "mode": image.mode} for path, image in sorted(reopen_main.items())}},
            sort_keys=True)

    @staticmethod
    def _failure(identifier, error):
        diagnostics = error.diagnostics if isinstance(error, InvalidDocuments) else [Diagnostic(error.code, str(error), None)]
        return OperationResult(identifier, "failed", diagnostics=diagnostics)

    def prepare(self, identifier: str, feature: str, request: TransitionRequest, *,
                base: BaseSnapshot | None = None,
                reopen_main: Mapping[str, FileImage] | None = None) -> OperationResult:
        """Сформировать весь набор без изменения управляемых файлов.

        При reopen_main передаётся полное main без собственного применения F.
        Его соответствие остальному архиву проверяется отдельно от конфликтной
        delta F; прежние метаданные базы сохраняются.
        """
        try:
            intent = self._intent(feature, request, base, reopen_main)
            active = self.layout.active + "/" + feature
            archived = self.layout.archive + "/" + feature
            snapshot = self.storage.snapshot((self.layout.main, self.layout.archive, active))
            reader = SnapshotReader(snapshot, self.layout)
            spec_path = active + "/" + self.layout.spec
            archived_spec = archived + "/" + self.layout.spec
            if spec_path in snapshot.files and archived_spec in snapshot.files:
                raise StorageError("operation.feature_duplicate", "Feature exists in both active and archive", feature)
            from_archive = spec_path not in snapshot.files and archived_spec in snapshot.files
            source_root = archived if from_archive else active
            spec = reader.document(source_root + "/" + self.layout.spec)
            needed = self.machine.required_materials(spec, request)
            evidence = None
            if needed:
                evidence = StageEvidence(main=reader.knowledge(), completed=reader.completed(),
                    delta=reader.deltas(source_root), base=base,
                    plan=reader.document(source_root + "/" + self.layout.plan) if "plan" in needed else None,
                    testrun=reader.document(source_root + "/" + self.layout.testrun) if "testrun" in needed else None)
            checked = self.machine.prepare(spec, request, evidence=evidence)
            if not checked.ok:
                return OperationResult(identifier, "failed", diagnostics=checked.diagnostics)
            transition = checked.transition
            if from_archive != (transition.action == "reopen"):
                raise StorageError("operation.feature_location", "Only reopening can move an archived feature to active", feature)
            if transition.action != "reopen" and reopen_main is not None:
                raise StorageError("operation.reopen_main", "Prepared reopen main is only valid for reopening")
            desired = dict(snapshot.files)
            if transition.action == "close":
                if reader.subtree(archived):
                    raise StorageError("operation.archive_occupied", "Archive destination is occupied", archived)
                # Main-проекция не содержит материалов фич и служебных полей delta.
                knowledge = {doc.path: doc for doc in transition.view.documents
                             if doc.format not in {"spec", "plan", "testrun"}}
                target = {name: image for name, image in reader.subtree(self.layout.main).items() if not name.endswith(".md")}
                for path, document in knowledge.items():
                    relative_path(path)
                    physical = self.layout.main + "/" + path
                    target[path] = self._render(reader, physical, document.tree, transition.view)
                self._replace_main(desired, reader, target)
            elif transition.action == "reopen":
                if reopen_main is None:
                    raise StorageError("operation.reopen_main", "Reopening requires prepared main without this feature")
                if reader.subtree(active):
                    raise StorageError("operation.active_occupied", "Active destination is occupied", active)
                completed = reader.completed(exclude=feature)
                built = WorkspaceBuilder(self.validator).build([
                    *reader.knowledge(reopen_main), *(entry.spec for entry in completed)])
                if not built.ok:
                    raise InvalidDocuments(built.diagnostics)
                history = HistoryChecker(self.validator).check(built.workspace.views["main"], completed)
                if not history.ok:
                    raise InvalidDocuments(history.diagnostics)
                self._replace_main(desired, reader, reopen_main)
            destination = archived if transition.action == "close" else active
            # Sidecar-файлы и не нужные переходу материалы переносятся как есть.
            for path, image in reader.subtree(source_root).items():
                desired[destination + "/" + path] = image
                if destination != source_root:
                    desired.pop(source_root + "/" + path, None)
            for physical, document in reader.parsed.items():
                if physical.startswith(source_root + "/"):
                    relative = physical[len(source_root) + 1:]
                    tree = transition.spec.tree if relative == self.layout.spec else document.tree
                    desired[destination + "/" + relative] = self._render(reader, physical, tree, transition.view)
            changes = tuple(FileChange(path, snapshot.files.get(path), desired.get(path))
                for path in sorted(snapshot.files.keys() | desired.keys(), key=lambda path: (
                    0 if path.startswith(self.layout.main + "/") else 1,
                    2 if path not in desired else 1, path)) if snapshot.files.get(path) != desired.get(path))
            transaction = FileTransaction(identifier, intent, snapshot, changes)
            return OperationResult(identifier, "prepared", PreparedOperation(transaction, transition))
        except (StorageError, InvalidDocuments) as error:
            return self._failure(identifier, error)

    def _replace_main(self, desired, reader, target):
        for path in reader.subtree(self.layout.main):
            desired.pop(self.layout.main + "/" + path, None)
        for path, image in target.items():
            relative_path(path)
            desired[self.layout.main + "/" + path] = image

    def _render(self, reader, physical, tree, view):
        rendered = self.serializer.document(synchronized(tree, view))
        before = reader.snapshot.files.get(physical)
        if before is not None:
            original = reader.document(physical)
            if rendered == self.serializer.document(original.tree):
                return before  # Сохраняем исходное оформление неизменённого файла.
        source = reader.snapshot.files.get(tree.source.name) if tree.source is not None else None
        return FileImage(rendered.encode("utf-8"), (before or source or FileImage(b"")).mode)

    def load(self, feature: str | None = None, *, base: BaseSnapshot | None = None) -> WorkspaceResult:
        """Загрузить main и при необходимости отдельный view активной фичи.

        Результат можно передать WorkspaceQueries. Для raw delta нужна точная
        база агента; plan/testrun разрешают ссылки в предполагаемом view.
        Никаких файловых изменений и синхронизации подписей при чтении нет.
        """
        try:
            scopes = [self.layout.main, self.layout.archive]
            active = None
            if feature is not None:
                active = self.layout.active + "/" + self._name(feature)
                scopes.append(active)
            reader = SnapshotReader(self.storage.snapshot(tuple(scopes)), self.layout)
            completed = reader.completed()
            documents = [*reader.knowledge(), *(entry.spec for entry in completed)]
            if active is not None:
                spec = reader.document(active + "/" + self.layout.spec)
                documents.append(spec)
            history = tuple(HistoryInput(part_id(entry.spec.tree.parts[0]), delta)
                            for entry in completed for delta in entry.deltas)
            built = WorkspaceBuilder(self.validator).build(documents, history=history)
            if not built.ok:
                return built
            checked = HistoryChecker(self.validator).check(built.workspace.views["main"], completed)
            if not checked.ok:
                return WorkspaceResult(None, checked.diagnostics)
            if active is None:
                return built
            identifier = part_id(spec.tree.parts[0])
            delta = reader.deltas(active)
            view = built.workspace.views["main"]
            if delta or base is not None:
                if base is None:
                    raise StorageError("operation.base_required", "Materializing delta requires an exact BaseSnapshot")
                applied = DeltaApplier(self.validator).apply(built.workspace, identifier, delta, base=base)
                if not applied.ok:
                    return WorkspaceResult(None, applied.diagnostics)
                view = applied.workspace.views[identifier]
                history = applied.workspace.history
            extras = []
            current = {"spec": identifier}
            for kind in ("plan", "testrun"):
                path = active + "/" + getattr(self.layout, kind)
                if path in reader.snapshot.files:
                    document = reader.document(path)
                    extras.append(document)
                    current[kind] = part_id(document.tree.parts[0])
            return WorkspaceBuilder(self.validator).build(documents, history=history,
                views={identifier: [*(DocumentInput(doc.path, doc.tree, doc.origins) for doc in view.documents), *extras]},
                previous={identifier: view},
                current=current)
        except (StorageError, InvalidDocuments) as error:
            return WorkspaceResult(None, self._failure("read", error).diagnostics)

    def commit(self, prepared: PreparedOperation) -> OperationResult:
        try:
            receipt = self.storage.commit(prepared.transaction)
            return OperationResult(receipt.identifier, "replayed" if receipt.replayed else receipt.status, prepared)
        except StorageError as error:
            return self._failure(prepared.transaction.identifier, error)

    def check(self, feature: str, event, *, base=None) -> OperationResult:
        """Проверка готовности без фиксации согласования или выдачи commit-набора.

        Подтверждение симулируется лишь для обхода машинных условий; результат
        не содержит PreparedOperation и не может использоваться как апрув.
        """
        checked = self.prepare("readiness", feature, TransitionRequest(event, confirmed=True), base=base)
        if not checked.ok:
            return checked
        transition = checked.prepared.transition
        return OperationResult("readiness", "ready", data={"event": event.value, "after": transition.after.value,
            "approval_recorded": False, "changes": [change.path for change in checked.prepared.transaction.changes]})

    def execute(self, identifier: str, feature: str, request: TransitionRequest, *,
                base: BaseSnapshot | None = None,
                reopen_main: Mapping[str, FileImage] | None = None) -> OperationResult:
        try:
            receipt = self.storage.replay(identifier, self._intent(feature, request, base, reopen_main))
            if receipt is not None:
                return OperationResult(identifier, "replayed")
        except StorageError as error:
            return self._failure(identifier, error)
        prepared = self.prepare(identifier, feature, request, base=base, reopen_main=reopen_main)
        return self.commit(prepared.prepared) if prepared.ok else prepared

    def recover(self, *, rollback: bool | None = None) -> OperationResult:
        try:
            receipt = self.storage.recover(rollback=rollback)
            return OperationResult(receipt.identifier, receipt.status)
        except StorageError as error:
            return self._failure("recovery", error)
