"""Document and declaration grammars sharing one injected Lexer."""

from __future__ import annotations

from ..models.common import Diagnostic, Source, Span, source_span
from ..models.syntax import (
    AnnotationItemSyntax, AnnotationSyntax, CodeBlockSyntax, ConditionSyntax, CountSyntax,
    DocumentSyntax, EnumDeclarationSyntax, FormatSyntax, ListTypeSyntax, NamedTypeSyntax,
    ParseResult, PartSyntax, PropertyDeclarationSyntax, PropertySyntax, QualifiedNameSyntax,
    ReferenceSyntax, RefTypeSyntax, StringSyntax, SymbolSyntax, TextSyntax, ValueSyntax,
)
from .lexer import Lexer, LexMode, Token, TokenKind as K


class _ParseError(Exception):
    """Прерывает текущий разбор с одной позиционной диагностикой."""

    def __init__(self, diagnostic: Diagnostic):
        self.diagnostic = diagnostic


class Parser:
    """Рекурсивный спуск по двум точкам входа LL(1) поверх переданного Lexer.

    Пример: Parser(Lexer()).parse_document(Source("x.md", "# Заголовок"))
    возвращает ParseResult[DocumentSyntax]. parse_schema разбирает другую
    стартовую продукцию тем же лексером. Схемы, типы и ID здесь не проверяются.
    Состояние разбора изолировано в _Reader, сервис можно переиспользовать.
    """

    def __init__(self, lexer: Lexer):
        self.lexer = lexer

    def parse_document(self, source: Source | Span) -> ParseResult[DocumentSyntax]:
        """Построить физическое дерево документа либо delta без выдуманных предков.

        При лексической/синтаксической ошибке tree=None; восстановления после
        ошибки нет. Несколько корней и пропущенные уровни допустимы на этой фазе.
        """
        extent = source_span(source)
        scanned = self.lexer.scan(extent, LexMode.DOCUMENT)
        if not scanned.ok:
            return ParseResult(None, scanned.diagnostics)
        reader = _Reader(scanned.tokens, extent)
        try:
            parts = reader.parts(schema=False)
            return ParseResult(DocumentSyntax(extent.source, parts, extent))
        except _ParseError as error:
            return ParseResult(None, [error.diagnostic])

    def parse_schema(self, source: Source | Span) -> ParseResult[FormatSyntax]:
        """Прочитать шапку {type=...}, объявления enum и дерево деклараций.

        Обычно source — content_span lightspec-блока Registry. Например,
        строка в enum(a, "b") отвергается уже грамматикой, неизвестный
        именованный тип свойства остаётся для SchemaCompiler.
        """
        extent = source_span(source)
        scanned = self.lexer.scan(extent, LexMode.SCHEMA)
        if not scanned.ok:
            return ParseResult(None, scanned.diagnostics)
        reader = _Reader(scanned.tokens, extent)
        try:
            reader.blanks()
            header = reader.annotation()
            reader.take(K.EOL)
            reader.blanks()
            enums = []
            while reader.kind == K.SYMBOL:
                enums.append(reader.enum_declaration())
                reader.blanks()
            parts = reader.parts(schema=True)
            return ParseResult(FormatSyntax(header, extent.source, enums, parts, extent))
        except _ParseError as error:
            return ParseResult(None, [error.diagnostic])


class _Reader:
    """Курсор одного разбора с одним токеном просмотра и методами продукций.

    current пропускает HWS. Порядок и повторы узлов сохраняются; превращение
    списка в словарь здесь скрыло бы ошибки повторных имён на следующей фазе.
    """

    def __init__(self, tokens: list[Token], extent: Span):
        self.tokens = tokens
        self.extent = extent
        self.index = 0
        self.last = tokens[0]

    def skip_hws(self) -> None:
        while self.tokens[self.index].kind == K.HWS:
            self.index += 1

    @property
    def current(self) -> Token:
        self.skip_hws()
        return self.tokens[self.index]

    @property
    def kind(self) -> K:
        return self.current.kind

    def fail(self, message: str, token: Token | None = None, code="parse.expected_token") -> None:
        token = self.current if token is None else token
        raise _ParseError(Diagnostic(code, message, token.span))

    def take(self, kind: K, spelling: str | None = None) -> Token:
        """Потребить ожидаемый терминал, при необходимости уточнив значение SYMBOL."""
        token = self.current
        if token.kind != kind or (spelling is not None and token.value != spelling):
            self.fail(f"Expected {spelling or kind.value}, found {token.kind.value}", token)
        self.index += 1
        self.last = token
        return token

    def span(self, start: int, end: int | None = None) -> Span:
        return Span(self.extent.source, start, self.last.span.end if end is None else end)

    def symbol(self) -> SymbolSyntax:
        token = self.take(K.SYMBOL)
        return SymbolSyntax(str(token.value), token.span)

    def string(self) -> StringSyntax:
        token = self.take(K.STRING)
        return StringSyntax(str(token.value), token.span)

    def blanks(self) -> None:
        while self.kind == K.BLANK_LINE:
            self.take(K.BLANK_LINE)

    def annotation(self, opening: K = K.LBRACE) -> AnnotationSyntax:
        """Разобрать непустой {...}; без '=' элемент становится флагом."""
        start = self.take(opening).span.start
        items = []
        while True:
            name = self.symbol()
            value = None
            if self.kind == K.EQUALS:
                self.take(K.EQUALS)
                value = self.annotation_value()
            items.append(AnnotationItemSyntax(name, value, self.span(name.span.start)))
            if self.kind != K.COMMA:
                break
            self.take(K.COMMA)
        self.take(K.RBRACE)
        return AnnotationSyntax(items, self.span(start))

    def annotation_value(self):
        """Выбрать форму по токену, не по имени параметра.

        foo=0..1 даёт CountSyntax, foo=Type:a|b — ConditionSyntax.
        Неизвестное foo и неподходящая форма известного ключа — семантика.
        """
        if self.kind == K.STRING:
            return self.string()
        if self.kind == K.UINT:
            minimum = self.take(K.UINT)
            maximum = minimum
            if self.kind == K.RANGE:
                self.take(K.RANGE)
                maximum = self.take(K.STAR if self.kind == K.STAR else K.UINT)
            return CountSyntax(
                int(minimum.value), None if maximum.kind == K.STAR else int(maximum.value),
                self.span(minimum.span.start), minimum.span, maximum.span,
            )
        name = self.symbol()
        if self.kind != K.COLON:
            return name
        self.take(K.COLON)
        alternatives = [self.symbol()]
        while self.kind == K.PIPE:
            self.take(K.PIPE)
            alternatives.append(self.symbol())
        return ConditionSyntax(name, alternatives, self.span(name.span.start))

    def reference(self) -> ReferenceSyntax:
        start = self.take(K.LBRACKET).span.start
        label = self.take(K.REFERENCE_LABEL)
        self.take(K.RBRACKET)
        self.take(K.LPAREN)
        self.take(K.SYMBOL, "ref")
        self.take(K.COLON)
        target = self.take(K.REFERENCE_TARGET)
        self.take(K.RPAREN)
        return ReferenceSyntax(str(label.value), str(target.value), self.span(start), label.span, target.span)

    def value(self) -> ValueSyntax:
        """Прочитать хотя бы один атом, затем остальные через запятую, без []."""
        start = self.current.span.start
        items = [self.atom()]
        while self.kind == K.COMMA:
            self.take(K.COMMA)
            items.append(self.atom())
        return ValueSyntax(items, self.span(start))

    def atom(self):
        if self.kind == K.STRING:
            return self.string()
        if self.kind == K.SYMBOL:
            return self.symbol()
        if self.kind == K.LBRACKET:
            return self.reference()
        self.fail("Expected a string, symbol or reference")

    def optional_annotation(self) -> AnnotationSyntax | None:
        if self.kind != K.ANNOTATION_OPEN:
            return None
        return self.annotation(K.ANNOTATION_OPEN)

    def property(self, schema: bool):
        """Общая строка Name: ...; режим выбирает значение или выражение типа."""
        name = self.symbol()
        self.take(K.COLON)
        value = self.type_expr() if schema else self.value()
        annotation = self.optional_annotation()
        self.take(K.EOL)
        if schema:
            return PropertyDeclarationSyntax(name, value, annotation, self.span(name.span.start))
        return PropertySyntax(name, value, annotation, self.span(name.span.start))

    def qualified_name(self, first: SymbolSyntax | None = None) -> QualifiedNameSyntax:
        """Прочитать name либо format.name, иногда с уже потреблённым первым именем."""
        first = self.symbol() if first is None else first
        parts = [first]
        if self.kind == K.DOT:
            self.take(K.DOT)
            parts.append(self.symbol())
        return QualifiedNameSyntax(parts, self.span(first.span.start))

    def type_expr(self):
        """Выбрать именованный тип, ref(...) или list(ref(...)).

        ref/list распознаются по значению SYMBOL только в этой продукции;
        новых глобальных ключевых токенов Lexer для них не вводит.
        """
        first = self.symbol()
        if first.text == "ref":
            return self.ref_type(first)
        if first.text == "list":
            self.take(K.LPAREN)
            token = self.take(K.SYMBOL, "ref")
            item = self.ref_type(SymbolSyntax(str(token.value), token.span))
            self.take(K.RPAREN)
            return ListTypeSyntax(item, self.span(first.span.start))
        name = self.qualified_name(first)
        return NamedTypeSyntax(name, name.span)

    def ref_type(self, first: SymbolSyntax) -> RefTypeSyntax:
        self.take(K.LPAREN)
        targets = [self.qualified_name()]
        while self.kind == K.COMMA:
            self.take(K.COMMA)
            targets.append(self.qualified_name())
        self.take(K.RPAREN)
        return RefTypeSyntax(targets, self.span(first.span.start))

    def enum_declaration(self) -> EnumDeclarationSyntax:
        """Разобрать name: enum(a, b); строковые и пустые члены грамматически запрещены."""
        name = self.symbol()
        self.take(K.COLON)
        self.take(K.SYMBOL, "enum")
        self.take(K.LPAREN)
        members = [self.symbol()]
        while self.kind == K.COMMA:
            self.take(K.COMMA)
            members.append(self.symbol())
        self.take(K.RPAREN)
        self.take(K.EOL)
        return EnumDeclarationSyntax(name, members, self.span(name.span.start))

    def part(self, schema: bool) -> PartSyntax:
        """Разобрать заголовок, примыкающие свойства и собственное тело без детей.

        Первая пустая строка отделяет тело. Markdown объединяется в текстовые
        фрагменты между буквальными блоками кода, без внутреннего Markdown-AST.
        Связи родитель/ребёнок строит parts после разбора очередного узла.
        """
        mark = self.take(K.HEADING_MARK)
        title = self.take(K.TITLE_TEXT)
        annotation = self.optional_annotation()
        self.take(K.EOL)
        part = PartSyntax(int(mark.value), TextSyntax(str(title.value), title.span), annotation)
        while self.kind == K.SYMBOL:
            part.properties.append(self.property(schema))
        if schema:
            self.blanks()
        elif self.kind == K.BLANK_LINE:
            self.take(K.BLANK_LINE)  # Structural separator, not part of the own body.
            pieces: list[str] = []
            text_start = None
            text_end = None
            while self.kind in (K.BODY_TEXT, K.BLANK_LINE, K.CODE_BLOCK):
                token = self.take(self.kind)
                if token.kind == K.CODE_BLOCK:
                    if pieces:
                        part.body.append(TextSyntax("".join(pieces), self.span(text_start, text_end)))
                        pieces = []
                        text_start = None
                    part.body.append(token.value)
                else:
                    if text_start is None:
                        text_start = token.span.start
                    text_end = token.span.end
                    pieces.append(token.raw)
            if pieces:
                part.body.append(TextSyntax("".join(pieces), self.span(text_start, text_end)))
        if self.kind not in (K.HEADING_MARK, K.EOF):
            self.fail("Expected the next heading or end of input; separate own body with a blank line",
                      code="parse.part_boundary")
        part.span = self.span(mark.span.start)
        return part

    def parts(self, schema: bool) -> list[PartSyntax]:
        """Собрать заголовки стеком: родитель — ближайший меньший уровень.

        Например, # A → ### B связывается напрямую с сохранением уровня 3.
        Это нужно delta с пропущенным контекстом; полный документ и схему
        позднее проверят на непрерывность уровней.
        """
        self.blanks()
        if self.kind == K.EOF:
            self.fail("At least one part is required", code="parse.empty_structure")
        roots: list[PartSyntax] = []
        stack: list[PartSyntax] = []
        while self.kind != K.EOF:
            part = self.part(schema)
            while stack and stack[-1].level >= part.level:
                stack.pop()
            if stack:
                stack[-1].children.append(part)
            else:
                roots.append(part)
            for ancestor in stack:
                # Диапазон части включает потомков; поле body — только своё тело.
                ancestor.span = self.span(ancestor.span.start, part.span.end)
            stack.append(part)
        return roots
