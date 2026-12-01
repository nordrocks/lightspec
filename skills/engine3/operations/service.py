"""Загрузка знаний и проверенные записи update/close/reopen."""

from __future__ import annotations

import json
from typing import Mapping

from ..core.composition import FeatureWorkspaceComposer
from ..core.formats import DocumentValidator
from ..core.models.common import Source
from ..core.models.common.builtins import Route, Stage
from ..core.models.process import Event, StageEvidence, TransitionRequest
from ..core.models.workspace import DocumentInput, WorkspaceResult, WorkspaceView
from ..core.process import ProcessStateMachine
from ..core.process.checks import symbol
from ..core.process.machine import state_fields
from ..core.workspace import WorkspaceBuilder
from ..core.workspace.content import part_id
from .files import DocumentRender, render_document, WorkspaceFiles, WorkspaceSnapshotReader
from .editing import DocumentEditingOperations, EDIT_STATE, MATERIAL_EDITS
from ..core.editing import EditError
from .models.errors import OperationDiagnosticsError, OperationError
from .models.results import operation_failure, OperationResult, PreparedOperation
from .paths import component_name, relative_path
from .ports import FileChange, FileImage, FileTransaction, StorageError


class WorkspaceOperations:
    """Сервис не знает файловой реализации. Все изменения сохраняет StoragePort.

    operation_id — явный ключ безопасного повтора. Для нового запроса нужен
    новый ID. prepare только читает; execute сначала проверяет квитанцию,
    затем готовит и передаёт весь набор в commit. Git-операции выполняет агент.
    files хранит размещение и выбранный вход T; process проверяет переходы.
    Зависимости собраны адаптером, сервис не создаёт окружение для AuthoringOperations.
    """

    def __init__(self, validator: DocumentValidator, files: WorkspaceFiles,
                 process: ProcessStateMachine, composer: FeatureWorkspaceComposer, *,
                 render: DocumentRender = render_document) -> None:
        self.validator, self.files = validator, files
        self.storage, self.layout = files.storage, files.layout
        self.process, self.composer = process, composer
        self.render = render
        self.editing = DocumentEditingOperations(validator, files, composer, process.configuration)

    def _intent(self, feature: str, request: TransitionRequest) -> str:
        component_name(feature)

        return json.dumps({"feature": feature, "event": request.event, "confirmed": request.confirmed,
            "layout": vars(self.layout),
            "target_main": self.files.target_input()},
            sort_keys=True)

    def prepare(self, identifier: str, feature: str, request: TransitionRequest) -> OperationResult:
        """Подготовить переход; close строит apply(T, D), reopening сохраняет main."""
        try:
            if self.process.configuration.diagnostics:
                raise OperationDiagnosticsError(self.process.configuration.diagnostics)

            intent = self._intent(feature, request)
            active = self.layout.active + "/" + feature
            archived = self.layout.archive + "/" + feature
            reader = (self.files.open_current() if request.event in {
                Event.REVISE_SPEC, Event.REVISE_PLAN, Event.REVISE_IMPLEMENTATION, Event.EXPAND,
            } else self.files.open())
            original_reader = reader
            assigned: object = []
            if request.event in {Event.APPROVE_SPEC, Event.APPROVE_PLAN, Event.COMPLETE, Event.CLOSE}:
                prepared_edits = self.editing.prepare(reader, feature)
                reader = prepared_edits.reader
                assigned = prepared_edits.data.get('assigned', [])
            snapshot = reader.snapshot
            spec_path = active + "/" + self.layout.spec
            archived_spec = archived + "/" + self.layout.spec

            if spec_path in snapshot.files and archived_spec in snapshot.files:
                raise OperationError("operation.feature_duplicate", "Feature exists in both active and archive", feature)

            from_archive = spec_path not in snapshot.files and archived_spec in snapshot.files
            source_root = archived if from_archive else active
            spec = reader.document(source_root + "/" + self.layout.spec)
            needed = self.process.required_materials(spec, request)
            evidence = None

            if needed:
                evidence = StageEvidence(main=reader.knowledge(), completed=reader.completed(),
                    delta=reader.deltas(source_root), declarations=reader.declarations(),
                    plan=reader.document(source_root + "/" + self.layout.plan) if "plan" in needed else None,
                    testrun=reader.document(source_root + "/" + self.layout.testrun) if "testrun" in needed else None)

            checked = self.process.prepare(spec, request, evidence=evidence)

            if not checked.ok:
                return OperationResult(identifier, "failed", diagnostics=checked.diagnostics)

            transition = checked.transition
            assert transition is not None  # checked.ok гарантирует подготовленный переход.

            if from_archive != (transition.action == "reopen"):
                raise OperationError("operation.feature_location", "Only reopening can move an archived feature to active", feature)

            desired = dict(snapshot.files)

            if transition.action == "close":
                if reader.subtree(archived):
                    raise OperationError("operation.archive_occupied", "Archive destination is occupied", archived)

                assert transition.view is not None  # Закрытие требует успешной сборки фичи.
                self._replace_main(desired, reader, self._main_result(reader, transition.view))
                for path in self.files.target_updates(reader, clear=True):
                    desired.pop(path, None)
            elif transition.action == "reopen":
                if reader.subtree(active):
                    raise OperationError("operation.active_occupied", "Active destination is occupied", active)

            destination = archived if transition.action == "close" else active

            # Sidecar-файлы и не нужные переходу материалы переносятся как есть.
            for path, image in reader.subtree(source_root).items():
                if transition.action == "close" and (path.endswith('.edit') or path.endswith('/' + EDIT_STATE)):
                    desired.pop(source_root + '/' + path, None)
                    continue
                desired[destination + "/" + path] = image

                if destination != source_root:
                    desired.pop(source_root + "/" + path, None)

            for physical, document in reader.parsed.items():
                if physical.startswith(source_root + "/"):
                    relative = physical[len(source_root) + 1:]
                    tree = transition.spec.tree if relative == self.layout.spec else document.tree
                    desired[destination + "/" + relative] = self.render(reader, physical, tree, transition.view)

            spec_edit = destination + '/' + self.layout.delta + '/' + MATERIAL_EDITS + '/spec.edit'
            if transition.action != 'close' and spec_edit in desired:
                # Возврат стадии сохраняет также ещё не собранное содержание черновика.
                try:
                    draft = self.editing.editor.parse(Source(spec_edit, desired[spec_edit].content.decode()))
                    for role in ('stage', 'route'):
                        name = self.process.configuration.names[role]
                        control = next(p for p in transition.spec.tree.parts[0].properties if p.name.text == name)
                        for index, prop in enumerate(draft.parts[0].properties):
                            if prop.name.text == name:
                                draft.parts[0].properties[index] = control
                    desired[spec_edit] = FileImage(self.editing.editor.guided(draft).encode(), desired[spec_edit].mode)
                except EditError:
                    pass  # Незаконченная правка не препятствует возврату на проектирование.
            transaction = self._transaction(identifier, intent, original_reader, desired)

            data = {"feature": feature, "id": transition.feature, "path": destination,
                    **state_fields(transition.route, transition.after)}
            if assigned:
                data['assigned'] = assigned
            return OperationResult(identifier, "prepared", PreparedOperation(transaction, transition, data), data=dict(data))
        except EditError as error:
            return OperationResult(identifier, "failed", diagnostics=error.diagnostics)
        except (OperationError, StorageError, OperationDiagnosticsError) as error:
            return operation_failure(identifier, error)

    def _transaction(
        self,
        identifier: str,
        intent: str,
        reader: WorkspaceSnapshotReader,
        desired: Mapping[str, FileImage],
    ) -> FileTransaction:
        """Сравнить полный желаемый набор файлов со снимком и собрать транзакцию.

        Сначала идут изменения main, затем материалов фичи. Отсутствие пути
        в desired означает удаление, отсутствие различий — отсутствие записи.
        Сохранённый снимок позволит хранилищу обнаружить внешнюю правку.
        """
        snapshot = reader.snapshot
        changes = tuple(FileChange(path, snapshot.files.get(path), desired.get(path))
                for path in sorted(snapshot.files.keys() | desired.keys(), key=lambda path: (
                    0 if path.startswith(self.layout.main + "/") else 1,
                    2 if path not in desired else 1, path)) if snapshot.files.get(path) != desired.get(path))

        return FileTransaction(identifier, intent, snapshot, changes)

    def _main_result(
        self,
        reader: WorkspaceSnapshotReader,
        view: WorkspaceView,
    ) -> dict[str, FileImage]:
        """Собрать байты будущего main из живых документов результата.

        Файлы, отличные от Markdown, берутся из выбранного T. Материалы
        spec/plan/testrun в main не выводятся. AST входного view не меняется.
        """
        target = {path: image for path, image in reader.main_files().items() if not path.endswith(".md")}

        for document in view.documents:
            if document.format not in {"spec", "plan", "testrun"}:
                relative_path(document.path)
                target[document.path] = self.render(reader, self.layout.main + "/" + document.path, document.tree, view)

        return target

    def _replace_main(
        self,
        desired: dict[str, FileImage],
        reader: WorkspaceSnapshotReader,
        target: Mapping[str, FileImage],
    ) -> None:
        """Заменить только область main в изменяемой карте desired.

        reader нужен для удаления прежних путей; target содержит будущие
        файлы с путями относительно main. Запись на диск здесь не выполняется.
        """
        for path in reader.subtree(self.layout.main):
            desired.pop(self.layout.main + "/" + path, None)

        for path, image in target.items():
            relative_path(path)
            desired[self.layout.main + "/" + path] = image

    def load(self, feature: str | None = None) -> WorkspaceResult:
        """Загрузить main и при необходимости отдельный view активной фичи.

        Результат можно передать WorkspaceQueries. Delta применяется к T;
        без явного T входом считается текущий main до включения фичи.
        Никаких файловых изменений и синхронизации подписей при чтении нет.
        """
        try:
            return self._load(self.files.open(), feature)
        except (OperationError, StorageError, OperationDiagnosticsError) as error:
            return WorkspaceResult(None, operation_failure("read", error).diagnostics)

    def _load(self, reader: WorkspaceSnapshotReader, feature: str | None) -> WorkspaceResult:
        """Построить состояние из одного снимка, не меняя файлы.

        Без feature проверяется исходный main вместе с архивными spec.
        При выборе фичи её delta применяется к T, после чего добавляются
        plan/testrun и проверяются ссылки на актуальные материалы.
        Исходный main и вычисленный результат остаются отдельными состояниями.
        """
        try:
            if self.process.configuration.diagnostics:
                return WorkspaceResult(None, list(self.process.configuration.diagnostics))

            active = None

            if feature is not None:
                active = self.layout.active + "/" + component_name(feature)

            completed = reader.completed()
            main = reader.knowledge()
            documents = [*main, *completed]

            if active is not None:
                spec = reader.document(active + "/" + self.layout.spec)
                documents.append(spec)

            declarations = reader.declarations()

            if active is None:
                return self.composer.base(documents, declarations=declarations)

            identifier = part_id(spec.tree.parts[0])
            applied = self.composer.compose(main, completed, spec, reader.deltas(active),
                                            declarations=declarations)

            if applied.workspace is None or applied.diagnostics:
                return WorkspaceResult(None, applied.diagnostics)

            assert identifier is not None  # compose проверил корень spec.
            view = applied.workspace.views[identifier]
            extras = []
            current = {"spec": identifier}

            for kind in ("plan", "testrun"):
                path = active + "/" + getattr(self.layout, kind)

                if path in reader.snapshot.files:
                    document = reader.document(path)
                    extras.append(document)
                    material_id = part_id(document.tree.parts[0])

                    if material_id is not None:
                        current[kind] = material_id

            return self.composer.attach(view, extras, current=current,
                                        declarations=declarations, base=documents)
        except (OperationError, StorageError, OperationDiagnosticsError) as error:
            return WorkspaceResult(None, operation_failure("read", error).diagnostics)

    def commit(self, prepared: PreparedOperation) -> OperationResult:
        """Передать подготовленный набор хранилищу и вернуть статус записи."""
        try:
            receipt = self.storage.commit(prepared.transaction)

            return OperationResult(receipt.identifier, "replayed" if receipt.replayed else receipt.status, prepared, data=dict(prepared.data))
        except (OperationError, StorageError) as error:
            return operation_failure(prepared.transaction.identifier, error)

    def feature_status(self, feature: str) -> OperationResult:
        """Показать следующий переход и пути, не применяя текущую delta."""
        try:
            if self.process.configuration.diagnostics:
                raise OperationDiagnosticsError(self.process.configuration.diagnostics)
            component_name(feature)
            reader = self.files.open()
            active = self.layout.active + "/" + feature
            archive = self.layout.archive + "/" + feature
            roots = [root for root in (active, archive) if root + "/" + self.layout.spec in reader.snapshot.files]
            if len(roots) != 1:
                raise OperationError("operation.feature_location", "Expected one active or archived feature", feature)
            root = roots[0]
            spec = reader.document(root + "/" + self.layout.spec)
            checked = self.validator.validate(spec.tree)
            if not checked.ok:
                raise OperationDiagnosticsError(checked.diagnostics)
            if checked.bindings[0].schema is not self.validator.catalog.schemas["spec"].root:
                raise OperationError("operation.spec_format", "Feature metadata must be a spec document", spec.path)
            header = spec.tree.parts[0]
            names = self.process.configuration.names
            try:
                route, stage = Route(symbol(header, names["route"])), Stage(symbol(header, names["stage"]))
            except ValueError as error:
                raise OperationError("process.metadata", "Feature requires valid Route and Status symbols", spec.path) from error
            if (stage == Stage.CLOSED) != (root == archive):
                raise OperationError("operation.feature_location", "Feature stage disagrees with its folder", spec.path)
            materials = {kind: path for kind in ("spec", "plan", "testrun")
                         if (path := root + "/" + getattr(self.layout, kind)) in reader.snapshot.files}
            delta = root + "/" + self.layout.delta
            return OperationResult("feature", "inspected", data={
                "feature": feature, "id": part_id(header), **state_fields(route, stage),
                "target_main": "explicit" if self.files.target_main is not None
                else "saved" if reader.target_main is not None else "working",
                "materials": materials,
                "delta": [delta + "/" + path for path in sorted(reader.subtree(delta)) if path.endswith(".md")],
            })
        except (OperationError, StorageError, OperationDiagnosticsError) as error:
            return operation_failure("feature", error)

    def validate_workspace(self) -> OperationResult:
        """Проверить фактический main и метаданные spec, без delta/T и записи.

        Plan/testrun и объявления raw delta относятся к проверке фичи.
        Активные spec разрешают Source повторно открытых фич.
        """
        try:
            reader = self.files.open_current()
            main = reader.knowledge()
            specs = (*reader.completed(), *reader.feature_specs(self.layout.active))
            built = WorkspaceBuilder(self.validator).build([*main, *specs])

            if built.workspace is None or built.diagnostics:
                raise OperationDiagnosticsError(built.diagnostics)

            view = built.workspace.views["main"]
            metadata = {doc.path for doc in specs}

            for doc in view.documents:
                if doc.path in metadata and doc.format != "spec":
                    raise OperationError("operation.spec_format", "Feature metadata must be a spec document", doc.path)

            return OperationResult("workspace", "ready", data={"workspace": True, "documents": len(main),
                "objects": sum(node.document.path not in metadata for node in view.objects.values())})
        except (OperationError, StorageError, OperationDiagnosticsError) as error:
            return operation_failure("workspace", error)

    def execute(self, identifier: str, feature: str, request: TransitionRequest) -> OperationResult:
        """Самостоятельно проверить и записать переход без предварительного check.

        Для нового запроса prepare выполняет все проверки. При диагностике
        commit не вызывается; точный повтор завершённой операции возвращает квитанцию.
        """
        try:
            receipt = self.storage.replay(identifier, self._intent(feature, request))

            if receipt is not None:
                return OperationResult(identifier, "replayed")
        except (OperationError, StorageError) as error:
            return operation_failure(identifier, error)

        prepared = self.prepare(identifier, feature, request)

        if not prepared.ok:
            return prepared

        assert prepared.prepared is not None

        return self.commit(prepared.prepared)

    def recover(self, *, rollback: bool | None = None) -> OperationResult:
        """Завершить либо откатить незаконченный файловый журнал через порт."""
        try:
            receipt = self.storage.recover(rollback=rollback)

            return OperationResult(receipt.identifier, receipt.status)
        except (OperationError, StorageError) as error:
            return operation_failure("recovery", error)
