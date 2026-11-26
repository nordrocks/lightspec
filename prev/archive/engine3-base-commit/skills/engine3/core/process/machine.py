"""Явная таблица событий, условий и действий двух согласованных маршрутов."""

from __future__ import annotations

from dataclasses import dataclass, replace
from types import MappingProxyType

from ..models.common import Diagnostic
from ..models.process import (
    Event, PreparedTransition, Route, Stage, StageEvidence, TransitionRequest,
    TransitionResult,
)
from ..models.syntax import SymbolSyntax
from ..models.workspace import DocumentInput
from ..formats import DocumentValidator
from ..formats.controls import process_controls
from ..models.profiles import Profile
from ..profiles import ProfileEvaluator
from ..workspace.content import part_id
from .checks import StageChecker, symbol


@dataclass(frozen=True)
class Rule:
    target: Stage
    check: str | None = None
    confirmation: bool = False
    action: str = "update"
    route: Route | None = None


def _rules():
    table = {}
    for route in Route:
        first = Stage.SPEC_APPROVED if route == Route.FULL else Stage.DRAFT
        if route == Route.FULL:
            table[route, Stage.DRAFT, Event.APPROVE_SPEC] = Rule(Stage.SPEC_APPROVED, "spec", True)
        table[route, first, Event.APPROVE_PLAN] = Rule(Stage.PLAN_APPROVED, "plan", True)
        table[route, Stage.PLAN_APPROVED, Event.COMPLETE] = Rule(Stage.IMPLEMENTED, "results")
        table[route, Stage.IMPLEMENTED, Event.CLOSE] = Rule(Stage.CLOSED, "close", True, "close")
        stages = [Stage.DRAFT, Stage.PLAN_APPROVED, Stage.IMPLEMENTED, Stage.CLOSED]
        if route == Route.FULL:
            stages.insert(1, Stage.SPEC_APPROVED)
        for stage in stages:
            table[route, stage, Event.REVISE_SPEC] = Rule(Stage.DRAFT, action="reopen" if stage == Stage.CLOSED else "update")
            target = Stage.DRAFT if stage == Stage.DRAFT or route == Route.QUICK else Stage.SPEC_APPROVED
            table[route, stage, Event.REVISE_PLAN] = Rule(target, action="reopen" if stage == Stage.CLOSED else "update")
            target = Stage.PLAN_APPROVED if stage in {Stage.IMPLEMENTED, Stage.CLOSED} else stage
            table[route, stage, Event.REVISE_IMPLEMENTATION] = Rule(target, action="reopen" if stage == Stage.CLOSED else "update")
            if route == Route.QUICK and stage != Stage.CLOSED:
                table[route, stage, Event.EXPAND] = Rule(Stage.DRAFT, route=Route.FULL)
    return MappingProxyType(table)


TRANSITIONS = _rules()


class StateMachine:
    """Готовит новый spec и действие операции, не меняя ни одного входного AST.

    prepare не подтверждает фактическое закрытие: операция следующего слоя
    обязана проверить и сохранить main, архив и статус через один журнал.
    Для возврата проверяются spec и событие; причины возврата выбирает агент.
    """

    def __init__(self, validator: DocumentValidator, profile: Profile | None = None):
        self.validator = validator
        self.profile = profile if profile is not None else Profile()
        self.controls, self.control_diagnostics = process_controls(validator.catalog)
        if self.profile.guards and self.profile.catalog is not validator.catalog:
            self.control_diagnostics.append(Diagnostic("profile.catalog", "Compile the profile against this validator catalog", None))

    def required_materials(self, spec: DocumentInput, request: TransitionRequest) -> frozenset[str]:
        """Подсказать операции, что загрузить; допустимость решает prepare.

        Состав выводится из той же таблицы, поэтому адаптер не дублирует
        маршрут и не требует testrun при согласовании spec или возврате.
        """
        if self.control_diagnostics or not self.validator.validate(spec.tree).ok:
            return frozenset()
        root = spec.tree.parts[0]
        try:
            rule = TRANSITIONS.get((Route(symbol(root, self.controls["route"])), Stage(symbol(root, self.controls["stage"])), request.event))
        except ValueError:
            return frozenset()
        if rule is None or rule.check is None:
            return frozenset()
        names = {"main", "completed", "delta", "base"}
        if rule.check != "spec":
            names.add("plan")
        if rule.check in {"results", "close"}:
            names.add("testrun")
        for guard in self.profile.guards:
            if request.event.value in guard.before:
                for assertion in (*guard.when, *guard.count, *guard.equals, *guard.coverage):
                    if assertion.selector.format in {"plan", "testrun"}:
                        names.add(assertion.selector.format)
        return frozenset(names)

    def prepare(self, spec: DocumentInput, request: TransitionRequest, *,
                evidence: StageEvidence | None = None) -> TransitionResult:
        """Проверить событие текущих материалов и вернуть проект перехода.

        На прямом ходе evidence обязательны; confirmed=True нужен только
        этому переходу. Ошибка возвращает transition=None без частичного
        обновления Status/Route или метаданных базы.
        """
        if self.control_diagnostics:
            return TransitionResult(None, self.control_diagnostics)
        checked = self.validator.validate(spec.tree)
        if not checked.ok:
            return TransitionResult(None, checked.diagnostics)
        root = spec.tree.parts[0]

        def failure(code, message):
            return TransitionResult(None, [Diagnostic("process." + code, message, root.span)])

        kind = next(item.value.text for item in root.annotation.items if item.name.text == "type")
        if kind != "spec":
            return failure("spec_type", "A transition requires a spec document")
        try:
            route = Route(symbol(root, self.controls["route"]))
            before = Stage(symbol(root, self.controls["stage"]))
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
                return failure("evidence", "This forward transition requires stage materials and the exact base")
            checker = StageChecker(self.validator)
            view, batch = checker.check(spec, rule.check, evidence, required=self.required_materials(spec, request))
            if checker.diagnostics:
                return TransitionResult(None, checker.diagnostics)
            diagnostics = ProfileEvaluator().evaluate(self.profile, request.event.value, checker.rule_context)
            if diagnostics:
                return TransitionResult(None, diagnostics)
        after_route = rule.route or route
        values = {self.controls["stage"]: rule.target.value, self.controls["route"]: after_route.value}
        properties = [replace(prop, value=replace(prop.value, items=[
            SymbolSyntax(values[prop.name.text], prop.value.items[0].span)]))
            if prop.name.text in values else prop for prop in root.properties]
        updated = DocumentInput(spec.path, replace(spec.tree, parts=[replace(root, properties=properties)]), spec.origins)
        validated = self.validator.validate(updated.tree)
        if not validated.ok:
            return TransitionResult(None, validated.diagnostics)
        return TransitionResult(PreparedTransition(
            part_id(root), request, before, rule.target, after_route, updated, rule.action, view, batch))
