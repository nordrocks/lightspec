"""Индекс узлов: деревья состояния → плоская база для правил. docs/engine2.md, «Потоки».

Состав мира проверки: сшитые main±delta + plan.md и testrun.md текущей фичи; spec.md
и файлы delta узлами не становятся. Индекс строится из деревьев в памяти до
сериализации — наложенная delta видна как обычные свойства частей: служебные
Change:/Reason: с emit=False в том числе, призраки REMOVED — тоже узлы (факт
REMOVED живёт в индексе, side-list changes не нужен).

Узел — часть файла (шапка, блок, раздел) с entity, label, name, props, links
(ссылки из свойств-ссылок), text_refs, items (пункты списка). Плюс узлы-мишени:
файлы целиком (doc: ведёт на файл), ADR и фичи — ссылок нет, участвуют как `To`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..core.document import Document, Part
from ..model.merge import World
from ..registries.ports import EntitiesPort, IdentifiersPort, PathsPort, Ref, SchemasPort
from ..registries.props import SOURCE

# Свойства-ссылки, ссылки которых проверяют правила: «по смыслу», а не служебные
# (Source/Replaces/Implements/Docs разрешают свои проверки — форма, merge, plan).
# Производное от ref_props: минус механика движка, порядок — порядок объявления.
_SERVICE_PROPS = (SOURCE, "Base", "Replaces", "Implements", "Docs")


@dataclass
class Node:
    """Часть файла либо узел-мишень для правил и графа.

    Поля:
        entity — сущность файла.
        file — путь от main/; у материалов — plan.md или testrun.md.
        label — метка строки Registry.
        name — идентификатор части; # у шапки, ID у ADR.
        props — все свойства, включая служебные свойства наложенной delta.
        links — ссылки из ссылочных свойств.
        text_refs — ссылки в авторском тексте.
        items — число пунктов списка.
    """

    entity: str
    file: str            # путь от main/; у plan/testrun — plan.md/testrun.md
    label: str           # метка строки в «Registry»
    name: str            # идентификатор части: `#` у шапки, `<adr-id>` у ADR
    props: dict[str, str]        # все свойства, включая служебные наложенной delta
    links: dict[str, list[Ref]] = field(default_factory=dict)
    text_refs: list[Ref] = field(default_factory=list)
    items: int = 0

    @property
    def place(self) -> str:
        """Место для сообщений: файл или файл с частью."""
        return self.file if self.label == "Header" else f"{self.file}, «{self.name}»"


class Index:
    """Плоская база узлов мира: поиск по имени и резолюция ссылок."""

    def __init__(self, kind_entities: dict[str, set[str]]) -> None:
        self.nodes: list[Node] = []
        self.by_name: dict[str, list[Node]] = {}
        self._kind_entities = kind_entities

    def add(self, node: Node) -> None:
        self.nodes.append(node)
        self.by_name.setdefault(node.name, []).append(node)

    def resolve(self, ref: Ref) -> list[Node]:
        """Узлы, на которые ведёт ссылка: имя и сущность её вида."""
        return [n for n in self.by_name.get(ref.ident.name, [])
                if n.entity in self._kind_entities[ref.kind]]


class IndexBuilder:
    """Строит индекс мира проверки. Порты путей, схем и идентификаторов — в
    конструкторе.

    link_props — свойства-ссылки для правил: производные от реестра (schemas.ref_props
    минус служебные), ручного списка в коде нет.
    """

    def __init__(self, paths: PathsPort, schemas: SchemasPort, idents: IdentifiersPort,
                 entities: EntitiesPort) -> None:
        self._paths = paths
        self._schemas = schemas
        self._idents = idents
        self.link_props = tuple(p for p in schemas.ref_props if p not in _SERVICE_PROPS)
        self._kind_entities = {kind: set(items) for kind, items in entities.kind_entities.items()}

    def kind_entities(self) -> dict[str, set[str]]:
        """Вид ссылки → сущности его узлов: разрешение ссылок в индексе
        (formats/entities.md).
        """
        return dict(self._kind_entities)

    def build(self, world: World, plan: Document | None = None, testrun: Document | None = None,
              adrs: tuple[str, ...] = (), features: tuple[str, ...] = ()) -> Index:
        """Узлы мира проверки: мейны мира (с призраками), plan и testrun фичи, мишени."""
        index = Index(self._kind_entities)

        for rel, doc in sorted(world.docs.items()):
            self._doc_nodes(index, self._paths.main_entity(rel) or "", rel, doc)

        if plan is not None:
            self._doc_nodes(index, "plan", "plan.md", plan)

        if testrun is not None:
            self._doc_nodes(index, "testrun", "testrun.md", testrun)

        for slug in adrs:
            index.add(Node("adr", f"_project/adr/{slug}.md", "Header", slug, {}))

        for slug in features:
            index.add(Node("feature", slug, "Header", slug, {}))

        return index

    def _doc_nodes(self, index: Index, entity: str, rel: str, doc: Document) -> None:
        for part, change in self._parts(doc):
            index.add(self._node(entity, rel, part, change))

        index.add(Node(entity, rel, "Header", rel.removesuffix(".md"), {}))

    def _node(self, entity: str, rel: str, part: Part, change: str | None = None) -> Node:
        row = next((r for r in self._schemas.load(entity).rows() if r.match(part.title)), None)
        props = {p.name: p.value for p in part.props}

        if change and "Change" not in props:
            props["Change"] = change  # раздел — ключ своего блока: фильтр [Change:] идёт по нему

        links = {p.name: [Ref(self._schemas.ref_props[p.name][0], i) for i in self._idents.prop_idents(p.value)]
                 for p in part.props if p.name in self.link_props}
        text = [r for p in part.props if p.name not in self._schemas.ref_props for r in self._idents.find_refs(p.value)]
        text += [r for line in part.body_text() for r in self._idents.find_refs(line)]
        items = sum(1 for b in part.body if not b.fenced and b.text.lstrip().startswith("- "))

        return Node(entity, rel, row.label if row else "", row.name(part.title) if row else part.title,
                    props, links, text, items)

    @staticmethod
    def _parts(doc: Document) -> list[tuple[Part, str | None]]:
        """Шапка и блоки с разделами; раздел наследует Change блока — ключ своего блока."""
        out: list[tuple[Part, str | None]] = [(doc.header, None)] if doc.header else []

        for b in doc.blocks:
            out.append((b, None))
            out += [(s, b.prop("Change")) for s in b.sections]

        return out
