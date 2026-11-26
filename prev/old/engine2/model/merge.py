"""Склейка: неразрушающее наложение delta на деревья main. docs/engine2.md, «Склейка».

Delta-блоки — поддеревья той же формы. Служебные свойства (Change:/Reason:) не
вырезаются — получают emit=False и остаются в памяти
Source: правится на
feature:<slug> значением одного узла. REMOVED помечает найденное поддерево main
(emit=False + Change: REMOVED), содержимое остаётся в памяти — призрак. Порядок
записи = порядок узлов: ADDED в конец файла, MODIFIED на месте, перенос требования
в другой файл домена — призрак в старом файле и добавление в новый.

Форма delta (порядок и сочетания Change/Source/Reason) — ответственность команд
(app/): склейка действия читает, но не проверяет. Возвращает конфликты и ошибки
наложения списком строк; наложение конфликтной части пропускается.

Линии вставленных поддеревьев — ориентировочные: корень ставится на место якоря
(строка заменённой части, конец файла при добавлении), внутренние смещения
сохраняются одним обходом. Точные номера появятся только при сериализации.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path

from ..core.document import Document, Part, Prop
from ..core.lexer import H1
from ..core.syntax import Parser
from ..registries.ports import PathsPort, SchemasPort
from ..registries.props import ACTIONS, CHANGE, NONE, REASON, SOURCE

HEADER = "#"
FEATURE = "feature:"
CONFLICT = " → конфликт: часть изменила другая фича, обнови delta по текущему main"
FEATURED = " → блок этой фичи уже в main, но текст другой"


@dataclass
class World:
    """Сшитое состояние: деревья файлов main по путям от main/. originals — текст на
    диске на момент чтения: запись сравнивает с ним и пишет только изменённые файлы.
    """

    docs: dict[str, Document] = field(default_factory=dict)
    originals: dict[str, str] = field(default_factory=dict)

    def file(self, rel: str) -> Document:
        """Дерево файла
        нет — пустое, наложение его создаст.
        """
        return self.docs.setdefault(rel, Document(None, [], []))


class Stitcher:
    """Наложение delta на World. Порты путей и схем — в конструкторе.

    Читает пути (сущность файла) и схемы (имя блока) из реестров, действия —
    из пинов движка (ACTIONS). Мир читает load_world().
    """

    def __init__(self, paths: PathsPort, schemas: SchemasPort) -> None:
        self._paths = paths
        self._schemas = schemas
        self._parser = Parser()

    def load_world(self, root: Path) -> tuple[World, list[str]]:
        """Читает main/ в деревья. ADR не входит: переносится командой при записи."""
        docs, originals, bad = {}, {}, []

        for path in sorted(root.rglob("*.md")):
            rel = path.relative_to(root).as_posix()
            entity = self._paths.main_entity(rel)

            if entity is None:
                bad.append(f"{rel}: путь не по «Сущностям» → rules.md")
            elif entity != "adr":
                text = path.read_text(encoding="utf-8")
                docs[rel] = self._parser.parse(text)
                originals[rel] = text

        return World(docs, originals), bad

    def find_block(self, world: World, entity: str, rel: str, name: str) -> tuple[str, Part] | None:
        """Блок в main по имени. Требование ищется по ID во всём домене."""
        if entity == "requirements":
            domain = rel.split("/")[0] + "/"
            rels = [r for r in sorted(world.docs)
                    if r.startswith(domain) and self._paths.main_entity(r) == "requirements"]
        else:
            rels = [rel] if rel in world.docs else []

        schema = self._schemas.load(entity)

        for r in rels:
            block = next((b for b in world.docs[r].blocks if schema.block_name(b.title) == name), None)

            if block:
                return r, block

        return None

    def stitch(self, world: World, rel: str, delta: Document, slug: str) -> list[str]:
        """Накладывает файл delta/<rel> на мир. Возвращает конфликты и ошибки наложения."""
        entity = self._paths.main_entity(rel)

        if entity is None:
            return [f"delta/{rel}: путь не по «Сущностям» → rules.md"]

        if entity == "adr":
            return [f"delta/{rel}: ADR в склейку не входит — переносится командой при записи main"]

        out = []

        for part in ([delta.header] if delta.header else []) + delta.blocks:
            action = part.prop(CHANGE)
            name = HEADER if part.kind == H1 else self._schemas.load(entity).block_name(part.title)
            where = f"{rel} — {name}"

            if action not in ACTIONS:
                out.append(f"{where}: «Change: {action}» не из {', '.join(ACTIONS)}")
                continue

            if part.kind == H1:
                out += self._header(world, rel, part, action, slug, where)
            else:
                out += self._block(world, rel, entity, part, action, slug, where)

        return out

    def _header(self, world: World, rel: str, part: Part, action: str, slug: str, where: str) -> list[str]:
        doc = world.file(rel)
        head = doc.header
        source = part.prop(SOURCE)

        if action == "ADDED":
            if head is not None or doc.blocks:
                return [f"{where}: файл уже есть в main{CONFLICT}"]

            doc.header = _anchor(_stamped(part, slug), 0)

            return []

        if head is None:
            return [f"{where}: шапки нет в main{CONFLICT}"]

        if head.prop(SOURCE) == FEATURE + slug and action == "MODIFIED":
            return [] if _same(head, _stamped(deepcopy(part), slug)) else [f"{where}{FEATURED}"]

        if head.prop(SOURCE) != source:
            return [f"{where}: в main источник {head.prop(SOURCE)}, в delta — {source}{CONFLICT}"]

        if action == "REMOVED":
            _ghost(head, part.prop(REASON))

            return []

        doc.header = _anchor(_stamped(part, slug), head.line)

        return []

    def _block(self, world: World, rel: str, entity: str, part: Part, action: str, slug: str,
               where: str) -> list[str]:
        name = self._schemas.load(entity).block_name(part.title)
        source = part.prop(SOURCE)
        found = self.find_block(world, entity, rel, name)

        if action == "ADDED":
            if found:
                return [f"{where}: блок уже есть в main, в {found[0]}{CONFLICT}"]

            doc = world.file(rel)
            doc.blocks.append(_anchor(_stamped(part, slug), _append_line(doc)))

            return []

        if found is None:
            return [f"{where}: блока нет в main{CONFLICT}"]

        found_rel, found_part = found

        if found_part.prop(SOURCE) == FEATURE + slug and action == "MODIFIED":
            return [] if _same(found_part, _stamped(deepcopy(part), slug)) else [f"{where}{FEATURED}"]

        if found_part.prop(SOURCE) != source:
            return [f"{where}: в main источник {found_part.prop(SOURCE)}, в delta — {source}{CONFLICT}"]

        if action == "REMOVED":
            _ghost(found_part, part.prop(REASON))

            return []

        stamped = _anchor(_stamped(part, slug), found_part.line)

        if found_rel == rel:
            doc = world.docs[rel]
            doc.blocks[doc.blocks.index(found_part)] = stamped
        else:  # перенос требования в другой файл домена
            _ghost(found_part, None)
            doc = world.file(rel)
            doc.blocks.append(stamped)

        return []


def _stamped(part: Part, slug: str) -> Part:
    """Поддерево, как оно ляжет в main: Change/Reason не пишутся, Source —
    feature:<slug>.

    Копия: дерево delta не мутируется — команды сначала сшивают, потом проверяют форму
    по тем же деревьям.
    """
    part = deepcopy(part)
    seen = False

    for p in part.props:
        if p.name in (CHANGE, REASON):
            p.emit = False
        elif p.name == SOURCE and not seen:
            p.value = FEATURE + slug
            seen = True

    if not seen:
        part.props.insert(0, Prop(SOURCE, FEATURE + slug, part.line))

    return part


def _ghost(part: Part, reason: str | None) -> None:
    """Призрак: поддерево остаётся в памяти, в файл не пишется."""
    part.emit = False

    if part.prop(CHANGE) != "REMOVED":  # повторное наложение REMOVED не дублирует метку
        part.props.append(Prop(CHANGE, "REMOVED", part.line, emit=False))

    if reason and reason != NONE:
        part.props.append(Prop(REASON, reason, part.line, emit=False))


def _anchor(part: Part, line: int) -> Part:
    """Смещение line внутри поддерева одним обходом: корень ставится на line."""
    shift = line - part.line
    stack = [part]

    while stack:
        node = stack.pop()
        node.line += shift

        for p in node.props:
            p.line += shift

        for b in node.body:
            b.line += shift

        stack.extend(node.sections)

    return part


def _append_line(doc: Document) -> int:
    """Якорь для блока в конец файла: за последней частью."""
    return doc.parts[-1].line + 1 if doc.parts else 0


def _same(a: Part, b: Part) -> bool:
    """Части совпадают без учёта служебных свойств и пустых строк тела."""
    if a.kind != b.kind or a.title != b.title:
        return False

    pa = [(p.name, p.value) for p in a.props if p.emit and p.name not in (CHANGE, REASON)]
    pb = [(p.name, p.value) for p in b.props if p.emit and p.name not in (CHANGE, REASON)]

    if pa != pb:
        return False

    ca = [(x.text, x.fenced) for x in a.body if x.text.strip()]
    cb = [(x.text, x.fenced) for x in b.body if x.text.strip()]

    if ca != cb:
        return False

    return len(a.sections) == len(b.sections) and all(_same(x, y) for x, y in zip(a.sections, b.sections))
