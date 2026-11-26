"""Скомпилированные правила над привязанными частями AST."""
from dataclasses import dataclass, field

from ..common import Diagnostic
from ..formats import Cardinality, PartSchema, PropertySchema, SchemaCatalog


@dataclass(frozen=True)
class Selector:
    key: str
    format: str
    part: PartSchema
    property: PropertySchema | None = None


@dataclass(frozen=True)
class Assertion:
    selector: Selector
    value: str | Cardinality


@dataclass(frozen=True)
class Guard:
    before: tuple[str, ...]
    when: tuple[Assertion, ...] = ()
    count: tuple[Assertion, ...] = ()
    equals: tuple[Assertion, ...] = ()
    coverage: tuple[Assertion, ...] = ()


@dataclass(frozen=True)
class Profile:
    guards: tuple[Guard, ...] = ()
    version: int = 1
    catalog: SchemaCatalog | None = field(default=None, repr=False, compare=False)


@dataclass
class ProfileResult:
    profile: Profile | None
    diagnostics: list[Diagnostic] = field(default_factory=list)

    @property
    def ok(self):
        return self.profile is not None and not self.diagnostics
