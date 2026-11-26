"""Индекс узлов: состояние main (± delta) → плоская база фактов для проверок и графа.

Каждая часть файла (шапка, блок, раздел) представлена узлом Node.
Файлы целиком, ADR и фичи также представлены узлами-мишенями:
у них нет собственных ссылок, они участвуют только как To в проверках.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..core.ident import Ref, find_refs, prop_idents
from ..core.props import REF_PROPS
from ..core.syntax import Document, Part
from ..schema import schema as schema_module
from ..model.workspace import CHANGE, Change, HEADER, Main

# Свойства, ссылки которых проверяют правила: ссылки «по смыслу», а не служебные
# (Source/Base/Replaces/Implements/Docs разрешают свои проверки — форма, merge, plan).
LINK_PROPS = ("Contracts", "Input", "Output", "Errors", "Content")
DOCS = ("domain-docs", "project-doc")


@dataclass
class Node:
    """Часть файла либо узел-мишень для правил и графа.

    Поля:
        entity — сущность файла.
        file — путь от main/ либо от delta/ для призрака REMOVED.
        label — метка строки Structure.
        name — идентификатор части; # у шапки.
        props — свойства части.
        links — ссылки из ссылочных свойств.
        text_refs — ссылки в авторском тексте.
        items — число пунктов списка.
        action — действие delta либо None.

    Doc-ссылка ведёт на файл целиком, а не на блок.
    """

    entity: str
    file: str            # путь от main/ для файлов main, от delta/ для призраков REMOVED
    label: str           # метка строки в «Structure»
    name: str            # идентификатор части: `#` у шапки
    props: dict[str, str]
    links: dict[str, list[Ref]] = field(default_factory=dict)
    text_refs: list[Ref] = field(default_factory=list)
    items: int = 0
    action: str | None = None

    @property
    def place(self) -> str:
        """Место для сообщений: файл или файл с частью."""
        return self.file if self.label == "Header" else f"{self.file}, «{self.name}»"


class Index:
    def __init__(self) -> None:
        self.nodes: list[Node] = []
        self.by_name: dict[str, list[Node]] = {}

    def add(self, node: Node) -> None:
        self.nodes.append(node)
        self.by_name.setdefault(node.name, []).append(node)


def _node(rel: str, entity: str, doc: Document, part: Part, action: str | None) -> Node:
    row = next((r for r in schema_module.load(entity).rows() if r.match(part.title)), None)
    props = {p.name: p.value for p in part.props}
    links = {p.name: [Ref(REF_PROPS[p.name][0], i) for i in prop_idents(p.value)]
             for p in part.props if p.name in LINK_PROPS}
    text = [r for p in part.props if p.name not in REF_PROPS for r in find_refs(p.value)]
    text += [r for line in doc.body_text(part) for r in find_refs(line)]
    items = sum(1 for b in part.body
                if not b.fenced and doc.lines[b.line].lstrip().startswith("- "))

    return Node(entity, rel, row.label if row else "", row.name(part.title) if row else part.title,
                props, links, text, items, action)


def _parts(doc: Document, entity: str) -> list[tuple[Part, str]]:
    """Части файла с ключом действия: шапка и блоки с их разделами. Раздел — ключ своего
    блока.
    """
    out = [(doc.header, HEADER)] if doc.header else []
    schema_rows = schema_module.load(entity)

    for b in doc.blocks:
        name = schema_rows.block_name(b.title)
        out += [(p, name) for p in [b, *b.sections]]

    return out


def build_index(main: Main, changes: list[Change] | None = None,
                adrs: tuple[str, ...] = (), features: tuple[str, ...] = ()) -> Index:
    """Узлы состояния. changes — наложенная delta: её узлы получают action, REMOVED —
    призраки.
    """
    index = Index()
    actions = {c.key: c.action for c in changes or []}

    for rel, f in main.files.items():
        if f.entity == "adr":
            continue

        doc = f.doc()

        for part, key in _parts(doc, f.entity):
            index.add(_node(rel, f.entity, doc, part, actions.get((rel, key))))

    for c in changes or []:
        if c.action == "REMOVED" and c.name != HEADER:
            index.add(_node(c.file, c.entity, c.frag.doc, c.frag.part, "REMOVED"))

    for rel in main.files:
        index.add(Node(main.files[rel].entity, rel, "Header", rel.removesuffix(".md"), {}))

    for slug in adrs:
        index.add(Node("adr", f"_project/adr/{slug}.md", "Header", slug, {}))

    for slug in features:
        index.add(Node("feature", slug, "Header", slug, {}))

    return index
