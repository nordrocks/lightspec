"""Построение рабочего состояния из текущего main и raw delta."""

from __future__ import annotations

from dataclasses import replace
from types import MappingProxyType
from typing import Iterable

from ..formats import DocumentValidator
from ..formats.controls import delta_contract, delta_eligible
from ..models.common import Diagnostic
from ..models.common.builtins import ChangeKind
from ..models.delta import DeltaResult
from ..models.workspace import DeltaInput, DocumentInput, IdentityDeclaration, Workspace
from ..workspace import WorkspaceBuilder
from .compiler import DeltaCompiler
from .state import assemble, DeltaApplySession, versions


class DeltaApplier:
    """Применяет операции в памяти и проверяет полный результат через Workspace.

    Исходный Workspace сохраняется. Применимость проверяется по текущему
    Source; Previous автоматически не исправляется.
    """

    def __init__(self, validator: DocumentValidator) -> None:
        self.validator = validator

    def apply(
        self,
        workspace: Workspace,
        feature: str,
        documents: Iterable[DocumentInput],
    ) -> DeltaResult:
        """Получить Workspace с новым view[feature] или конфликт без частичного
        результата.

        Source не является точной ревизией содержания. Содержательные
        пересечения оценивает вызывающая сторона.
        """
        compiled = DeltaCompiler().compile(feature, documents)

        if compiled.batch is None or compiled.diagnostics:
            return DeltaResult(None, diagnostics=compiled.diagnostics)

        batch = compiled.batch
        current_view = workspace.views["main"]
        feature_node = current_view.objects.get(feature)
        diagnostics = []

        if feature_node is None or not feature_node.is_document or feature_node.format != "spec":
            diagnostics.append(Diagnostic("delta.feature", "The current feature must be a known spec document", None))

        diagnostics.extend(delta_contract(workspace.catalog))

        if diagnostics:
            return DeltaResult(None, batch, diagnostics=diagnostics)

        assert feature_node is not None  # Выше уже проверены наличие и тип spec.
        current = versions(current_view)
        occupied = set(workspace.ids.occupied_ids)

        # Повторное чтение активной delta уже занимает её новые ID. Это не
        # независимое создание, если единственный ADDED принадлежит этой фиче.
        for record in batch.records:
            claims = workspace.ids.declarations.get(record.identifier, ())
            occurrences = workspace.ids.occurrences.get(record.identifier, ())

            if (record.identifier not in current and len(claims) == 1
                    and claims[0].change == ChangeKind.ADDED and claims[0].feature == feature
                    and all(node.source == feature for node in occurrences)):
                occupied.discard(record.identifier)

        changed = DeltaApplySession(workspace.catalog, current, batch, occupied, diagnostics,
                                   source_title=feature_node.title).run()

        if changed is None:
            return DeltaResult(None, batch, diagnostics=diagnostics)

        for record in batch.records:
            unit = changed.get(record.identifier)

            if unit is not None and not delta_eligible(unit.format, unit.schema):
                diagnostics.append(Diagnostic("delta.schema", "Delta requires an identifiable knowledge object with required Source: ref(spec)", record.part.span))

        if diagnostics:
            return DeltaResult(None, batch, diagnostics=diagnostics)

        originals = tuple(DocumentInput(doc.path, doc.tree, doc.origins) for doc in current_view.documents)
        origins = {key: node.origin or node.part for key, node in current_view.objects.items()}
        result_documents = assemble(changed, originals, MappingProxyType(origins))
        own_added = {record.identifier for record in batch.records if record.change == ChangeKind.ADDED}
        known = [claim for claims in workspace.ids.declarations.values() for claim in claims
                 if claim.feature != feature or claim.identifier not in own_added]
        known.extend(IdentityDeclaration(record.identifier, record.change, feature,
                                         record.path, record.part.span) for record in batch.records)
        views = {name: tuple(DocumentInput(doc.path, doc.tree, doc.origins) for doc in view.documents)
                 for name, view in workspace.views.items() if name not in {"main", feature}}
        views[feature] = result_documents
        previous = dict(workspace.views)
        previous[feature] = current_view
        changes = {feature: {identifier: unit.change for identifier, unit in changed.items() if unit.change is not None}}
        built = WorkspaceBuilder(self.validator).build(originals, views=views,
            declarations=known, previous=previous, changes=changes)

        if built.workspace is None or built.diagnostics:
            return DeltaResult(None, batch, diagnostics=built.diagnostics)

        deltas = tuple(entry for entry in workspace.deltas if entry.feature != feature)
        deltas += tuple(DeltaInput(feature, doc) for doc in batch.documents)
        result_workspace = replace(built.workspace, deltas=deltas)

        return DeltaResult(result_workspace, batch)
