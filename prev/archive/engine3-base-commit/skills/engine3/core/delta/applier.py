"""Построение отдельного предполагаемого состояния из raw delta и точной базы."""

from __future__ import annotations

from dataclasses import replace
import re
from types import MappingProxyType
from typing import Iterable

from ..formats import DocumentValidator
from ..models.common import Diagnostic
from ..models.delta import BaseSnapshot, DeltaResult
from ..models.syntax import StringSyntax
from ..models.workspace import DocumentInput, HistoryInput, IdentityDeclaration, Workspace
from ..workspace import WorkspaceBuilder
from .compiler import DeltaCompiler
from .state import apply_versions, assemble, versions


def full_commit(value):
    """Полный шестнадцатеричный идентификатор SHA-1 либо SHA-256, не короткий SHA."""
    return re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", value) is not None


class DeltaApplier:
    """Применяет операции в памяти и проверяет полный результат через Workspace.

    Исходная база обязательна: только актуального main недостаточно, чтобы
    обнаружить исчезнувших или вынесенных потомков каскадного удаления.
    Никакие исходные AST, Previous или Base-commit автоматически не меняются.
    """

    def __init__(self, validator: DocumentValidator):
        self.validator = validator

    def apply(self, workspace: Workspace, feature: str, documents: Iterable[DocumentInput], *,
              base: BaseSnapshot) -> DeltaResult:
        """Получить Workspace с новым view[feature] или конфликт без частичного результата.

        base.commit сверяется с Base-commit spec. Связь переданных деревьев
        с указанным Git-коммитом обеспечивает агент, не движок.
        """
        compiled = DeltaCompiler().compile(feature, documents)
        if not compiled.ok:
            return DeltaResult(None, diagnostics=compiled.diagnostics)
        batch = compiled.batch
        current_view = workspace.views["main"]
        feature_node = current_view.objects.get(feature)
        diagnostics = []
        if feature_node is None or not feature_node.is_document or feature_node.format != "spec":
            diagnostics.append(Diagnostic("delta.feature", "The current feature must be a known spec document", None))
        else:
            commit = next((prop.value.items[0] for prop in feature_node.part.properties
                           if prop.name.text == "Base-commit" and len(prop.value.items) == 1), None)
            if (not full_commit(base.commit) or not isinstance(commit, StringSyntax)
                    or commit.text != base.commit):
                diagnostics.append(Diagnostic("delta.base_commit", "The supplied base does not match spec Base-commit", feature_node.part.span))
        if diagnostics:
            return DeltaResult(None, batch, diagnostics=diagnostics)
        current = versions(current_view)
        initial = versions(base.view)
        occupied = set(workspace.ids.occupied_ids)
        # Повторное чтение активной delta уже занимает её новые ID. Это не
        # независимое создание, если единственный ADDED принадлежит этой фиче.
        for record in batch.records:
            claims = workspace.ids.declarations.get(record.identifier, ())
            occurrences = workspace.ids.occurrences.get(record.identifier, ())
            if (record.identifier not in current and len(claims) == 1
                    and claims[0].change == "ADDED" and claims[0].feature == feature
                    and all(node.source == feature for node in occurrences)):
                occupied.discard(record.identifier)
        changed = apply_versions(workspace.catalog, current, initial, batch, occupied, diagnostics,
                                  source_title=feature_node.title)
        if changed is None:
            return DeltaResult(None, batch, diagnostics=diagnostics)
        originals = tuple(DocumentInput(doc.path, doc.tree, doc.origins) for doc in current_view.documents)
        origins = {key: node.origin or node.part for key, node in current_view.objects.items()}
        result_documents = assemble(changed, originals, MappingProxyType(origins))
        known = [claim for claims in workspace.ids.declarations.values() for claim in claims if claim.feature != feature]
        known.extend(IdentityDeclaration(record.identifier, record.change, feature, record.previous,
                                         record.path, record.part.span) for record in batch.records)
        views = {name: tuple(DocumentInput(doc.path, doc.tree, doc.origins) for doc in view.documents)
                 for name, view in workspace.views.items() if name not in {"main", feature}}
        views[feature] = result_documents
        previous = dict(workspace.views)
        previous[feature] = current_view
        changes = {feature: {identifier: unit.change for identifier, unit in changed.items() if unit.change is not None}}
        built = WorkspaceBuilder(self.validator).build(originals, views=views,
            declarations=known, previous=previous, changes=changes)
        if not built.ok:
            return DeltaResult(None, batch, diagnostics=built.diagnostics)
        history = tuple(entry for entry in workspace.history if entry.feature != feature)
        history += tuple(HistoryInput(feature, doc) for doc in batch.documents)
        result_workspace = replace(built.workspace, history=history)
        return DeltaResult(result_workspace, batch)
