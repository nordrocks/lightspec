"""Синтаксис: токены → дерево. Грамматика — как в skills/engine (его README,
«Грамматика»).

LL(1): правило выбирается по следующему токену, разбор — рекурсивный спуск, метод
на нетерминал. После ошибки токены до следующего заголовка пропускаются, в выводе —
все ошибки файла. Грамматика не меняется, меняется модель узлов (document.py):
тело по-прежнему { BLANK | LINE | PROP | fenced }, парсер глотает пустые строки
целиком, листья хранят текст строки.
"""

from __future__ import annotations

from .document import BodyLine, Document, Part, Prop
from .lexer import (BLANK, EOF, FENCE_CLOSE, FENCE_OPEN, H1, H2, H3, LINE, PROP,
                    Lexer, Problem, Token)

FILE = "file"
DELTA_FILE = "delta-file"


class Parser:
    """Текст файла → дерево по стартовому символу из «Путей».

    Лексер — в конструкторе (по умолчанию свой). Рекурсивный спуск держит
    позицию в self между методами правил; повторный вызов parse() разбирает
    новый текст с начала.
    """

    def __init__(self, lexer: Lexer | None = None) -> None:
        self._lexer = lexer or Lexer()

    def parse(self, text: str, start: str = FILE) -> Document:
        lines = text.splitlines()
        tokens, problems = self._lexer.lex(lines)
        self._tokens, self._problems, self._lines = tokens, problems, lines
        self._i = 0
        header, blocks = self._delta_file() if start == DELTA_FILE else self._file()
        problems.sort(key=lambda p: p.line)

        return Document(header, blocks, problems)

    @property
    def _peek(self) -> Token:
        return self._tokens[self._i]

    def _at(self, *kinds: str) -> bool:
        return self._peek.kind in kinds

    def _take(self) -> Token:
        token = self._tokens[self._i]
        self._i += 1

        return token

    def _fail(self, message: str) -> None:
        """Ошибка на текущем токене: он и токены до следующего заголовка пропускаются."""
        self._problems.append(Problem(self._peek.line, message))

        if not self._at(EOF):
            self._take()

        while not self._at(H1, H2, H3, EOF):
            self._take()

    # file = { BLANK } header { block } EOF
    def _file(self) -> tuple[Part | None, list[Part]]:
        if not self._blanks():
            return None, []

        header = None

        if self._at(H1):
            header = self._header()
        else:
            self._fail("нет шапки `#`")

        return header, self._blocks()

    # delta-file = { BLANK } ( header | block ) { block } EOF
    def _delta_file(self) -> tuple[Part | None, list[Part]]:
        if not self._blanks():
            return None, []

        header = None

        if self._at(H1):
            header = self._header()
        elif not self._at(H2):
            self._fail("файл начинается не с `#` или `##`")

        return header, self._blocks()

    def _blanks(self) -> bool:
        """{ BLANK } в начале файла. False — файл пуст."""
        while self._at(BLANK):
            self._take()

        if self._at(EOF):
            self._problems.append(Problem(self._peek.line, "файл пуст"))

            return False

        return True

    # { block } EOF
    def _blocks(self) -> list[Part]:
        blocks = []

        while not self._at(EOF):
            if self._at(H2):
                blocks.append(self._block())
            elif self._at(H1):
                self._fail("`#` — только первым заголовком файла")
            else:
                self._fail("раздел вне блока")

        return blocks

    # header = H1 props [ BLANK body ]
    def _header(self) -> Part:
        part = self._heading()
        self._props(part)
        self._tail(part)

        return part

    # block = H2 props [ BLANK body ] { section }
    def _block(self) -> Part:
        part = self._heading()
        self._props(part)
        self._tail(part)

        while self._at(H3):
            part.sections.append(self._section())

        return part

    # section = H3 props [ BLANK body ]
    def _section(self) -> Part:
        part = self._heading()
        self._props(part)
        self._tail(part)

        return part

    def _heading(self) -> Part:
        token = self._take()

        return Part(token.kind, token.value, token.line)

    # props = { PROP }
    def _props(self, part: Part) -> None:
        while self._at(PROP):
            t = self._take()
            part.props.append(Prop(t.value, t.extra, t.line))

    # [ BLANK body ]
    def _tail(self, part: Part) -> None:
        if self._at(BLANK):
            self._take()
            self._body(part)
        elif self._at(LINE, FENCE_OPEN):
            self._fail("под заголовком не свойство — отдели текст пустой строкой")

    # body = { BLANK | LINE | PROP | fenced }
    def _body(self, part: Part) -> None:
        while self._at(BLANK, LINE, PROP, FENCE_OPEN):
            if self._at(FENCE_OPEN):
                self._fenced(part)
            else:
                t = self._take()
                part.body.append(BodyLine(self._lines[t.line], t.line))

    # fenced = FENCE-OPEN { LINE } FENCE-CLOSE
    def _fenced(self, part: Part) -> None:
        opening = self._take()
        part.body.append(BodyLine(self._lines[opening.line], opening.line, True))

        while self._at(LINE):
            t = self._take()
            part.body.append(BodyLine(self._lines[t.line], t.line, True))

        if self._at(FENCE_CLOSE):
            t = self._take()
            part.body.append(BodyLine(self._lines[t.line], t.line, True))
        else:
            self._problems.append(Problem(opening.line, "fence не закрыт"))
