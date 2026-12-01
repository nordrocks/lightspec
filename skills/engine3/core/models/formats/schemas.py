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

    # Минимальное допустимое число экземпляров.
    minimum: int
    # Максимальное число экземпляров; None означает отсутствие верхней границы.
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

    # Формат-владелец enum либо встроенное пространство engine.
    owner: str
    # Локальное имя перечисления.
    name: str
    # Разрешённые символы, строки в кавычках сюда не входят.
    members: tuple[str, ...]
    # Диапазон исходного текста; None у узла без исходной записи.
    span: Span | None = None


@dataclass(frozen=True)
class ReferenceTarget:
    """Разрешённое ограничение цели: весь format либо часть format.Label.

    part=None обозначает корень документа. Здесь нет ID конкретного объекта.
    """

    # Формат допустимой цели.
    format: str
    # Метка адресуемой части; None выбирает корень документа.
    part: str | None = None
    # Диапазон исходного текста; None у узла без исходной записи.
    span: Span | None = None


@dataclass(frozen=True)
class ReferenceType:
    """Тип одиночной ссылки с альтернативными ограничениями цели."""

    # Альтернативные ограничения цели одной ссылки.
    targets: tuple[ReferenceTarget, ...]


@dataclass(frozen=True)
class ReferenceListType:
    """Тип непустой последовательности ссылок с общим ограничением целей."""

    # Общее ограничение целей для каждого элемента списка.
    reference: ReferenceType


ValueType: TypeAlias = TextType | EnumType | ReferenceType | ReferenceListType


BodyRule: TypeAlias = Literal["none", "optional", "required"]


@dataclass(frozen=True)
class When:
    """Условие с проверенным именем enum-свойства и его альтернативами.

    Для свойства контекст — своя часть, для части — непосредственный
    родитель. Конкретное значение берётся из проверяемого документа.
    """

    # Имя enum-свойства, которое управляет применимостью.
    property: str
    # Значения контролирующего свойства, при которых элемент применим.
    alternatives: tuple[str, ...]
    # Диапазон исходного текста; None у узла без исходной записи.
    span: Span | None = None
    # Позиция имени контролирующего свойства для диагностики.
    property_span: Span | None = None


@dataclass(frozen=True)
class PropertySchema:
    """Проверенное объявление одной строки свойства и её применимости."""

    # Имя строки свойства в документе.
    name: str
    # Разрешённый тип и форма её значения.
    value_type: ValueType
    # Кратность строк свойства, а не атомов внутри значения.
    count: Cardinality
    # Условие по свойству своей части; None означает безусловную применимость.
    when: When | None = None
    # Диапазон исходного текста; None у узла без исходной записи.
    span: Span | None = None
    description: str = ""


@dataclass(frozen=True)
class PartSchema:
    """Проверенное объявление части, общее для валидации и создания.

    title=None означает свободный заголовок <text>, иначе заголовок точный.
    label — имя роли в схеме, identifiable требует ID у экземпляров.
    Порядок properties и children задаёт порядок сборки новых данных;
    прочитанный AST сохраняет свой порядок. count применяется отдельно
    у каждого конкретного родителя, body — к своему телу без детей.
    """

    # Стабильное имя роли части внутри схемы.
    label: str
    # Точный заголовок; None означает шаблон всего заголовка <text>.
    title: str | None
    # Требуемый уровень заголовка Markdown.
    level: int
    # Должен ли экземпляр иметь собственный ID.
    identifiable: bool
    # Кратность этой части у одного конкретного родителя.
    count: Cardinality
    # Правило собственного тела: none, optional или required.
    body: BodyRule
    # Объявления свойств в порядке строк документа.
    properties: tuple[PropertySchema, ...] = ()
    # Объявления детей в порядке групп документа.
    children: tuple[PartSchema, ...] = ()
    # Условие по свойству непосредственного родителя.
    when: When | None = None
    # Диапазон исходного текста; None у узла без исходной записи.
    span: Span | None = None
    # Позиция заголовка объявления для ошибок сопоставления.
    title_span: Span | None = None
    # Разрешено ли пресету добавлять свойства этой части.
    extendable: bool = False
    description: str = ""

    def walk(self) -> Iterator[PartSchema]:
        """Обойти объявления в глубину, сначала сам узел, затем его детей."""
        yield self

        for child in self.children:
            yield from child.walk()


@dataclass(frozen=True)
class Schema:
    """Скомпилированный формат: имя, единственный корень и локальные enum."""

    # Имя формата из type корневой аннотации.
    name: str
    # Единственное проверенное объявление корня.
    root: PartSchema
    # Локальные перечисления по их именам.
    enums: dict[str, EnumType] = field(default_factory=dict)
    # Диапазон исходного текста; None у узла без исходной записи.
    span: Span | None = None


@dataclass(frozen=True)
class SchemaCatalog:
    """Набор совместно скомпилированных форматов по их именам type.

    Потребители получают его только при успехе SchemaCompiler: ссылки
    между объявлениями уже проверены, порядок загрузки значения не имеет.
    """

    # Совместно скомпилированные форматы по именам type.
    schemas: dict[str, Schema]


@dataclass
class CompileResult:
    """Весь проверенный каталог при успехе либо catalog=None с ошибками."""

    # Целый проверенный каталог либо None; частичные схемы не выдаются.
    catalog: SchemaCatalog | None
    # Ошибки в порядке обнаружения; пустой список при успехе.
    diagnostics: list[Diagnostic] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.catalog is not None and not self.diagnostics
