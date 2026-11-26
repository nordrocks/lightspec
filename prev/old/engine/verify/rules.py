"""Правила связей: файл skills/rules/links.rules.md → нарушения.

Формат правил — formats/rules.md. Путь выбирает узлы индекса (facts.py), Check —
предикат над ними:
links-to, covered-by, empty, value-in. Без рекурсии: каждая проверка — один проход
джойнов по имени. Ошибка в самом файле правил — FormatError: это ошибка фреймворка,
ловится командой examples.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from ..core.ident import Ref
from ..core.props import ACTIONS, ENUMS, NAMES
from ..core.syntax import parse
from ..schema import form
from ..schema.schema import FORMATS, FormatError, load as load_schema
from .facts import DOCS, LINK_PROPS, Index, Node, build_index

RULES = Path(__file__).resolve().parent.parent.parent / "rules" / "links.rules.md"
KIND_ENTITIES = {"req": {"requirements"}, "contract": {"contracts"}, "adr": {"adr"},
                 "feature": {"feature"},
                 "doc": set(DOCS)}
DETAILS = {"req": "нет требования %s", "contract": "нет элемента %s",
           "adr": "нет действующего ADR %s → formats/adr.md", "doc": "нет документации %s.md",
           "feature": "нет фичи %s"}
PLACEHOLDERS = {"links-to": {"place", "file", "name", "label", "ref", "prop", "target", "detail"},
                "covered-by": {"file", "name", "label", "target", "blocks"},
                "empty": {"place", "file", "name", "label"},
                "value-in": {"place", "file", "name", "label", "value"}}


@dataclass
class Path:
    entity: str          # якорь сущности или "*"
    label: str           # метка из «Structure» или "*"
    filter: tuple[str, tuple[str, ...]] | None = None
    props: tuple[str, ...] = ()   # терминальные свойства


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
    from_changed: tuple[str, ...] = ()
    to_changed: tuple[str, ...] = ()
    values: tuple[str, ...] = ()

    def see(self) -> str:
        return f" → rules.md#{self.id}"


@cache
def load_rules() -> list[Rule]:
    """Правила из файла. Форма файла — по «Structure» сущности rules."""
    text = RULES.read_text(encoding="utf-8")
    doc = parse(text)
    problems = form.check("links.rules.md", doc, "rules", {})

    if problems:
        raise FormatError("; ".join(problems))

    rules = [_rule(block.title.partition(":")[2].strip(), block) for block in doc.blocks]
    ids = [r.id for r in rules]

    if len(ids) != len(set(ids)):
        raise FormatError(f"{RULES.name}: Id повторяется")

    return rules


def _rule(title: str, block) -> Rule:
    props = {p.name: p.value for p in block.props}
    where = f"{RULES.name}, «{title}»"

    def prop(name: str, default: str = "") -> str:
        if name not in props:
            raise FormatError(f"{where}: нет свойства «{name}:»")

        return props[name]

    check = prop("Check")

    if check not in ENUMS["Check"]:
        raise FormatError(f"{where}: «Check: {check}» — не из {', '.join(ENUMS['Check'])}")

    rule = Rule(prop("Id"), title, prop("Severity"), check, prop("Message"),
                _path(prop("From"), f"{where}, From"),
                _path(props["To"], f"{where}, To") if "To" in props else None,
                props.get("When") or None,
                _changed(props.get("From-Changed", ""), where, "From-Changed"),
                _changed(props.get("To-Changed", ""), where, "To-Changed"),
                tuple(v.strip() for v in props.get("Values", "").split(",") if v.strip()))
    _validate(rule, where)

    return rule


def _changed(value: str, where: str, name: str) -> tuple[str, ...]:
    out = tuple(v.strip() for v in value.split(",") if v.strip())
    bad = [a for a in out if a not in ACTIONS]

    if bad:
        raise FormatError(f"{where}: «{name}: {bad[0]}» — не из {', '.join(ACTIONS)}")

    return out


def _path(text: str, where: str) -> Path:
    """path = entity "." label [ "[" prop ":" values "]" ] [ "." props ]; `*` — любая
    сущность и метка
    """
    if text.strip() == "*":
        return Path("*", "*")

    entity, dot, rest = text.partition(".")

    if not dot:
        raise FormatError(f"{where}: «{text}» — не путь `entity.label`")

    label, rest = _label(rest)
    filter = None

    if rest.startswith("["):
        m = re.fullmatch(r"\[([^:]+):([^]]*)\](.*)", rest)

        if not m:
            raise FormatError(f"{where}: фильтр — `[<Свойство>: <значения>]`, а не «{rest}»")

        filter = (m.group(1).strip(), tuple(v.strip() for v in m.group(2).split(",") if v.strip()))
        rest = m.group(3)

    props: tuple[str, ...] = ()

    if rest:
        if not rest.startswith("."):
            raise FormatError(f"{where}: после фильтра — `.Свойство` или конец, а не «{rest}»")

        body = rest[1:]

        if body.startswith("("):
            if not body.endswith(")"):
                raise FormatError(f"{where}: «{body}» — не список `(<свойства>)`")

            props = tuple(p.strip() for p in body[1:-1].split(",") if p.strip())
        else:
            props = (body.strip(),)

        if not props or any(not p for p in props):
            raise FormatError(f"{where}: пустое свойство в «{rest}»")

    return Path(entity.strip(), label, filter, props)


def _label(rest: str) -> tuple[str, str]:
    """label — до `[` или следующей `.`; `*` — любая метка."""
    stop = len(rest)

    for sep in ("[", "."):
        pos = rest.find(sep)

        if pos != -1:
            stop = min(stop, pos)

    return rest[:stop].strip(), rest[stop:]


def _validate(rule: Rule, where: str) -> None:
    if rule.severity not in ENUMS["Severity"]:
        raise FormatError(f"{where}: «Severity: {rule.severity}» — не из {', '.join(ENUMS['Severity'])}")

    if rule.when not in (None, "missing", "wrong-kind"):
        raise FormatError(f"{where}: «When: {rule.when}» — missing или wrong-kind")

    if rule.check in ("links-to", "covered-by") and rule.to_path is None:
        raise FormatError(f"{where}: «To:» обязателен для «Check: {rule.check}»")

    if (rule.from_changed or rule.to_changed) and rule.check != "covered-by":
        raise FormatError(f"{where}: «From-Changed»/«To-Changed» — только для «Check: covered-by»")

    if rule.check == "covered-by" and bool(rule.from_changed) != bool(rule.to_changed):
        raise FormatError(f"{where}: «From-Changed» и «To-Changed» — только вместе")

    if rule.check == "value-in" and not rule.values:
        raise FormatError(f"{where}: «Values:» обязателен для «Check: value-in»")

    for path, side in ((rule.from_path, "From"), (rule.to_path, "To")):
        if path is not None:
            _validate_path(path, f"{where}, {side}")

    used = set(re.findall(r"%\((\w+)\)s", rule.message))
    unknown = used - PLACEHOLDERS[rule.check]

    if unknown:
        raise FormatError(f"{where}: в «Message:» плейсхолдер %({unknown.pop()})s не бывает у «{rule.check}»")

    if not used:
        raise FormatError(f"{where}: «Message:» без плейсхолдеров")


def _validate_path(path: Path, where: str) -> None:
    if path.entity != "*":
        try:
            schema = load_schema(path.entity)
        except KeyError:
            raise FormatError(f"{where}: сущности «{path.entity}» нет — якорь из rules.md или *") from None

        if path.label != "*" and path.label not in {r.label for r in schema.rows()}:
            raise FormatError(f"{where}: метки «{path.label}» нет в «Structure» формата {path.entity}")

    if path.filter:
        prop, values = path.filter

        if prop not in NAMES:
            raise FormatError(f"{where}: свойства «{prop}:» нет в «Реестре» syntax.md")

        allowed = ENUMS.get(prop)

        if allowed and any(v not in allowed for v in values):
            raise FormatError(f"{where}: значение фильтра «{prop}:» не из {', '.join(allowed)}")

    for prop in path.props:
        if prop not in NAMES:
            raise FormatError(f"{where}: свойства «{prop}:» нет в «Реестре» syntax.md")


# --- оценка ---


def _match(index: Index, path: Path, targets: bool = False) -> list[Node]:
    out = [n for n in index.nodes if (path.entity == "*" or n.entity == path.entity)
           and (path.label == "*" or n.label == path.label)
           and (path.filter is None or n.props.get(path.filter[0]) in path.filter[1])]

    return out if targets else [n for n in out if n.props or n.links or n.text_refs or n.items]


def _refs(node: Node, props: tuple[str, ...]) -> list[tuple[str, Ref]]:
    """Ссылки узла: терминальные свойства пути или все проверяемые (свойства LINK_PROPS
    + текст).
    """
    if props:
        return [(p, r) for p in props for r in node.links.get(p, [])]

    return ([(p, r) for p in LINK_PROPS for r in node.links.get(p, [])]
            + [("", r) for r in node.text_refs])


def _entities(ref: Ref) -> set[str]:
    return KIND_ENTITIES[ref.kind]


def evaluate(rules: list[Rule], index: Index) -> list[tuple[Rule, str]]:
    """Нарушения правил на индексе: (правило, сообщение)."""
    out = []

    for rule in rules:
        if rule.check == "links-to":
            out += _links_to(rule, index)
        elif rule.check == "covered-by":
            out += _covered_by(rule, index)
        elif rule.check == "empty":
            for n in _match(index, rule.from_path):
                if n.items == 0:
                    out.append((rule, _format(rule, n, {})))
        elif rule.check == "value-in":
            prop = rule.from_path.props[-1] if rule.from_path.props else ""

            for n in _match(index, rule.from_path):
                if n.props.get(prop, "") not in rule.values:
                    out.append((rule, _format(rule, n, {"value": n.props.get(prop, "")})))

    return out


def _links_to(rule: Rule, index: Index) -> list[tuple[Rule, str]]:
    out = []
    assert rule.to_path is not None
    targets = _match(index, rule.to_path, targets=True)

    for n in _match(index, rule.from_path):
        for prop, ref in _refs(n, rule.from_path.props):
            candidates = index.by_name.get(ref.ident, [])
            ok = any(m in targets and m.entity in _entities(ref) for m in candidates)
            missing = not candidates

            if (missing and rule.when in (None, "missing")) or \
                    (not missing and not ok and rule.when in (None, "wrong-kind")):
                detail = DETAILS[ref.kind] % ref.ident if missing else "узел есть, но не той сущности"
                place = n.file if not prop else f"{n.file}, {n.label} «{n.name}»"
                out.append((rule, _format(rule, n, {"place": place, "ref": str(ref), "prop": prop,
                                                    "target": ref.ident, "detail": detail})))

    return out


def _covered_by(rule: Rule, index: Index) -> list[tuple[Rule, str]]:
    out = []
    assert rule.to_path is not None
    to_all = _match(index, rule.to_path, targets=True)

    for n in _match(index, rule.from_path):
        if rule.from_changed and n.action not in rule.from_changed:
            continue

        referencing = [m for m in to_all
                       if (not rule.to_changed or m.action in rule.to_changed)
                       and n.name in {r.ident for p in rule.to_path.props for r in m.links.get(p, [])}]
        stale = [m for m in to_all if m.action not in rule.to_changed
                 and n.name in {r.ident for p in rule.to_path.props for r in m.links.get(p, [])}]

        if not referencing:
            blocks = ", ".join(f"{m.file}, блок «{m.name}»" for m in stale) or "ни один узел"
            out.append((rule, _format(rule, n, {"target": n.name, "blocks": blocks})))

    return out


def _format(rule: Rule, node: Node, ctx: dict[str, str]) -> str:
    base = {"file": node.file, "name": node.name, "label": node.label, "place": node.place}

    return (rule.message % {**base, **ctx}) + rule.see()


# --- фасад для команд ---


def verify(main, changes: list | None = None, adrs: tuple[str, ...] = (),
           features: tuple[str, ...] = ()) -> list[str]:
    """Нарушения правил на состоянии: main с наложенной delta (changes=None — на чистом
    main).
    """
    index = build_index(main, changes, adrs=adrs, features=features)

    return [message for _, message in evaluate(load_rules(), index)]
