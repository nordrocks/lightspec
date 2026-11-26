"""Проверки необходимых материалов с разрешением ссылок после применения delta."""

from __future__ import annotations

from dataclasses import replace

from ..delta import DeltaApplier
from ..history import HistoryChecker
from ..models.common import Diagnostic
from ..models.delta import FeatureHistory
from ..formats.controls import process_controls
from ..profiles import RuleContext
from ..models.syntax import ReferenceSyntax, SymbolSyntax
from ..models.workspace import DocumentInput, HistoryInput
from ..workspace import WorkspaceBuilder
from ..workspace.content import part_id


def atoms(part, name):
    return [atom for prop in part.properties if prop.name.text == name for atom in prop.value.items]


def symbol(part, name):
    values = atoms(part, name)
    return values[0].text if len(values) == 1 and isinstance(values[0], SymbolSyntax) else None


def targets(part, name):
    return [atom.target for atom in atoms(part, name) if isinstance(atom, ReferenceSyntax)]


class StageChecker:
    """Один запуск проверки; никакие документы/метаданные базы не исправляются."""

    def __init__(self, validator):
        self.validator = validator
        self.diagnostics = []

    def error(self, code, message, span=None):
        self.diagnostics.append(Diagnostic("process." + code, message, span))

    def check(self, spec, level, evidence, *, required=()):
        """level: spec, plan, results, close. База проверяется на каждом ходе вперёд."""
        feature = part_id(spec.tree.parts[0])
        for entry in evidence.completed:
            checked = self.validator.validate(entry.spec.tree)
            self.diagnostics.extend(checked.diagnostics)
            if checked.ok:
                root = entry.spec.tree.parts[0]
                if symbol(root, process_controls(self.validator.catalog)[0]["stage"]) != "CLOSED":
                    self.error("archive_status", "History must contain only CLOSED features", root.span)
        if evidence.base is None:
            self.error("base_required", "The exact Base-commit snapshot is required", spec.tree.span)
        if self.diagnostics:
            return None, None

        history = tuple(HistoryInput(part_id(entry.spec.tree.parts[0]), doc)
                        for entry in evidence.completed for doc in entry.deltas)
        built = WorkspaceBuilder(self.validator).build(
            [*evidence.main, *(entry.spec for entry in evidence.completed), spec], history=history)
        self.diagnostics.extend(built.diagnostics)
        if not built.ok:
            return None, None
        checked = HistoryChecker(self.validator).check(built.workspace.views["main"], evidence.completed)
        self.diagnostics.extend(checked.diagnostics)
        if not checked.ok:
            return None, None
        self.context(spec, evidence.completed, checked.heads)
        if self.diagnostics:
            return None, None
        applied = DeltaApplier(self.validator).apply(built.workspace, feature, evidence.delta, base=evidence.base)
        self.diagnostics.extend(applied.diagnostics)
        if not applied.ok:
            return None, None
        view = applied.workspace.views[feature]
        if level == "close":
            # Проверяем также будущий архив F: применение к актуальному main
            # должно соответствовать истории с F, а не только старому архиву.
            future = HistoryChecker(self.validator).check(
                view, (*evidence.completed, FeatureHistory(spec, evidence.delta)))
            self.diagnostics.extend(future.diagnostics)
            if not future.ok:
                return None, None

        if "plan" in required and evidence.plan is None:
            self.error("plan_required", "This transition requires a plan", spec.tree.span)
        if "testrun" in required and evidence.testrun is None:
            self.error("testrun_required", "This transition requires a testrun", spec.tree.span)
        if self.diagnostics:
            return None, None
        materials = [(kind, getattr(evidence, kind)) for kind in ("plan", "testrun") if kind in required]
        extras = [doc for _, doc in materials]
        for expected, doc in materials:
            validated = self.validator.validate(doc.tree)
            self.diagnostics.extend(validated.diagnostics)
            if validated.ok:
                binding = validated.bindings[0]
                kind = next(item.value.text for item in binding.part.annotation.items if item.name.text == "type")
                if kind != expected:
                    self.error("document_type", f"Expected a {expected} document", doc.tree.span)
        if self.diagnostics:
            return None, None

        # Только результат фичи содержит plan/testrun. Исходный main не должен
        # разрешать их ссылки на ещё не созданные или удаляемые объекты.
        materialized = WorkspaceBuilder(self.validator).build(
            [*(DocumentInput(doc.path, doc.tree, doc.origins) for doc in view.documents), *extras],
            previous={"main": view},
            current={"spec": feature, **{kind: part_id(doc.tree.parts[0])
                for kind, doc in materials}})
        self.diagnostics.extend(materialized.diagnostics)
        if not materialized.ok:
            return None, None
        view = materialized.workspace.views["main"]
        view = replace(view, name=feature)
        self.rule_context = RuleContext.feature(view, [spec, *extras])
        return view, applied.batch

    def context(self, spec, completed, heads):
        """Based-on покрывает все текущие вершины; SHA и Previous не обновляются."""
        roots = {part_id(entry.spec.tree.parts[0]): entry.spec.tree.parts[0] for entry in completed}
        selected = targets(spec.tree.parts[0], "Based-on")
        if len(set(selected)) != len(selected):
            self.error("based_on_duplicate", "Repeated Based-on feature", spec.tree.span)
        if any(identifier not in roots for identifier in selected):
            self.error("based_on", "Based-on must reference completed features", spec.tree.span)
            return
        known = set()
        pending = list(selected)
        while pending:
            identifier = pending.pop()
            if identifier not in known:
                known.add(identifier)
                pending.extend(targets(roots[identifier], "Based-on"))
        if not set(heads) <= known:
            self.error("stale_base", "Based-on does not include the current completed context", spec.tree.span)

