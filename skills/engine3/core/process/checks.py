"""Проверки необходимых материалов с разрешением ссылок после применения delta."""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import PurePosixPath
from typing import Iterable

from ..composition import FeatureWorkspaceComposer
from ..formats import DocumentValidator
from ..formats.controls import process_controls
from ..models.common import Diagnostic, Span
from ..models.common.builtins import Stage
from ..models.delta import DeltaBatch
from ..models.process import StageEvidence
from ..models.syntax import AtomSyntax, PartSyntax, PropertySyntax, ReferenceSyntax, SymbolSyntax
from ..models.workspace import DocumentInput, WorkspaceView
from ..profiles import RuleContext
from ..workspace.content import part_id


def atoms(part: PartSyntax[PropertySyntax], name: str) -> list[AtomSyntax]:
    """Собрать атомы всех строк свойства с заданным именем, сохранив порядок."""
    return [atom for prop in part.properties if prop.name.text == name for atom in prop.value.items]


def symbol(part: PartSyntax[PropertySyntax], name: str) -> str | None:
    """Прочитать единственный символ свойства; иначе вернуть None."""
    values = atoms(part, name)

    return values[0].text if len(values) == 1 and isinstance(values[0], SymbolSyntax) else None


def targets(part: PartSyntax[PropertySyntax], name: str) -> list[str]:
    """Получить ID всех ссылок свойства без разрешения целей в Workspace."""
    return [atom.target for atom in atoms(part, name) if isinstance(atom, ReferenceSyntax)]


@dataclass(frozen=True)
class ProcessStageCheckResult:
    """Проверенное состояние и контекст правил либо набор ошибок."""

    # Состояние фичи после применения delta и добавления материалов.
    view: WorkspaceView | None = None
    # Проверенные записи delta, использованные при сборке.
    batch: DeltaBatch | None = None
    # Выбранные части и связи для выполнения правил профиля.
    rule_context: RuleContext | None = None
    # Ошибки проверки; при успехе набор пуст.
    diagnostics: tuple[Diagnostic, ...] = ()

    @property
    def ok(self) -> bool:
        return (self.view is not None and self.batch is not None
                and self.rule_context is not None and not self.diagnostics)


class ProcessStageChecker:
    """Проверяет материалы стадии, создавая отдельный сеанс на каждый вызов.

    validator и composer можно использовать повторно. Накопленные ошибки
    хранятся только внутри _ProcessStageCheck одного запуска.
    """

    def __init__(
        self,
        validator: DocumentValidator,
        composer: FeatureWorkspaceComposer | None = None,
    ) -> None:
        self.validator = validator
        self.composer = FeatureWorkspaceComposer(validator) if composer is None else composer

    def check(
        self,
        spec: DocumentInput,
        level: str,
        evidence: StageEvidence,
        *,
        required: Iterable[str] = (),
    ) -> ProcessStageCheckResult:
        """Проверить результат delta и материалы, выбранные машиной процесса."""
        return _ProcessStageCheck(self.validator, self.composer).check(spec, level, evidence, required=required)


class _ProcessStageCheck:
    """Один запуск проверки apply(T, D) и материалов без исправления входов."""

    def __init__(self, validator: DocumentValidator, composer: FeatureWorkspaceComposer) -> None:
        self.validator, self.composer = validator, composer
        self.diagnostics: list[Diagnostic] = []

    def error(self, code: str, message: str, span: Span | None = None) -> None:
        self.diagnostics.append(Diagnostic("process." + code, message, span))

    def check(
        self,
        spec: DocumentInput,
        level: str,
        evidence: StageEvidence,
        *,
        required: Iterable[str] = (),
    ) -> ProcessStageCheckResult:
        """Проверить исходные метаданные, apply(T, D) и необходимые материалы.

        level обозначает этап spec, plan, results или close; required содержит
        реальный набор материалов, включая требования профиля. Ссылки
        plan/testrun разрешаются только после вычисления результата фичи.
        При ошибках возвращается диагностика без частичного контекста правил.
        """
        feature = part_id(spec.tree.parts[0])

        for entry in evidence.completed:
            checked = self.validator.validate(entry.tree)
            self.diagnostics.extend(checked.diagnostics)

            if checked.ok:
                root = entry.tree.parts[0]

                if symbol(root, process_controls(self.validator.catalog)[0]["stage"]) != Stage.CLOSED:
                    self.error("archive_status", "Completed metadata must contain only CLOSED features", root.span)

        if self.diagnostics:
            return ProcessStageCheckResult(diagnostics=tuple(self.diagnostics))

        applied = self.composer.compose(evidence.main, evidence.completed, spec, evidence.delta,
                                        declarations=evidence.declarations)
        self.diagnostics.extend(applied.diagnostics)

        if applied.workspace is None or applied.diagnostics:
            return ProcessStageCheckResult(diagnostics=tuple(self.diagnostics))

        assert feature is not None  # Корень spec уже прошёл проверку в compose.
        view = applied.workspace.views[feature]

        if "plan" in required and evidence.plan is None:
            self.error("plan_required", "This transition requires a plan", spec.tree.span)

        if "testrun" in required and evidence.testrun is None:
            self.error("testrun_required", "This transition requires a testrun", spec.tree.span)

        if self.diagnostics:
            return ProcessStageCheckResult(diagnostics=tuple(self.diagnostics))

        materials = [(kind, getattr(evidence, kind)) for kind in ("plan", "testrun") if kind in required]
        extras = [doc for _, doc in materials]

        for expected, doc in materials:
            validated = self.validator.validate(doc.tree)
            self.diagnostics.extend(validated.diagnostics)

            if validated.ok:
                binding = validated.bindings[0]
                assert binding.part.annotation is not None
                kind = next(item.value.text for item in binding.part.annotation.items
                            if item.name.text == "type" and isinstance(item.value, SymbolSyntax))

                if kind != expected:
                    self.error("document_type", f"Expected a {expected} document", doc.tree.span)
                elif PurePosixPath(doc.path).parent != PurePosixPath(spec.path).parent:
                    self.error("material_path", f"{expected} must be in the same feature directory as spec", doc.tree.span)

        if self.diagnostics:
            return ProcessStageCheckResult(diagnostics=tuple(self.diagnostics))

        # Только результат фичи содержит plan/testrun. Исходный main не должен
        # разрешать их ссылки на ещё не созданные или удаляемые объекты.
        current = {"spec": feature}

        for kind, doc in materials:
            identifier = part_id(doc.tree.parts[0])
            assert identifier is not None  # Материал проверен по схеме выше.
            current[kind] = identifier

        materialized = self.composer.attach(view, extras, current=current)
        self.diagnostics.extend(materialized.diagnostics)

        if materialized.workspace is None or materialized.diagnostics:
            return ProcessStageCheckResult(diagnostics=tuple(self.diagnostics))

        view = materialized.workspace.views["main"]
        view = replace(view, name=feature)
        return ProcessStageCheckResult(view, applied.batch, RuleContext.feature(view, [spec, *extras]))
