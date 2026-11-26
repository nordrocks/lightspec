"""Проверка завершённой истории и согласованности собственных версий main."""

from __future__ import annotations

from dataclasses import replace
from types import MappingProxyType
from typing import Iterable

from ..delta.applier import full_commit
from ..delta.compiler import DeltaCompiler
from ..delta.state import apply_versions, assemble, placement, versions
from ..formats import DocumentValidator
from ..models.common import Diagnostic
from ..models.common.builtins import ChangeKind
from ..models.delta import DeltaBatch, FeatureHistory, HistoryResult
from ..models.syntax import ReferenceSyntax, StringSyntax
from ..models.workspace import WorkspaceView
from ..workspace import WorkspaceBuilder
from ..workspace.content import part_data, part_id


def version_data(unit):
    """Прямое сравнение версии без порядка независимых соседей и подписей ref."""
    return unit.format, unit.schema.label, unit.source, placement(unit), part_data(unit.content)


class HistoryChecker:
    """Проверяет архив как DAG фич и сравнивает его ожидаемые объекты с main.

    Source должен обозначать именно опубликованную версию этого объекта,
    а не просто существующую фичу. Быстрые фичи без delta входят в Based-on,
    но не создают версий объектов. Порядок файлов/дат не выбирает победителя.
    """

    def __init__(self, validator: DocumentValidator):
        self.validator = validator

    def check(self, main: WorkspaceView, completed: Iterable[FeatureHistory]) -> HistoryResult:
        """Вернуть ожидаемые живые/удалённые версии и heads либо конфликт.

        Вызывающая операция передаёт только завершённые фичи; разрешение
        перехода в CLOSED проверит машина состояний. Git не используется.
        """
        return _History(self.validator, main, tuple(completed)).run()


class _History:
    """Одна проверка: граф контекста, версии по фичам и набор исторических ID."""

    def __init__(self, validator, main, completed):
        self.validator = validator
        self.main = main
        self.completed = completed
        self.diagnostics = []
        self.features = {}
        self.based_on = {}
        self.batches = {}
        self.ancestors = {}
        self.states = {}

    def error(self, code, message, span=None, related=None):
        self.diagnostics.append(Diagnostic("history." + code, message, span,
                                           (related,) if related is not None else ()))

    def run(self):
        for entry in self.completed:
            result = self.validator.validate(entry.spec.tree)
            self.diagnostics.extend(result.diagnostics)
            if not result.ok:
                continue
            root = entry.spec.tree.parts[0]
            kind = next(item.value.text for item in root.annotation.items if item.name.text == "type")
            identifier = part_id(root)
            if kind != "spec":
                self.error("feature_type", "Completed feature metadata must be a spec", root.span)
                continue
            if identifier in self.features:
                self.error("duplicate_feature", "Repeated completed feature ID", root.span, self.features[identifier].spec.tree.span)
                continue
            dependencies = []
            for prop in root.properties:
                if prop.name.text == "Based-on":
                    if not all(isinstance(atom, ReferenceSyntax) for atom in prop.value.items):
                        self.error("based_on", "Based-on requires feature references", prop.span)
                    else:
                        dependencies = [atom.target for atom in prop.value.items]
            commit = next((prop.value.items[0] for prop in root.properties
                           if prop.name.text == "Base-commit" and len(prop.value.items) == 1), None)
            if not isinstance(commit, StringSyntax) or not full_commit(commit.text):
                self.error("base_commit", "Completed spec needs a full Base-commit", root.span)
            self.features[identifier] = entry
            self.based_on[identifier] = dependencies
            compiled = DeltaCompiler().compile(identifier, entry.deltas)
            self.diagnostics.extend(compiled.diagnostics)
            if compiled.ok:
                self.batches[identifier] = compiled.batch
        for identifier, dependencies in self.based_on.items():
            for dependency in dependencies:
                if dependency not in self.features:
                    self.error("missing_feature", f"Based-on target {dependency} is unavailable", self.features[identifier].spec.tree.span)
        if self.diagnostics:
            return HistoryResult(None, diagnostics=self.diagnostics)
        ordered = []
        visiting = set()

        def visit(identifier):
            if identifier in self.ancestors:
                return
            if identifier in visiting:
                self.error("cycle", "Cyclic Based-on", self.features[identifier].spec.tree.span)
                return
            visiting.add(identifier)
            for dependency in self.based_on[identifier]:
                visit(dependency)
            visiting.remove(identifier)
            self.ancestors[identifier] = {identifier}.union(*(self.ancestors.get(item, set()) for item in self.based_on[identifier]))
            ordered.append(identifier)

        for identifier in sorted(self.features):
            visit(identifier)
        creations = {}
        for identifier, batch in self.batches.items():
            for record in batch.records:
                if record.change == "ADDED":
                    if record.identifier in creations:
                        self.error("id_collision", f"Independent creations share ID {record.identifier}",
                                   record.part.span, creations[record.identifier].part.span)
                    creations[record.identifier] = record
        if self.diagnostics:
            return HistoryResult(None, diagnostics=self.diagnostics)
        for identifier in ordered:
            context = self.merge(self.states[parent] for parent in self.based_on[identifier])
            live = {key: unit for key, unit in context.items() if unit.deleted_by is None}
            if self.diagnostics:
                break
            changed = apply_versions(self.validator.catalog, live, live, self.batches[identifier],
                                     set(context) | set(self.features), self.diagnostics)
            if changed is None:
                break
            state = dict(context)
            state.update(changed)
            for key, unit in changed.items():
                if unit.change == ChangeKind.REMOVED:
                    state[key] = replace(unit, deleted_by=identifier)
            self.states[identifier] = state
            # Проверка исторических данных использует полную схему и ссылки.
            # Взаимный порядок независимых вставок не сравнивается с main.
            documents = assemble(changed)
            metadata = tuple(entry.spec for entry in self.features.values())
            checked = WorkspaceBuilder(self.validator).build([*documents, *metadata])
            self.diagnostics.extend(checked.diagnostics)
            if self.diagnostics:
                break
        if self.diagnostics:
            return HistoryResult(None, diagnostics=self.diagnostics)
        referenced = {parent for parents in self.based_on.values() for parent in parents}
        heads = tuple(sorted(self.features.keys() - referenced))
        expected = self.merge(self.states[head] for head in heads)
        if self.diagnostics:
            return HistoryResult(None, diagnostics=self.diagnostics)
        live = {key: unit for key, unit in expected.items() if unit.deleted_by is None}
        removed = {key: unit for key, unit in expected.items() if unit.deleted_by is not None}
        # Отдельно допустимые ветви могут вместе нарушить Parent/ссылки/схему.
        # Проверяем объединённый результат, не изобретая хронологию вставок.
        checked_layout = apply_versions(self.validator.catalog, live, live,
            DeltaBatch(heads[0] if heads else "", (), ()), set(expected), self.diagnostics)
        if checked_layout is not None:
            live = checked_layout
            checked = WorkspaceBuilder(self.validator).build([
                *assemble(live), *(entry.spec for entry in self.features.values())])
            self.diagnostics.extend(checked.diagnostics)
        if self.diagnostics:
            return HistoryResult(None, diagnostics=self.diagnostics)
        actual = versions(self.main)
        for identifier, unit in actual.items():
            if unit.source is None and any(prop.name == "Source" for prop in unit.schema.properties):
                self.error("missing_source", f"Main object {identifier} has no version Source", unit.content.span)
        actual = {key: unit for key, unit in actual.items() if unit.source is not None}
        for identifier in sorted(actual.keys() | live.keys()):
            observed = actual.get(identifier)
            wanted = live.get(identifier)
            if observed is None:
                self.error("missing_object", f"Main is missing historical object {identifier}", wanted.content.span)
            elif wanted is None:
                self.error("unexpected_object", f"Main object {identifier} has no live historical version", observed.content.span)
            elif version_data(observed) != version_data(wanted):
                self.error("main_version", f"Main disagrees with the latest historical version of {identifier}",
                           observed.content.span, wanted.content.span)
        return HistoryResult(None, diagnostics=self.diagnostics) if self.diagnostics else HistoryResult(
            MappingProxyType(live), MappingProxyType(removed), heads)

    def merge(self, states):
        """Слить контексты по достижимости версий, без last-write-wins и дат файлов."""
        result = {}
        for state in states:
            for identifier, unit in state.items():
                if identifier not in result:
                    result[identifier] = unit
                    continue
                prior = result[identifier]
                previous_event = prior.deleted_by or prior.source
                event = unit.deleted_by or unit.source
                if previous_event == event:
                    if version_data(prior) != version_data(unit) or prior.deleted_by != unit.deleted_by:
                        self.error("version_content", "One historical version has contradictory contents", unit.content.span, prior.content.span)
                elif previous_event in self.ancestors[event]:
                    result[identifier] = unit
                elif event not in self.ancestors[previous_event]:
                    self.error("parallel_versions", f"Parallel incompatible versions of {identifier}", unit.content.span, prior.content.span)
        return result
