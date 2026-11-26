"""Правила связей: файл skills/rules/links.rules.md → нарушения.

Формат правил — formats/rules.md (схема сущности rules — в реестрах, SchemasPort).
Путь выбирает узлы индекса (facts.py), Check — предикат над ними:
links-to, covered-by, empty, value-in. Без рекурсии: каждая проверка — один проход
джойнов.
Джойн — терминальным свойством пути To; у пути To без терминальных свойств — совпадением
имени узла (стык plan.Task ↔ testrun.Task по номеру задачи).

From-Changed:/To-Changed: выпилены — действия delta фильтруются общим механизмом:
[Change: ADDED,MODIFIED]. Путь — список альтернатив через запятую: `requirements.*, contracts.*`.

Ошибка в самом файле правил — FormatError: это ошибка фреймворка, ловится командой
examples.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from ..core.document import Document
from ..core.syntax import Parser
from ..model.merge import World
from ..registries.ports import SchemasPort
from ..registries.format_decl import FormatError
from .facts import Index, IndexBuilder, Node

DETAILS = {"req": "нет требования %s", "contract": "нет элемента %s",
           "adr": "нет действующего ADR %s → formats/adr.md", "doc": "нет документации %s.md",
           "feature": "нет фичи %s"}
PLACEHOLDERS = {"links-to": {"place", "file", "name", "label", "ref", "prop", "target", "detail"},
                "covered-by": {"file", "name", "label", "target", "blocks"},
                "empty": {"place", "file", "name", "label"},
                "value-in": {"place", "file", "name", "label", "value"}}


@dataclass
class Alt:
    """Одна альтернатива пути: entity "." label { filter } [ "." props ]."""

    entity: str          # якорь сущности или "*"
    label: str           # метка из «Registry» или "*"
    filters: tuple[tuple[str, tuple[str, ...]], ...] = ()
    props: tuple[str, ...] = ()   # терминальные свойства


@dataclass
class Path:
    """Путь: альтернативы через запятую — узел подходит любая."""

    alts: tuple[Alt, ...]

    @property
    def props(self) -> tuple[str, ...]:
        """Терминальные свойства (у всех альтернатив общие — иначе джойн неоднозначен)."""
        return self.alts[0].props if all(a.props == self.alts[0].props for a in self.alts) else ()


@dataclass
class Rule:
    id: str
    title: str
    severity: str
    check: str
    message: str
    from_path: Path
    to_path: Path | None = None
    when: str | None = None                  # links-to: missing | wrong-kind
    values: tuple[str, ...] = ()

    def see(self) -> str:
        return f" → rules.md#{self.id}"


class Rules:
    """Правила links.rules.md: загрузка с валидацией и оценка на индексе.

    Схемы — для валидации путей и значений
    IndexBuilder — для verify().
    Правила грузятся один раз на экземпляр (лениво).
    """

    def __init__(self, schemas: SchemasPort, path: Path, facts: IndexBuilder) -> None:
        self._schemas = schemas
        self._path = path
        self._facts = facts
        self._parser = Parser()
        self._rules: list[Rule] | None = None

    def load(self) -> list[Rule]:
        """Правила из файла. Форма файла — по «Registry» сущности rules."""
        if self._rules is None:
            self._rules = self._load()

        return self._rules

    def _load(self) -> list[Rule]:
        text = self._path.read_text(encoding="utf-8")
        doc = self._parser.parse(text)

        if doc.problems:
            p = doc.problems[0]

            raise FormatError(f"{self._path.name}:{p.line + 1}: {p.message}")

        rules = [self._rule(block.title.partition(":")[2].strip(), block) for block in doc.blocks]
        ids = [r.id for r in rules]

        if len(ids) != len(set(ids)):
            raise FormatError(f"{self._path.name}: Id повторяется")

        return rules

    def verify(self, world: World, plan: Document | None = None, testrun: Document | None = None,
               adrs: tuple[str, ...] = (), features: tuple[str, ...] = ()) -> list[str]:
        """Нарушения правил на мире: сшитые main±delta (+ plan/testrun фичи)."""
        index = self._facts.build(world, plan=plan, testrun=testrun, adrs=adrs, features=features)

        return [message for _, message in self.evaluate(self.load(), index)]

    # --- разбор правил ---

    def _rule(self, title: str, block) -> Rule:
        props = {p.name: p.value for p in block.props}
        where = f"{self._path.name}, «{title}»"

        def prop(name: str, default: str = "") -> str:
            if name not in props:
                raise FormatError(f"{where}: нет свойства «{name}:»")

            return props[name]

        check = prop("Check")
        checks = self._schemas.values("Check")
        assert checks is not None

        if check not in checks:
            raise FormatError(f"{where}: «Check: {check}» — не из {', '.join(checks)}")

        rule = Rule(prop("Id"), title, prop("Severity"), check, prop("Message"),
                    self.path_of(prop("From"), f"{where}, From"),
                    self.path_of(props["To"], f"{where}, To") if "To" in props else None,
                    props.get("When") or None,
                    tuple(v.strip() for v in props.get("Values", "").split(",") if v.strip()))
        self._validate(rule, where)

        return rule

    def path_of(self, text: str, where: str) -> Path:
        """path = subpath { "," subpath }; `*` — любая сущность и метка."""
        alts = tuple(self._alt(part, where) for part in self._split_top(text))

        return Path(alts)

    @staticmethod
    def _split_top(text: str) -> list[str]:
        """Части по запятым вне скобок: `a[ x,y ], b.(x,y), c` → [`a[ x,y ]`, `b.(x,y)`,
        `c`].
        """
        out, depth, pos = [], 0, 0

        for i, ch in enumerate(text):
            if ch in "([":
                depth += 1
            elif ch in ")]":
                depth -= 1
            elif ch == "," and depth == 0:
                out.append(text[pos:i])
                pos = i + 1

        out.append(text[pos:])

        return [p.strip() for p in out if p.strip()]

    def _alt(self, text: str, where: str) -> Alt:
        """subpath = entity "." label { filter | "." props }: фильтры и свойства в любом
        порядке.
        """
        if text == "*":
            return Alt("*", "*")

        entity, dot, rest = text.partition(".")

        if not dot:
            raise FormatError(f"{where}: «{text}» — не путь `entity.label`")

        label, rest = self._label(rest)
        filters = []
        props: tuple[str, ...] = ()

        while rest:
            if rest.startswith("["):
                m = re.fullmatch(r"\[([^:]+):([^]]*)\](.*)", rest)

                if not m:
                    raise FormatError(f"{where}: фильтр — `[<Свойство>: <значения>]`, а не «{rest}»")

                filters.append((m.group(1).strip(), tuple(v.strip() for v in m.group(2).split(",") if v.strip())))
                rest = m.group(3).strip()
            elif rest.startswith("."):
                if props:
                    raise FormatError(f"{where}: терминальные свойства — один раз, а не «{rest}»")

                stop = rest.find("[", 1)
                body = rest[1:] if stop == -1 else rest[1:stop]
                rest = "" if stop == -1 else rest[stop:].strip()

                if body.startswith("("):
                    if not body.endswith(")"):
                        raise FormatError(f"{where}: «{body}» — не список `(<свойства>)`")

                    props = tuple(p.strip() for p in body[1:-1].split(",") if p.strip())
                else:
                    props = (body.strip(),)

                if not props or any(not p for p in props):
                    raise FormatError(f"{where}: пустое свойство в «{body}»")
            else:
                raise FormatError(f"{where}: дальше — фильтр, `.Свойство` или конец, а не «{rest}»")

        return Alt(entity.strip(), label, tuple(filters), props)

    @staticmethod
    def _label(rest: str) -> tuple[str, str]:
        """label — до `[` или следующей `.`; `*` — любая метка."""
        stop = len(rest)

        for sep in ("[", "."):
            pos = rest.find(sep)

            if pos != -1:
                stop = min(stop, pos)

        return rest[:stop].strip(), rest[stop:]

    def _validate(self, rule: Rule, where: str) -> None:
        severities = self._schemas.values("Severity")
        assert severities is not None

        if rule.severity not in severities:
            raise FormatError(f"{where}: «Severity: {rule.severity}» — не из {', '.join(severities)}")

        if rule.when not in (None, "missing", "wrong-kind"):
            raise FormatError(f"{where}: «When: {rule.when}» — missing или wrong-kind")

        if rule.check in ("links-to", "covered-by") and rule.to_path is None:
            raise FormatError(f"{where}: «To:» обязателен для «Check: {rule.check}»")

        if rule.check == "value-in" and not rule.values:
            raise FormatError(f"{where}: «Values:» обязателен для «Check: value-in»")

        for path, side in ((rule.from_path, "From"), (rule.to_path, "To")):
            if path is not None:
                for alt in path.alts:
                    self._validate_alt(alt, f"{where}, {side}", path.props)

        used = set(re.findall(r"%\((\w+)\)s", rule.message))
        unknown = used - PLACEHOLDERS[rule.check]

        if unknown:
            raise FormatError(f"{where}: в «Message:» плейсхолдер %({unknown.pop()})s не бывает у «{rule.check}»")

        if not used:
            raise FormatError(f"{where}: «Message:» без плейсхолдеров")

    def _validate_alt(self, alt: Alt, where: str, join_props: tuple[str, ...]) -> None:
        if alt.entity != "*":
            try:
                schema = self._schemas.load(alt.entity)
            except KeyError:
                raise FormatError(f"{where}: сущности «{alt.entity}» нет — якорь из rules.md или *") from None

            if alt.label != "*" and alt.label not in {r.label for r in schema.rows()}:
                raise FormatError(f"{where}: метки «{alt.label}» нет в «Registry» формата {alt.entity}")

        for prop, values in alt.filters:
            if prop not in self._schemas.names:
                raise FormatError(f"{where}: свойства «{prop}:» нет в «Registry» форматов")

            allowed = self._schemas.values(prop)

            if allowed and any(v not in allowed for v in values):
                raise FormatError(f"{where}: значение фильтра «{prop}:» не из {', '.join(allowed)}")

        for prop in alt.props:
            if prop not in self._schemas.names:
                raise FormatError(f"{where}: свойства «{prop}:» нет в «Registry» форматов")

        if join_props and alt.props != join_props:
            raise FormatError(f"{where}: у альтернатив разные терминальные свойства — джойн неоднозначен")

    # --- оценка ---

    @staticmethod
    def _match_alt(index: Index, alt: Alt, targets: bool, ignore_filters: bool = False) -> list[Node]:
        out = [n for n in index.nodes
               if (alt.entity == "*" or n.entity == alt.entity)
               and (alt.label == "*" or n.label == alt.label)
               and (ignore_filters or all(n.props.get(prop) in values for prop, values in alt.filters))]

        return out if targets else [n for n in out if n.props or n.links or n.text_refs or n.items]

    def match(self, index: Index, path: Path, targets: bool = False,
              ignore_filters: bool = False) -> list[Node]:
        out: list[Node] = []

        for alt in path.alts:
            out += [n for n in self._match_alt(index, alt, targets, ignore_filters) if n not in out]

        return out

    def _refs(self, node: Node, props: tuple[str, ...]) -> list[tuple[str, Ref]]:
        """Ссылки узла: терминальные свойства пути или все проверяемые (link_props +
        текст).
        """
        if props:
            return [(p, r) for p in props for r in node.links.get(p, [])]

        return ([(p, r) for p in self._facts.link_props for r in node.links.get(p, [])]
                + [("", r) for r in node.text_refs])

    def evaluate(self, rules: list[Rule], index: Index) -> list[tuple[Rule, str]]:
        """Нарушения правил на индексе: (правило, сообщение)."""
        out = []

        for rule in rules:
            if rule.check == "links-to":
                out += self._links_to(rule, index)
            elif rule.check == "covered-by":
                out += self._covered_by(rule, index)
            elif rule.check == "empty":
                for n in self.match(index, rule.from_path):
                    if n.items == 0:
                        out.append((rule, self._format(rule, n, {})))
            elif rule.check == "value-in":
                prop = rule.from_path.props[-1] if rule.from_path.props else ""

                for n in self.match(index, rule.from_path):
                    if n.props.get(prop, "") not in rule.values:
                        out.append((rule, self._format(rule, n, {"value": n.props.get(prop, "")})))

        return out

    def _links_to(self, rule: Rule, index: Index) -> list[tuple[Rule, str]]:
        out = []
        assert rule.to_path is not None
        targets = self.match(index, rule.to_path, targets=True)

        for n in self.match(index, rule.from_path):
            for prop, ref in self._refs(n, rule.from_path.props):
                candidates = index.by_name.get(ref.ident, [])
                ok = any(m in targets for m in index.resolve(ref))
                missing = not candidates

                if (missing and rule.when in (None, "missing")) or \
                        (not missing and not ok and rule.when in (None, "wrong-kind")):
                    detail = DETAILS[ref.kind] % ref.ident if missing else "узел есть, но не той сущности"
                    place = n.file if not prop else f"{n.file}, {n.label} «{n.name}»"
                    out.append((rule, self._format(rule, n, {"place": place, "ref": str(ref), "prop": prop,
                                                             "target": ref.ident, "detail": detail})))

        return out

    def _covered_by(self, rule: Rule, index: Index) -> list[tuple[Rule, str]]:
        out = []
        assert rule.to_path is not None
        to_all = self.match(index, rule.to_path, targets=True)
        stale_all = self.match(index, rule.to_path, targets=True, ignore_filters=True)
        join_props = rule.to_path.props

        for n in self.match(index, rule.from_path):
            if join_props:
                linked = [m for m in stale_all
                          if n.name in {r.ident for p in join_props for r in m.links.get(p, [])}]
                referencing = [m for m in to_all if m in linked]
            else:  # джойн по имени: to-путь без терминальных свойств
                linked = [m for m in stale_all if m.name == n.name]
                referencing = [m for m in to_all if m in linked]

            if not referencing:
                blocks = ", ".join(f"{m.file}, блок «{m.name}»" for m in sorted(linked, key=lambda m: m.file)) \
                    or "ни один узел"
                out.append((rule, self._format(rule, n, {"target": n.name, "blocks": blocks})))

        return out

    @staticmethod
    def _format(rule: Rule, node: Node, ctx: dict[str, str]) -> str:
        base = {"file": node.file, "name": node.name, "label": node.label, "place": node.place}

        return (rule.message % {**base, **ctx}) + rule.see()
