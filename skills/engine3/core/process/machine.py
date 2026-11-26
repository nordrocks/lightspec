"""Явная таблица событий, условий и действий двух согласованных маршрутов."""

from __future__ import annotations

from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Mapping

from ..formats import DocumentValidator
from ..formats.controls import process_controls
from ..models.common import Diagnostic
from ..models.process import (
    Event, PreparedTransition, ProcessConfiguration, Route, Stage, StageEvidence,
    TransitionRequest, TransitionResult,
)
from ..models.profiles import Profile
from ..models.syntax import SymbolSyntax
from ..models.workspace import DocumentInput
from ..profiles import ProfileEvaluator
from ..workspace.content import part_id
from .checks import ProcessStageChecker, symbol


@dataclass(frozen=True)
class ProcessTransitionRule:
    """Правило одного перехода: следующая стадия и необходимые проверки."""

    # Стадия, которая будет записана в новый spec.
    target: Stage
    # Уровень проверки материалов; None для возвратов без применения delta.
    check: str | None = None
    # Требуется ли явное подтверждение именно этого перехода.
    confirmation: bool = False
    # Файловое действие: обновить, закрыть или вернуть фичу из архива.
    action: str = "update"
    # Новый маршрут; None сохраняет текущий.
    route: Route | None = None


def _rules() -> Mapping[tuple[Route, Stage, Event], ProcessTransitionRule]:
    """Построить неизменяемую таблицу событий для полного и быстрого маршрутов."""
    table: dict[tuple[Route, Stage, Event], ProcessTransitionRule] = {}

    for route in Route:
        first = Stage.SPEC_APPROVED if route == Route.FULL else Stage.DRAFT

        if route == Route.FULL:
            table[route, Stage.DRAFT, Event.APPROVE_SPEC] = ProcessTransitionRule(Stage.SPEC_APPROVED, "spec", True)

        table[route, first, Event.APPROVE_PLAN] = ProcessTransitionRule(Stage.PLAN_APPROVED, "plan", True)
        table[route, Stage.PLAN_APPROVED, Event.COMPLETE] = ProcessTransitionRule(Stage.IMPLEMENTED, "results")
        table[route, Stage.IMPLEMENTED, Event.CLOSE] = ProcessTransitionRule(Stage.CLOSED, "close", True, "close")
        stages = [Stage.DRAFT, Stage.PLAN_APPROVED, Stage.IMPLEMENTED, Stage.CLOSED]

        if route == Route.FULL:
            stages.insert(1, Stage.SPEC_APPROVED)

        for stage in stages:
            table[route, stage, Event.REVISE_SPEC] = ProcessTransitionRule(Stage.DRAFT, action="reopen" if stage == Stage.CLOSED else "update")
            target = Stage.DRAFT if stage == Stage.DRAFT or route == Route.QUICK else Stage.SPEC_APPROVED
            table[route, stage, Event.REVISE_PLAN] = ProcessTransitionRule(target, action="reopen" if stage == Stage.CLOSED else "update")
            target = Stage.PLAN_APPROVED if stage in {Stage.IMPLEMENTED, Stage.CLOSED} else stage
            table[route, stage, Event.REVISE_IMPLEMENTATION] = ProcessTransitionRule(target, action="reopen" if stage == Stage.CLOSED else "update")

            if route == Route.QUICK and stage != Stage.CLOSED:
                table[route, stage, Event.EXPAND] = ProcessTransitionRule(Stage.DRAFT, route=Route.FULL)

    return MappingProxyType(table)


TRANSITIONS = _rules()


def state_fields(route: Route, stage: Stage) -> dict[str, object]:
    """Одна проекция состояния для status и ответов команд записи."""
    forward = next(((event, rule) for (r, s, event), rule in TRANSITIONS.items()
                    if r == route and s == stage and rule.check is not None), None)
    return {"route": route.value, "stage": stage.value,
            "next_event": forward[0].value if forward else None,
            "confirmation_required": forward[1].confirmation if forward else False}


class ProcessStateMachine:
    """Готовит новый spec и действие операции, не меняя ни одного входного AST.

    prepare не подтверждает фактическое закрытие: операция следующего слоя
    обязана проверить и сохранить main, архив и статус через один журнал.
    Для возврата проверяются spec и событие; причины возврата выбирает агент.
    """

    def __init__(self, validator: DocumentValidator, profile: Profile | None = None, *,
                 checker: ProcessStageChecker | None = None) -> None:
        self.validator = validator
        self.checker = ProcessStageChecker(validator) if checker is None else checker
        self.profile = profile if profile is not None else Profile()
        controls, diagnostics = process_controls(validator.catalog)

        if self.profile.guards and self.profile.catalog is not validator.catalog:
            diagnostics.append(Diagnostic("profile.catalog", "Compile the profile against this validator catalog", None))

        self.configuration = ProcessConfiguration(controls, tuple(diagnostics))

    def required_materials(self, spec: DocumentInput, request: TransitionRequest) -> frozenset[str]:
        """Подсказать операции, что загрузить; допустимость решает prepare.

        Состав выводится из той же таблицы, поэтому адаптер не дублирует
        маршрут и не требует testrun при согласовании spec или возврате.
        """
        if self.configuration.diagnostics or not self.validator.validate(spec.tree).ok:
            return frozenset()

        root = spec.tree.parts[0]

        try:
            rule = TRANSITIONS.get((Route(symbol(root, self.configuration.names["route"])), Stage(symbol(root, self.configuration.names["stage"])), request.event))
        except ValueError:
            return frozenset()

        if rule is None or rule.check is None:
            return frozenset()

        return self._required_materials(rule, request.event)

    def _required_materials(self, rule: ProcessTransitionRule, event: Event) -> frozenset[str]:
        """Материалы уже выбранного перехода без повторной проверки spec."""
        names = {"main", "completed", "delta"}

        if rule.check != "spec":
            names.add("plan")

        if rule.check in {"results", "close"}:
            names.add("testrun")

        for guard in self.profile.guards:
            if event.value in guard.before:
                for assertion in (*guard.when, *guard.count, *guard.equals, *guard.coverage):
                    if assertion.selector.format in {"plan", "testrun"}:
                        names.add(assertion.selector.format)

        return frozenset(names)

    def prepare(self, spec: DocumentInput, request: TransitionRequest, *,
                evidence: StageEvidence | None = None) -> TransitionResult:
        """Проверить событие текущих материалов и вернуть проект перехода.

        На прямом ходе evidence обязательны; confirmed=True нужен только
        этому переходу. Ошибка возвращает transition=None без частичного
        обновления стадии/маршрута и без изменения входных материалов.
        """
        if self.configuration.diagnostics:
            return TransitionResult(None, list(self.configuration.diagnostics))

        checked = self.validator.validate(spec.tree)

        if not checked.ok:
            return TransitionResult(None, checked.diagnostics)

        root = spec.tree.parts[0]

        def failure(code: str, message: str) -> TransitionResult:
            return TransitionResult(None, [Diagnostic("process." + code, message, root.span)])

        assert root.annotation is not None
        kind = next(item.value.text for item in root.annotation.items
                    if item.name.text == "type" and isinstance(item.value, SymbolSyntax))

        if kind != "spec":
            return failure("spec_type", "A transition requires a spec document")

        try:
            route = Route(symbol(root, self.configuration.names["route"]))
            before = Stage(symbol(root, self.configuration.names["stage"]))
        except ValueError:
            return failure("metadata", "Spec requires valid Route and Status symbols")

        rule = TRANSITIONS.get((route, before, request.event))

        if rule is None:
            return failure("event", "This event is not permitted in the current route and stage")

        if rule.confirmation and request.confirmed is not True:
            return failure("confirmation", "Human confirmation is required for this transition and current materials")

        view = batch = None

        if rule.check is not None:
            if evidence is None:
                return failure("evidence", "This forward transition requires stage materials")

            stage_check = self.checker.check(spec, rule.check, evidence, required=self._required_materials(rule, request.event))

            if not stage_check.ok:
                return TransitionResult(None, list(stage_check.diagnostics))

            view, batch = stage_check.view, stage_check.batch
            assert stage_check.rule_context is not None
            diagnostics = ProfileEvaluator().evaluate(self.profile, request.event.value, stage_check.rule_context)

            if diagnostics:
                return TransitionResult(None, diagnostics)

        after_route = rule.route or route
        values = {self.configuration.names["stage"]: rule.target.value, self.configuration.names["route"]: after_route.value}
        properties = [replace(prop, value=replace(prop.value, items=[
            SymbolSyntax(values[prop.name.text], prop.value.items[0].span)]))
            if prop.name.text in values else prop for prop in root.properties]
        updated = DocumentInput(spec.path, replace(spec.tree, parts=[replace(root, properties=properties)]), spec.origins)
        validated = self.validator.validate(updated.tree)

        if not validated.ok:
            return TransitionResult(None, validated.diagnostics)

        feature = part_id(root)
        assert feature is not None  # Проверка spec требует ID корня.

        return TransitionResult(PreparedTransition(
            feature, request, before, rule.target, after_route, updated, rule.action, view, batch))
