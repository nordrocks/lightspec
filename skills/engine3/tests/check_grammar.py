"""Множества FIRST/FOLLOW, таблицы LL(1) и независимая проверка грамматики.

При работе движка этот инструмент не импортируется. BNF служит данными;
результаты написанного вручную Parser сравниваются с табличным распознавателем."""

from __future__ import annotations

import argparse
import ast
from dataclasses import dataclass
import json
from pathlib import Path
import re

from skills.engine3.core.syntax.lexer import Token, TokenKind


EPSILON = "ε"
END = "$"
GRAMMAR_PATH = Path(__file__).resolve().parents[1] / "grammar" / "lightspec.bnf"
REPORT_PATH = GRAMMAR_PATH.with_name("ll1-report.json")
_ITEM = re.compile(r"'(?:\\.|[^'\\])*'|[A-Za-z_][A-Za-z0-9_]*|\|")


@dataclass(frozen=True)
class Production:
    """Нумерованное правило lhs → rhs; пустой rhs обозначает epsilon."""

    number: int
    lhs: str
    rhs: tuple[str, ...]


@dataclass
class Grammar:
    """Прочитанная BNF: стартовые символы, правила и алфавиты грамматики."""

    starts: tuple[str, ...]
    productions: list[Production]
    nonterminals: set[str]
    terminals: set[str]

    @classmethod
    def read(cls, text: str) -> Grammar:
        """Прочитать компактную BNF и проверить определённость её символов.

        Например, A ::= 'x' A | epsilon создаёт два Production.
        Терминалы заключаются в кавычки, нетерминалы записываются именами.
        """
        starts: list[str] = []
        productions: list[Production] = []
        references: set[str] = set()
        terminals: set[str] = set()

        for line_number, raw in enumerate(text.splitlines(), 1):
            line = raw.strip()

            if not line or line.startswith("#"):
                continue

            if line.startswith("%start "):
                starts.extend(line.split()[1:])
                continue

            if "::=" not in line:
                raise ValueError(f"Line {line_number}: expected ::=")

            lhs, rhs_text = (item.strip() for item in line.split("::=", 1))

            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", lhs):
                raise ValueError(f"Line {line_number}: invalid nonterminal")

            alternatives: list[list[str]] = [[]]
            position = 0

            for match in _ITEM.finditer(rhs_text):
                if rhs_text[position:match.start()].strip():
                    raise ValueError(f"Line {line_number}: invalid grammar text")

                item = match.group()

                if item == "|":
                    alternatives.append([])
                elif item == "epsilon":
                    alternatives[-1].append(EPSILON)
                elif item.startswith("'"):
                    terminal = ast.literal_eval(item)

                    if not terminal or terminal in (END, EPSILON):
                        raise ValueError(f"Line {line_number}: reserved or empty terminal")

                    terminals.add(terminal)
                    alternatives[-1].append(terminal)
                else:
                    references.add(item)
                    alternatives[-1].append(item)

                position = match.end()

            if rhs_text[position:].strip():
                raise ValueError(f"Line {line_number}: invalid grammar tail")

            for rhs in alternatives:
                if not rhs or (EPSILON in rhs and rhs != [EPSILON]):
                    raise ValueError(f"Line {line_number}: use epsilon for an empty alternative")

                productions.append(Production(len(productions) + 1, lhs,
                                              () if rhs == [EPSILON] else tuple(rhs)))

        nonterminals = {production.lhs for production in productions}

        if not starts or any(start not in nonterminals for start in starts):
            raise ValueError("Missing or undefined start symbol")

        if references - nonterminals:
            raise ValueError(f"Undefined nonterminals: {sorted(references - nonterminals)}")

        if nonterminals & terminals:
            raise ValueError("Terminal and nonterminal names must be distinct")

        return cls(tuple(starts), productions, nonterminals, terminals)

    def reachable(self, start: str) -> set[str]:
        """Найти нетерминалы выбранной точки входа до неподвижной точки."""
        reached = {start}

        while True:
            updated = reached | {symbol for production in self.productions if production.lhs in reached
                                 for symbol in production.rhs if symbol in self.nonterminals}

            if updated == reached:
                return reached

            reached = updated


@dataclass
class Analysis:
    """Результат анализа одной точки входа: FIRST/FOLLOW/SELECT и LL(1)-таблица.

    В ячейке table сохраняются все подходящие правила: несколько номеров
    означают конфликт, а не молчаливый выбор первого. Дополнительно
    фиксируются левая рекурсия и непродуктивные нетерминалы.
    """

    start: str
    productions: list[Production]
    first: dict[str, set[str]]
    follow: dict[str, set[str]]
    select: dict[int, set[str]]
    table: dict[tuple[str, str], list[int]]
    left_recursive: set[str]
    nonproductive: set[str]

    @property
    def conflicts(self) -> dict[tuple[str, str], list[int]]:
        return {cell: choices for cell, choices in self.table.items() if len(choices) > 1}

    @property
    def ok(self) -> bool:
        return not (self.conflicts or self.left_recursive or self.nonproductive)


def sequence_first(sequence: tuple[str, ...], first: dict[str, set[str]]) -> set[str]:
    """Вычислить FIRST цепочки, проходя через все nullable-символы в её начале."""
    result: set[str] = set()

    for symbol in sequence:
        result.update(first[symbol] - {EPSILON})

        if EPSILON not in first[symbol]:
            return result

    result.add(EPSILON)

    return result


def analyze(grammar: Grammar, start: str) -> Analysis:
    """Построить множества и таблицу для достижимой части выбранной грамматики.

    FIRST и FOLLOW вычисляются итерациями до неподвижной точки. SELECT
    включает FOLLOW левой части, если правая часть может быть пустой.
    """
    if start not in grammar.nonterminals:
        raise ValueError(f"Unknown start symbol {start}")

    reachable = grammar.reachable(start)
    productions = [production for production in grammar.productions if production.lhs in reachable]
    first = {symbol: {symbol} for symbol in grammar.terminals}
    first.update({symbol: set() for symbol in reachable})

    while True:
        changed = False

        for production in productions:
            before = len(first[production.lhs])
            first[production.lhs].update(sequence_first(production.rhs, first))
            changed |= before != len(first[production.lhs])

        if not changed:
            break

    follow = {symbol: set() for symbol in reachable}
    follow[start].add(END)

    while True:
        changed = False

        for production in productions:
            for index, symbol in enumerate(production.rhs):
                if symbol not in reachable:
                    continue

                suffix_first = sequence_first(production.rhs[index + 1:], first)
                before = len(follow[symbol])
                follow[symbol].update(suffix_first - {EPSILON})

                if EPSILON in suffix_first:
                    follow[symbol].update(follow[production.lhs])

                changed |= before != len(follow[symbol])

        if not changed:
            break

    select: dict[int, set[str]] = {}
    table: dict[tuple[str, str], list[int]] = {}

    for production in productions:
        tokens = sequence_first(production.rhs, first)
        select[production.number] = tokens - {EPSILON}

        if EPSILON in tokens:
            select[production.number].update(follow[production.lhs])

        for terminal in select[production.number]:
            table.setdefault((production.lhs, terminal), []).append(production.number)

    leading = {symbol: set() for symbol in reachable}

    for production in productions:
        for symbol in production.rhs:
            if symbol not in reachable:
                break

            leading[production.lhs].add(symbol)

            if EPSILON not in first[symbol]:
                break

    left_recursive = set()

    for symbol in reachable:
        pending = list(leading[symbol])
        seen = set()

        while pending:
            current = pending.pop()

            if current == symbol:
                left_recursive.add(symbol)
                break

            if current not in seen:
                seen.add(current)
                pending.extend(leading[current])

    productive: set[str] = set()

    while True:
        updated = productive | {production.lhs for production in productions
                                if all(symbol in grammar.terminals or symbol in productive
                                       for symbol in production.rhs)}

        if updated == productive:
            break

        productive = updated

    return Analysis(start, productions, first, follow, select, table,
                    left_recursive, reachable - productive)


def token_terminals(tokens: list[Token]) -> list[str]:
    """Уточнить контекстные ключевые слова, сохранив общий токен SYMBOL движка."""
    keywords = {"ref": "KW_REF", "list": "KW_LIST", "enum": "KW_ENUM"}

    return [keywords.get(token.value, "SYMBOL") if token.kind == TokenKind.SYMBOL else token.kind.value
            for token in tokens if token.kind != TokenKind.HWS]


def accepts(analysis: Analysis, terminals: list[str]) -> bool:
    """Независимо распознать поток LL(1)-таблицей, без вызова ручного Parser.

    Совпадение с Parser на общем корпусе помогает обнаружить расхождения
    реализации и BNF. Распознаватель не строит AST и не выполняет семантику.
    """
    if not analysis.ok:
        raise ValueError("Cannot recognize with a conflicting or invalid LL(1) table")

    productions = {production.number: production for production in analysis.productions}
    nonterminals = set(analysis.follow)
    stack = [END, analysis.start]
    position = 0
    stream = [*terminals, END]

    while stack:
        symbol = stack.pop()
        lookahead = stream[position] if position < len(stream) else None

        if symbol in nonterminals:
            choices = analysis.table.get((symbol, lookahead), [])

            if not choices:
                return False

            stack.extend(reversed(productions[choices[0]].rhs))
        elif symbol == lookahead:
            position += 1
        else:
            return False

    return position == len(stream)


def report(grammar: Grammar) -> dict:
    result = {"starts": {}, "unreachable": sorted(
        grammar.nonterminals - set().union(*(grammar.reachable(start) for start in grammar.starts)))}

    for start in grammar.starts:
        analysis = analyze(grammar, start)
        result["starts"][start] = {
            "ll1": analysis.ok,
            "nonterminals": len(analysis.follow),
            "productions": [
                {"number": item.number, "lhs": item.lhs, "rhs": list(item.rhs),
                 "select": sorted(analysis.select[item.number])}
                for item in analysis.productions
            ],
            "first": {symbol: sorted(analysis.first[symbol]) for symbol in sorted(analysis.follow)},
            "follow": {symbol: sorted(analysis.follow[symbol]) for symbol in sorted(analysis.follow)},
            "table": {symbol: {terminal: choices[0]
                               for (lhs, terminal), choices in sorted(analysis.table.items())
                               if lhs == symbol and len(choices) == 1}
                      for symbol in sorted(analysis.follow)},
            "conflicts": [{"nonterminal": lhs, "lookahead": terminal, "productions": choices}
                          for (lhs, terminal), choices in sorted(analysis.conflicts.items())],
            "left_recursive": sorted(analysis.left_recursive),
            "nonproductive": sorted(analysis.nonproductive),
        }

    return result


def main() -> int:
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("--write-report", action="store_true")
    options = arguments.parse_args()
    grammar = Grammar.read(GRAMMAR_PATH.read_text(encoding="utf-8"))
    data = report(grammar)

    if options.write_report:
        REPORT_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    for start, analysis in data["starts"].items():
        print(f"{start}: {analysis['nonterminals']} nonterminals, "
              f"{len(analysis['productions'])} productions, {len(analysis['conflicts'])} conflicts, "
              f"LL(1)={analysis['ll1']}")

    return 0 if not data["unreachable"] and all(item["ll1"] for item in data["starts"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
