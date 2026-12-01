"""Деревья документов и деклараций; скомпилированные схемы находятся в formats."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Generic, TypeAlias, TypeVar

from ..common.source import Source, Span
from .values import AnnotationSyntax, SymbolSyntax, ValueSyntax


@dataclass
class TextSyntax:
    """Текст заголовка или необработанный Markdown-фрагмент тела.

    У заголовка экранирование уже снято Lexer; в теле текст сохраняется
    буквально, включая исходные окончания строк.
    """

    # Текст заголовка либо буквальный Markdown-фрагмент тела.
    text: str
    # Диапазон исходного текста; None у узла без исходной записи.
    span: Span | None = None


@dataclass(frozen=True)
class CodeBlockSyntax:
    """Буквальный ограждённый блок кода, не разбираемый как структура.

    raw включает оба ограждения, content — только содержимое между ними,
    info — подпись открытия, например lightspec. content_span позволяет
    разобрать Registry в исходных координатах. closed=False остаётся
    в результате Lexer при ошибке; Parser такой блок в AST не публикует.
    Для редактирования заменяется весь неизменяемый фрагмент.
    """

    # Полная буквальная запись с открывающим и закрывающим ограждениями.
    raw: str
    # Подпись открытия блока, например lightspec или json.
    info: str
    # Символ ограждения: обратная кавычка либо тильда.
    marker: str
    # Число символов в открывающем ограждении.
    length: int
    # Только содержимое между ограждениями.
    content: str
    # Найдено ли закрытие; Parser не публикует незакрытый блок.
    closed: bool
    # Диапазон исходного текста; None у узла без исходной записи.
    span: Span | None = None
    # Диапазон содержимого в том же исходном тексте.
    content_span: Span | None = None
    # Диапазон строки открытия.
    opening_span: Span | None = None
    # Диапазон строки закрытия; None у незакрытого блока.
    closing_span: Span | None = None


@dataclass
class PropertySyntax:
    """Строка свойства экземпляра: имя, последовательность значений, аннотация."""

    # Имя свойства без двоеточия.
    name: SymbolSyntax
    # Атомы значения в исходном порядке.
    value: ValueSyntax
    # Необязательная аннотация строки свойства.
    annotation: AnnotationSyntax | None = None
    # Диапазон исходного текста; None у узла без исходной записи.
    span: Span | None = None


@dataclass
class QualifiedNameSyntax:
    """Имя типа или цели из одного/двух символов: kind, plan.Task."""

    # Одна или две части имени, например kind либо plan.Task.
    parts: list[SymbolSyntax]
    # Диапазон исходного текста; None у узла без исходной записи.
    span: Span | None = None

    @property
    def text(self) -> str:
        return ".".join(part.text for part in self.parts)


@dataclass
class NamedTypeSyntax:
    """Ссылка на имя типа: text, локальный enum или format.enum.

    Это ещё не разрешённый тип: известность имени проверяет SchemaCompiler.
    """

    # Ещё не разрешённое имя встроенного типа или enum.
    name: QualifiedNameSyntax
    # Диапазон исходного текста; None у узла без исходной записи.
    span: Span | None = None


@dataclass
class RefTypeSyntax:
    """Выражение ref(spec, contract.Element) с альтернативными типами целей."""

    # Имена альтернативных типов целей выражения ref(...).
    targets: list[QualifiedNameSyntax]
    # Диапазон исходного текста; None у узла без исходной записи.
    span: Span | None = None


@dataclass
class ListTypeSyntax:
    """Выражение list(ref(...)); другие вложенные типы грамматика не разрешает."""

    # Единственный допустимый вид элемента list: выражение ref(...).
    item: RefTypeSyntax
    # Диапазон исходного текста; None у узла без исходной записи.
    span: Span | None = None


TypeExpressionSyntax: TypeAlias = NamedTypeSyntax | RefTypeSyntax | ListTypeSyntax


@dataclass
class PropertyDeclarationSyntax:
    """Строка объявления свойства: вместо значения хранит выражение типа."""

    # Имя объявляемого свойства.
    name: SymbolSyntax
    # Синтаксическое выражение типа, ещё без проверки имён.
    type_expr: TypeExpressionSyntax
    # Параметры count/when, сохраняемые до компиляции.
    annotation: AnnotationSyntax | None = None
    # Диапазон исходного текста; None у узла без исходной записи.
    span: Span | None = None
    description: str = ""


@dataclass
class EnumDeclarationSyntax:
    """Именованный enum перед заголовками; члены по грамматике только SYMBOL.

    Повторные имена/члены сохраняются до семантической проверки.
    """

    # Локальное имя перечисления.
    name: SymbolSyntax
    # Члены в исходном порядке; повторы проверяет компилятор.
    members: list[SymbolSyntax]
    # Диапазон исходного текста; None у узла без исходной записи.
    span: Span | None = None


P = TypeVar("P")


@dataclass
class PartSyntax(Generic[P]):
    """Узел физического дерева заголовков с собственными данными и детьми.

    P — вид строки свойства: PropertySyntax для документа или
    PropertyDeclarationSyntax для декларации. Параметр распространяется
    на детей, поэтому отдельное почти одинаковое дерево схемы не требуется.
    body содержит только собственное тело; тела children в него не входят.
    Parser сохраняет уровень, даже если перед ### отсутствует ##.
    """

    # Физический уровень заголовка, даже при пропуске промежуточного уровня.
    level: int
    # Текст заголовка после снятия экранирования.
    title: TextSyntax
    # Аннотация заголовка; форма ещё не означает семантическую корректность.
    annotation: AnnotationSyntax | None = None
    # Собственные строки свойств в исходном порядке.
    properties: list[P] = field(default_factory=list)
    # Собственное тело; содержимое детей сюда не включается.
    body: list[TextSyntax | CodeBlockSyntax] = field(default_factory=list)
    # Физические дети заголовка с тем же видом свойств P.
    children: list[PartSyntax[P]] = field(default_factory=list)
    # Диапазон исходного текста; None у узла без исходной записи.
    span: Span | None = None


@dataclass
class DocumentSyntax:
    """Синтаксический документ, включая delta с несколькими корнями.

    Ограничение полного документа одним корнем уровня 1 вводит валидатор.
    source=None допустим для создания в памяти; тогда Serializer выбирает LF.
    """

    # Общий исходник; None у документа, созданного только в памяти.
    source: Source | None = None
    # Корни документа; у delta их может быть несколько.
    parts: list[PartSyntax[PropertySyntax]] = field(default_factory=list)
    # Диапазон исходного текста; None у узла без исходной записи.
    span: Span | None = None


@dataclass
class FormatSyntax:
    """AST декларации: {type=...}, именованные enum и дерево объявлений.

    Это вход SchemaCompiler, а не готовая схема: имена, условия и
    неоднозначность заголовков ещё могут содержать ошибки.
    """

    # Корневая аннотация декларации с именем type.
    header: AnnotationSyntax
    # Исходник Registry, если декларация прочитана из текста.
    source: Source | None = None
    # Объявления локальных перечислений перед заголовками.
    enums: list[EnumDeclarationSyntax] = field(default_factory=list)
    # Дерево объявлений частей и свойств, ещё до компиляции.
    parts: list[PartSyntax[PropertyDeclarationSyntax]] = field(default_factory=list)
    # Диапазон исходного текста; None у узла без исходной записи.
    span: Span | None = None


@dataclass
class ExtensionSyntax:
    """Объявления дополнительных свойств без шапки формата и дерева частей."""

    properties: list[PropertyDeclarationSyntax] = field(default_factory=list)
    source: Source | None = None
    span: Span | None = None
    description: str = ""
