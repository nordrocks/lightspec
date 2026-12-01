"""Разбиение синтаксиса lightspec на токены с учётом контекста строк."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import re

from ..models.common import Diagnostic, Source, source_span, Span
from ..models.syntax import CodeBlockSyntax
from .strings import read_string, StringLiteralError


class LexMode(str, Enum):
    """Лексический контекст: экземпляр с телом либо декларация Registry.

    В DOCUMENT первая пустая строка завершает свойства до нового заголовка.
    В SCHEMA пустые строки разделяют объявления, не превращая их в тело.
    """

    DOCUMENT = "document"
    SCHEMA = "schema"


class TokenKind(str, Enum):
    """Терминалы грамматики и границы Markdown-структуры.

    ref/list/enum остаются SYMBOL: их роль определяет продукция Parser.
    ANNOTATION_OPEN отличается от отдельного { и означает, что Lexer
    уже проверил пробел перед завершающей аннотацией строки.
    """

    HEADING_MARK = "HEADING_MARK"
    TITLE_TEXT = "TITLE_TEXT"
    ANNOTATION_OPEN = "ANNOTATION_OPEN"
    BODY_TEXT = "BODY_TEXT"
    CODE_BLOCK = "CODE_BLOCK"
    COMMENT = "COMMENT"
    HWS = "HWS"
    BLANK_LINE = "BLANK_LINE"
    EOL = "EOL"
    EOF = "EOF"
    SYMBOL = "SYMBOL"
    STRING = "STRING"
    UINT = "UINT"
    REFERENCE_LABEL = "REFERENCE_LABEL"
    REFERENCE_TARGET = "REFERENCE_TARGET"
    LBRACE = "{"
    RBRACE = "}"
    LBRACKET = "["
    RBRACKET = "]"
    LPAREN = "("
    RPAREN = ")"
    EQUALS = "="
    COLON = ":"
    COMMA = ","
    DOT = "."
    RANGE = ".."
    STAR = "*"
    PIPE = "|"


@dataclass(frozen=True)
class Token:
    """Лексема с буквальным диапазоном и при необходимости декодированным value.

    Для STRING value не содержит кавычек/экранирования; для HEADING_MARK
    это уровень; для CODE_BLOCK — целый буквальный CodeBlockSyntax.
    """

    kind: TokenKind
    span: Span
    value: str | int | CodeBlockSyntax | None = None

    @property
    def raw(self) -> str:
        return self.span.text


@dataclass
class LexResult:
    """Поток с завершающим EOF и диагностикой при первой лексической ошибке.

    Накопленные токены сохраняются для анализа ошибки. В частности,
    незакрытый блок кода остаётся как CodeBlockSyntax(closed=False).
    """

    tokens: list[Token]
    diagnostics: list[Diagnostic] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.diagnostics


class _LexError(Exception):
    """Внутренний выход из сканирования; наружу передаётся Diagnostic."""

    def __init__(self, diagnostic: Diagnostic) -> None:
        self.diagnostic = diagnostic


_SYMBOL = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")
_PROPERTY = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*[ \t]*:")
_HEADING = re.compile(r"(#{1,6})( +|$)")
_FENCE = re.compile(r"(`{3,}|~{3,})(.*)")
_NEWLINE = re.compile(r"\r\n|\r|\n")
_PUNCTUATION = {kind.value: kind for kind in TokenKind if len(kind.value) == 1}


class Lexer:
    """Разбивает Source/Span на токены без доступа к схемам и файловой системе.

    Хранит только интерфейс: всё состояние одного вызова живёт в _Scanner.
    Один Lexer можно передавать в Parser и повторно использовать для
    документов и блоков Registry.
    """

    def scan(self, source: Source | Span, mode: LexMode = LexMode.DOCUMENT) -> LexResult:
        """Сканировать весь источник или фрагмент с абсолютными координатами.

        Например, scan(block.content_span, LexMode.SCHEMA) не создаёт
        отдельный Source и не теряет строки внешнего Markdown-файла.
        Лексические ошибки возвращаются в diagnostics, а не выбрасываются.
        """
        return _Scanner(source_span(source), LexMode(mode)).run()


class _Scanner:
    """Состояние одного прохода: диапазон, позиция тела и накопленные токены."""

    def __init__(self, extent: Span, mode: LexMode) -> None:
        # Границы текущего входа; все координаты остаются в общем Source.
        self.extent = extent
        self.source = extent.source
        self.text = self.source.text
        # Режим определяет, когда строка становится Markdown-телом.
        self.mode = mode
        # Токены текущего прохода, включая завершающий EOF.
        self.tokens: list[Token] = []
        # После пустой строки свойства больше не распознаются до нового заголовка.
        self.in_body = False

    def span(self, start: int, end: int) -> Span:
        return Span(self.source, start, end)

    def emit(
        self,
        kind: TokenKind,
        start: int,
        end: int,
        value: str | int | CodeBlockSyntax | None = None,
    ) -> None:
        self.tokens.append(Token(kind, self.span(start, end), value))

    def fail(self, code: str, message: str, start: int, end: int | None = None) -> None:
        end = min(self.extent.end, start + 1) if end is None else end

        raise _LexError(Diagnostic(code, message, self.span(start, end)))

    def line(self, start: int) -> tuple[int, int]:
        """Вернуть конец текста строки и начало следующей для LF/CRLF/CR."""
        match = _NEWLINE.search(self.text, start, self.extent.end)

        return (match.start(), match.end()) if match else (self.extent.end, self.extent.end)

    def run(self) -> LexResult:
        """Сначала различить заголовок/код/тело, затем сканировать служебные строки."""
        diagnostics: list[Diagnostic] = []
        position = self.extent.start

        try:
            while position < self.extent.end:
                end, next_line = self.line(position)
                line = self.text[position:end]
                fence = _FENCE.fullmatch(line)
                heading = _HEADING.match(line)

                if self.mode == LexMode.SCHEMA and line.lstrip().startswith("<!--"):
                    closing = self.text.find("-->", position, self.extent.end)
                    if closing < 0:
                        self.fail("lex.comment", "Unclosed Registry comment", position)
                    comment_end, after_comment = self.line(closing + 3)
                    if self.text[closing + 3:comment_end].strip():
                        self.fail("lex.comment", "A Registry comment occupies complete lines", position)
                    self.emit(TokenKind.COMMENT, position, after_comment)
                    position = after_comment
                    continue

                # Код поглощается целиком: # и Name: внутри не создают структуру.
                if fence:
                    position = self.code_block(position, end, next_line, fence)
                    continue

                if heading:
                    self.heading(position, end, heading)
                    self.emit(TokenKind.EOL, end, next_line)
                    self.in_body = False
                elif not line.strip(" \t"):
                    self.emit(TokenKind.BLANK_LINE, position, next_line)

                    if self.mode == LexMode.DOCUMENT:
                        self.in_body = True
                elif self.mode == LexMode.DOCUMENT and self.in_body:
                    # Например, Status: pending после пустой строки — Markdown,
                    # даже если выглядит как свойство. Обратного перехода нет.
                    self.emit(TokenKind.BODY_TEXT, position, next_line)
                elif line.startswith("{") or _PROPERTY.match(line):
                    self.inline(position, end, standalone_open=line.startswith("{"))
                    self.emit(TokenKind.EOL, end, next_line)
                else:
                    self.emit(TokenKind.BODY_TEXT, position, next_line)

                position = next_line
        except _LexError as error:
            diagnostics.append(error.diagnostic)

        # Виртуальный EOF существует и без физического перевода в конце файла.
        self.emit(TokenKind.EOF, self.extent.end, self.extent.end)

        return LexResult(self.tokens, diagnostics)

    def heading(self, start: int, end: int, match: re.Match[str]) -> None:
        """Выделить уровень, заголовок и необязательную завершающую аннотацию."""
        mark_end = start + len(match.group(1))
        title_start = start + match.end()
        self.emit(TokenKind.HEADING_MARK, start, mark_end, len(match.group(1)))

        if mark_end < title_start:
            self.emit(TokenKind.HWS, mark_end, title_start)

        annotation = None

        # Разделитель ищется до снятия экранирования: буквальная скобка
        # с экранированием не должна случайно открыть аннотацию.
        for position in range(title_start, end):
            if self.text[position] == "{" and self.text[position - 1] == " ":
                annotation = position
                break

        text_end = annotation if annotation is not None else end
        title_end = text_end

        while title_end > title_start and self.text[title_end - 1] in " \t":
            title_end -= 1

        if title_end == title_start:
            self.fail("lex.empty_title", "A heading needs a nonempty title", title_start, title_end)

        raw = self.text[title_start:title_end]
        title = re.sub(r"\\([{}\\])", r"\1", raw)
        self.emit(TokenKind.TITLE_TEXT, title_start, title_end, title)

        if title_end < text_end:
            self.emit(TokenKind.HWS, title_end, text_end)

        if annotation is not None:
            self.inline(annotation, end)

    def inline(self, start: int, end: int, standalone_open: bool = False) -> None:
        """Сканировать значения/аннотации; standalone_open разрешает шапку схемы."""
        position = start

        while position < end:
            char = self.text[position]

            if char in " \t":
                after = position + 1

                while after < end and self.text[after] in " \t":
                    after += 1

                self.emit(TokenKind.HWS, position, after)
            elif char == '"':
                try:
                    value, after = read_string(self.text, position, end)
                except StringLiteralError as error:
                    self.fail("lex.invalid_string", str(error), error.offset)

                self.emit(TokenKind.STRING, position, after, value)
            elif char == "[":
                after = self.reference(position, end)
            elif char == "{":
                after = position + 1

                if standalone_open and position == start:
                    self.emit(TokenKind.LBRACE, position, after)
                else:
                    previous = next((token for token in reversed(self.tokens)
                                     if token.kind != TokenKind.HWS), None)
                    gap = self.text[previous.span.end:position] if previous is not None else ""

                    if not gap or gap.strip(" "):
                        self.fail("lex.annotation_spacing", "Separate a trailing annotation with spaces", position)

                    # Сведения о допустимом зазоре становятся терминалом,
                    # поэтому Parser не проверяет исходный текст предикатом.
                    self.emit(TokenKind.ANNOTATION_OPEN, position, after)
            elif char.isascii() and char.isdigit():
                after = position + 1

                while after < end and self.text[after].isascii() and self.text[after].isdigit():
                    after += 1

                raw = self.text[position:after]

                if len(raw) > 1 and raw.startswith("0"):
                    self.fail("lex.invalid_uint", "Leading zeros are not allowed", position, after)

                try:
                    number = int(raw)
                except ValueError:
                    self.fail("lex.invalid_uint", "Integer exceeds this runtime's conversion limit", position, after)

                self.emit(TokenKind.UINT, position, after, number)
            elif match := _SYMBOL.match(self.text, position, end):
                after = match.end()
                self.emit(TokenKind.SYMBOL, position, after, match.group())
            elif self.text.startswith("..", position, end):
                after = position + 2
                self.emit(TokenKind.RANGE, position, after)
            elif char in _PUNCTUATION:
                after = position + 1
                self.emit(_PUNCTUATION[char], position, after)
            else:
                self.fail("lex.unexpected_character", f"Unexpected character {char!r}", position)

            position = after

    def reference(self, start: int, end: int) -> int:
        """Прочитать [подпись](ref:адрес) и вернуть позицию за ссылкой.

        Запятые внутри подписи не разделяют значения свойства; сама подпись
        и адрес получают отдельные токены/позиции. Правило 16-символьного ID
        здесь не применяется — это семантическая проверка.
        """
        self.emit(TokenKind.LBRACKET, start, start + 1)
        position = start + 1
        label_start = position
        decoded: list[str] = []

        while position < end and self.text[position] != "]":
            char = self.text[position]

            if char == "[":
                self.fail("lex.invalid_reference", "Escape '[' in a reference label", position)

            if char == "\\":
                if position + 1 >= end or self.text[position + 1] not in "[]\\":
                    self.fail("lex.invalid_reference", "Invalid reference label escape", position)

                position += 1
                char = self.text[position]

            decoded.append(char)
            position += 1

        if position == end:
            self.fail("lex.unterminated_reference", "Missing reference label closing bracket", start)

        if not decoded:
            self.fail("lex.empty_reference_label", "A reference label cannot be empty", label_start)

        self.emit(TokenKind.REFERENCE_LABEL, label_start, position, "".join(decoded))
        self.emit(TokenKind.RBRACKET, position, position + 1)

        if not self.text.startswith("(ref:", position + 1, end):
            self.fail("lex.invalid_reference", "Expected '(ref:' immediately after the label", position + 1)

        self.emit(TokenKind.LPAREN, position + 1, position + 2)
        self.emit(TokenKind.SYMBOL, position + 2, position + 5, "ref")
        self.emit(TokenKind.COLON, position + 5, position + 6)
        target_start = position + 6
        position = target_start

        while position < end and self.text[position] != ")":
            char = self.text[position]

            if char.isspace() or ord(char) < 32 or ord(char) == 127 or char in '([]{}"\'\\':
                self.fail("lex.invalid_reference", "Invalid character in a reference address", position)

            position += 1

        if position == end:
            self.fail("lex.unterminated_reference", "Missing reference address closing parenthesis", start)

        if position == target_start:
            self.fail("lex.empty_reference_target", "A reference target cannot be empty", position)

        self.emit(TokenKind.REFERENCE_TARGET, target_start, position, self.text[target_start:position])
        self.emit(TokenKind.RPAREN, position, position + 1)

        return position + 1

    def code_block(self, start: int, end: int, next_line: int, match: re.Match[str]) -> int:
        """Поглотить блок до ограждения того же вида и не меньшей длины.

        Ограждения распознаются только с первой колонки. Например,
        тильды не закроют блок на обратных кавычках, а короткое ограждение
        останется содержимым. При EOF сохраняется фрагмент и ошибка открытия.
        """
        marker = match.group(1)[0]
        length = len(match.group(1))
        info = match.group(2).strip(" \t")

        if marker == "`" and "`" in info:
            self.fail("lex.invalid_code_info", "Backtick fence info cannot contain backticks", start, end)

        content_start = next_line
        position = next_line

        while position < self.extent.end:
            line_end, after = self.line(position)
            line = self.text[position:line_end]
            close = re.fullmatch(re.escape(marker) + r"{" + str(length) + r",}[ \t]*", line)

            if close:
                block = CodeBlockSyntax(
                    self.text[start:after], info, marker, length,
                    self.text[content_start:position], True,
                    self.span(start, after), self.span(content_start, position),
                    self.span(start, next_line), self.span(position, after),
                )
                self.emit(TokenKind.CODE_BLOCK, start, after, block)

                return after

            position = after

        block = CodeBlockSyntax(
            self.text[start:self.extent.end], info, marker, length,
            self.text[content_start:self.extent.end], False,
            self.span(start, self.extent.end), self.span(content_start, self.extent.end),
            self.span(start, next_line), None,
        )
        self.emit(TokenKind.CODE_BLOCK, start, self.extent.end, block)
        self.fail("lex.unclosed_code_block", "Code block is not closed", start, end)

        return self.extent.end
