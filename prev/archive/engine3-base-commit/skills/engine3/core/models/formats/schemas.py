"""Скомпилированные схемы и результат компиляции без зависимостей от сервисов."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterator, Literal, TypeAlias

from ..common.diagnostics import Diagnostic
from ..common.source import Span


@dataclass(frozen=True)
class Cardinality:
    """Проверенный count: минимальное/максимальное число строк или частей.

    maximum=None означает отсутствие верхней границы. Для свойств count
    считает строки свойства, а не атомы внутри ValueSyntax.
    """

    minimum: int
    maximum: int | None

    def allows(self, count: int) -> bool:
        return count >= self.minimum and (self.maximum is None or count <= self.maximum)

    def __str__(self) -> str:
        if self.minimum == self.maximum:
            return str(self.minimum)
        return f"{self.minimum}..{'*' if self.maximum is None else self.maximum}"


@dataclass(frozen=True)
class TextType:
    """Семантический тип: одна StringSyntax с непустым однострочным текстом."""

    pass


@dataclass(frozen=True)
class EnumType:
    """Разрешённый enum с владельцем-форматом и допустимыми символами.

    owner сохраняется при импорте через format.enum; строковая форма
    членов enum не принимается валидатором.
    """

    owner: str
    name: str
    members: tuple[str, ...]
    span: Span | None = None


@dataclass(frozen=True)
class ReferenceTarget:
    """Разрешённое ограничение цели: весь format либо часть format.Label.

    part=None обозначает корень документа. Здесь нет ID конкретного объекта.
    """

    format: str
    part: str | None = None
    span: Span | None = None


@dataclass(frozen=True)
class ReferenceType:
    """Тип одной ссылки; targets — альтернативные допустимые типы её цели."""

    targets: tuple[ReferenceTarget, ...]


@dataclass(frozen=True)
class ReferenceListType:
    """Тип непустой последовательности ссылок с общим ограничением целей."""

    reference: ReferenceType


ValueType: TypeAlias = TextType | EnumType | ReferenceType | ReferenceListType


BodyRule: TypeAlias = Literal["none", "optional", "required"]


@dataclass(frozen=True)
class When:
    """Условие с проверенным именем enum-свойства и его альтернативами.

    Для свойства контекст — своя часть, для части — непосредственный
    родитель. Конкретное значение берётся из проверяемого документа.
    """

    property: str
    alternatives: tuple[str, ...]
    span: Span | None = None
    property_span: Span | None = None


@dataclass(frozen=True)
class PropertySchema:
    """Проверенное объявление одной строки свойства и её применимости."""

    name: str
    value_type: ValueType
    count: Cardinality
    when: When | None = None
    span: Span | None = None


@dataclass(frozen=True)
class PartSchema:
    """Проверенное объявление части, общее для валидации и создания.

    title=None означает свободный заголовок <text>, иначе заголовок точный.
    label — имя роли в схеме, identifiable требует ID у экземпляров.
    Порядок properties и children задаёт порядок в документе. count
    применяется отдельно у каждого конкретного родителя, body — к своему телу.
    """

    label: str
    title: str | None  # None is the whole-title <text> template.
    level: int
    identifiable: bool
    count: Cardinality
    body: BodyRule
    properties: tuple[PropertySchema, ...] = ()
    children: tuple[PartSchema, ...] = ()
    when: When | None = None
    span: Span | None = None
    title_span: Span | None = None

    def walk(self) -> Iterator[PartSchema]:
        """Обойти объявления в глубину, сначала сам узел, затем его детей."""
        yield self
        for child in self.children:
            yield from child.walk()


@dataclass(frozen=True)
class Schema:
    """Скомпилированный формат: имя, единственный корень и локальные enum."""

    name: str
    root: PartSchema
    enums: dict[str, EnumType] = field(default_factory=dict)
    span: Span | None = None


@dataclass(frozen=True)
class SchemaCatalog:
    """Набор совместно скомпилированных форматов по их именам type.

    Потребители получают его только при успехе SchemaCompiler: ссылки
    между объявлениями уже проверены, порядок загрузки значения не имеет.
    """

    schemas: dict[str, Schema]


@dataclass
class CompileResult:
    """Весь проверенный каталог при успехе либо catalog=None с ошибками."""

    catalog: SchemaCatalog | None
    diagnostics: list[Diagnostic] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.catalog is not None and not self.diagnostics
