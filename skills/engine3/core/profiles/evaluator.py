"""count/equals/coverage над единым контекстом AST текущей фичи."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from ..models.common import Diagnostic, Span
from ..models.formats import Cardinality, PartSchema, ReferenceListType, ReferenceType
from ..models.profiles import Assertion, Profile, Selector
from ..models.syntax import PartSyntax, PropertySyntax, StringSyntax, SymbolSyntax
from ..models.workspace import DocumentInput, Relation, WorkspaceView
from ..workspace.content import part_id


@dataclass(frozen=True)
class RulePart:
    """Реальная часть AST (в том числе без ID) с её объявлением Registry."""

    format: str
    part: PartSyntax[PropertySyntax]
    schema: PartSchema


@dataclass(frozen=True)
class RuleContext:
    """parts — материалы и затронутые собственные части, relations — связи view.

    Узлы REMOVED сохраняют AST/схему и участвуют в правилах. Независимые
    потомки выбираются по собственной отметке, а не наследуют выбор родителя.
    """

    parts: tuple[RulePart, ...]
    relations: tuple[Relation, ...]

    @classmethod
    def feature(cls, view: WorkspaceView, materials: Iterable[DocumentInput]) -> RuleContext:
        """Выбрать материалы и собственные части объектов, затронутых delta.

        Обход прекращается на границе независимого потомка с ID: такой
        потомок выбирается по своей отметке изменения. Удалённые объекты
        сохраняют данные и тоже участвуют в проверках.
        """
        material_paths = {doc.path for doc in materials if doc is not None}
        selected = []
        bindings_by_document: dict[int, dict[int, PartSchema]] = {}

        for root in view.roots:
            for node in root.walk():
                if node.document.path not in material_paths and node.change is None:
                    continue

                key = id(node.document)
                if key not in bindings_by_document:
                    bindings_by_document[key] = {id(binding.part): binding.schema
                                                 for binding in node.document.validation.bindings}
                bindings = bindings_by_document[key]

                def own(part: PartSyntax[PropertySyntax], root: bool = True) -> None:
                    if not root and part_id(part) is not None:
                        return

                    selected.append(RulePart(node.format, part, bindings[id(part)]))

                    for child in part.children:
                        own(child, False)

                own(node.part)

        return cls(tuple(selected), view.relations)

    def select(self, selector: Selector) -> list[RulePart]:
        return [item for item in self.parts if item.format == selector.format and item.schema is selector.part]


def scalar(part: PartSyntax[PropertySyntax], name: str) -> str | None:
    values = [atom for prop in part.properties if prop.name.text == name for atom in prop.value.items]

    return values[0].text if len(values) == 1 and isinstance(values[0], (StringSyntax, SymbolSyntax)) else None


class ProfileEvaluator:
    """Выполняет проверки профиля над уже связанным состоянием фичи."""

    def evaluate(self, profile: Profile, event: str, context: RuleContext) -> list[Diagnostic]:
        """Применить подходящие правила события и вернуть все нарушения.

        when выбирает применимость. count считает части, equals сравнивает
        значения, coverage считает разные части-источники для каждой цели.
        Несколько ссылок одного владельца не увеличивают покрытие цели.
        """
        diagnostics = []

        def failure(
            op: str,
            assertion: Assertion,
            actual: object,
            span: Span | None = None,
        ) -> None:
            diagnostics.append(Diagnostic('profile.' + op,
                f'{assertion.selector.key}: expected {assertion.value}, got {actual}', span))

        for guard in profile.guards:
            if event not in guard.before:
                continue

            applies = True

            for condition in guard.when:
                assert condition.selector.property is not None  # Контракт компилятора профиля.
                owners = context.select(condition.selector)

                if len(owners) > 1:
                    diagnostics.append(Diagnostic('profile.context', f'{condition.selector.key}: ambiguous current owner', None))
                    applies = False
                elif not owners or scalar(owners[0].part, condition.selector.property.name) != condition.value:
                    applies = False

            if not applies:
                continue

            for assertion in guard.count:
                assert isinstance(assertion.value, Cardinality)
                actual = len(context.select(assertion.selector))

                if not assertion.value.allows(actual):
                    failure('count', assertion, actual)

            for assertion in guard.equals:
                assert assertion.selector.property is not None

                for owner in context.select(assertion.selector):
                    value = scalar(owner.part, assertion.selector.property.name)

                    if value != assertion.value:
                        failure('equals', assertion, repr(value), owner.part.span)

            for assertion in guard.coverage:
                assert isinstance(assertion.value, Cardinality)
                selector = assertion.selector
                assert selector.property is not None
                kind = selector.property.value_type
                reference = kind.reference if isinstance(kind, ReferenceListType) else kind
                assert isinstance(reference, ReferenceType)
                sources = {id(item.part) for item in context.select(selector)}
                counts: dict[str, set[int]] = {}

                for relation in context.relations:
                    if id(relation.owner) in sources and relation.property_key == selector.key:
                        counts.setdefault(relation.target.identifier, set()).add(id(relation.owner))

                for target in context.parts:
                    identifier = part_id(target.part)

                    if identifier is None:
                        continue

                    if not any(target.format == allowed.format and
                            (target.schema.label == allowed.part if allowed.part else target.part.level == 1)
                            for allowed in reference.targets):
                        continue

                    actual = len(counts.get(identifier, ()))

                    if not assertion.value.allows(actual):
                        failure('coverage', assertion, f'{actual} for {identifier}', target.part.span)

        return diagnostics
