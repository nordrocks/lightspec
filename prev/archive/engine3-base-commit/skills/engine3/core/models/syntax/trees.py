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

    text: str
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

    raw: str
    info: str
    marker: str
    length: int
    content: str
    closed: bool
    span: Span | None = None
    content_span: Span | None = None
    opening_span: Span | None = None
    closing_span: Span | None = None


@dataclass
class PropertySyntax:
    """Строка свойства экземпляра: имя, последовательность значений, аннотация."""

    name: SymbolSyntax
    value: ValueSyntax
    annotation: AnnotationSyntax | None = None
    span: Span | None = None


@dataclass
class QualifiedNameSyntax:
    """Имя типа или цели из одного/двух символов: kind, plan.Task."""

    parts: list[SymbolSyntax]
    span: Span | None = None

    @property
    def text(self) -> str:
        return ".".join(part.text for part in self.parts)


@dataclass
class NamedTypeSyntax:
    """Ссылка на имя типа: text, локальный enum или format.enum.

    Это ещё не разрешённый тип: известность имени проверяет SchemaCompiler.
    """

    name: QualifiedNameSyntax
    span: Span | None = None


@dataclass
class RefTypeSyntax:
    """Выражение ref(spec, contract.Element) с альтернативными типами целей."""

    targets: list[QualifiedNameSyntax]
    span: Span | None = None


@dataclass
class ListTypeSyntax:
    """Выражение list(ref(...)); другие вложенные типы грамматика не разрешает."""

    item: RefTypeSyntax
    span: Span | None = None


TypeExpressionSyntax: TypeAlias = NamedTypeSyntax | RefTypeSyntax | ListTypeSyntax


@dataclass
class PropertyDeclarationSyntax:
    """Строка объявления свойства: вместо значения хранит выражение типа."""

    name: SymbolSyntax
    type_expr: TypeExpressionSyntax
    annotation: AnnotationSyntax | None = None
    span: Span | None = None


@dataclass
class EnumDeclarationSyntax:
    """Именованный enum перед заголовками; члены по грамматике только SYMBOL.

    Повторные имена/члены сохраняются до семантической проверки.
    """

    name: SymbolSyntax
    members: list[SymbolSyntax]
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

    level: int
    title: TextSyntax
    annotation: AnnotationSyntax | None = None
    properties: list[P] = field(default_factory=list)
    body: list[TextSyntax | CodeBlockSyntax] = field(default_factory=list)
    children: list[PartSyntax[P]] = field(default_factory=list)
    span: Span | None = None


@dataclass
class DocumentSyntax:
    """Синтаксический документ, включая delta с несколькими корнями.

    Ограничение полного документа одним корнем уровня 1 вводит валидатор.
    source=None допустим для создания в памяти; тогда Serializer выбирает LF.
    """

    source: Source | None = None
    parts: list[PartSyntax[PropertySyntax]] = field(default_factory=list)
    span: Span | None = None


@dataclass
class FormatSyntax:
    """AST декларации: {type=...}, именованные enum и дерево объявлений.

    Это вход SchemaCompiler, а не готовая схема: имена, условия и
    неоднозначность заголовков ещё могут содержать ошибки.
    """

    header: AnnotationSyntax
    source: Source | None = None
    enums: list[EnumDeclarationSyntax] = field(default_factory=list)
    parts: list[PartSyntax[PropertyDeclarationSyntax]] = field(default_factory=list)
    span: Span | None = None
