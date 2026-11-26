"""count/equals/coverage над единым контекстом AST текущей фичи."""
from dataclasses import dataclass

from ..models.common import Diagnostic
from ..models.formats import PartSchema, ReferenceListType
from ..models.workspace import Relation
from ..models.syntax import PartSyntax, StringSyntax, SymbolSyntax
from ..workspace.content import part_id


@dataclass(frozen=True)
class RulePart:
    format: str
    part: PartSyntax
    schema: PartSchema


@dataclass(frozen=True)
class RuleContext:
    parts: tuple[RulePart, ...]
    relations: tuple[Relation, ...]

    @classmethod
    def feature(cls, view, materials):
        material_paths = {doc.path for doc in materials if doc is not None}
        selected = []
        for root in view.roots:
            for node in root.walk():
                if node.document.path not in material_paths and node.change is None:
                    continue
                bindings = {id(binding.part): binding.schema for binding in node.document.validation.bindings}
                def own(part, root=True):
                    if not root and part_id(part) is not None:
                        return
                    selected.append(RulePart(node.format, part, bindings[id(part)]))
                    for child in part.children:
                        own(child, False)
                own(node.part)
        return cls(tuple(selected), view.relations)

    def select(self, selector):
        return [item for item in self.parts if item.format == selector.format and item.schema is selector.part]


def scalar(part, name):
    values = [atom for prop in part.properties if prop.name.text == name for atom in prop.value.items]
    return values[0].text if len(values) == 1 and isinstance(values[0], (StringSyntax, SymbolSyntax)) else None


class ProfileEvaluator:
    def evaluate(self, profile, event, context):
        diagnostics = []
        def failure(op, assertion, actual, span=None):
            diagnostics.append(Diagnostic('profile.' + op,
                f'{assertion.selector.key}: expected {assertion.value}, got {actual}', span))
        for guard in profile.guards:
            if event not in guard.before:
                continue
            applies = True
            for condition in guard.when:
                owners = context.select(condition.selector)
                if len(owners) > 1:
                    diagnostics.append(Diagnostic('profile.context', f'{condition.selector.key}: ambiguous current owner', None))
                    applies = False
                elif not owners or scalar(owners[0].part, condition.selector.property.name) != condition.value:
                    applies = False
            if not applies:
                continue
            for assertion in guard.count:
                actual = len(context.select(assertion.selector))
                if not assertion.value.allows(actual):
                    failure('count', assertion, actual)
            for assertion in guard.equals:
                for owner in context.select(assertion.selector):
                    actual = scalar(owner.part, assertion.selector.property.name)
                    if actual != assertion.value:
                        failure('equals', assertion, repr(actual), owner.part.span)
            for assertion in guard.coverage:
                selector = assertion.selector
                kind = selector.property.value_type
                reference = kind.reference if isinstance(kind, ReferenceListType) else kind
                sources = {id(item.part) for item in context.select(selector)}
                counts = {}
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
