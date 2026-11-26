"""Запись сшитого мира в main/. docs/engine2.md, «Инварианты и страховки».

Файл собирается сериализатором из дерева в памяти: призраки и служебные свойства
(Change:/Reason:) не пишутся — утечка служебного узла в main была бы порчей main,
страховка: tests/write_test.py перечитывает диск и проверяет их отсутствие.

Пишутся только изменённые файлы (сравнение с originals на момент чтения);
опустевший файл (все части emit=False) удаляется. ADR в склейку не входит:
transfer_adrs переносит ADR фичи с «Source:» фичи, «Replaces:» не пишется,
заменённые ADR удаляются.
"""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from ..core.document import Document, Part, Prop
from ..core.serialize import Serializer
from ..model.merge import World
from ..registries.ports import IdentifiersPort
from ..registries.props import CHANGE, REASON, SOURCE

REPLACES = "Replaces"
FEATURE = "feature:"
SERVICE_ADR = (CHANGE, REASON, REPLACES)


class MainWriter:
    """Запись мира в main/ и перенос ADR. Идентификаторы — для «Replaces:» фичи."""

    def __init__(self, idents: IdentifiersPort) -> None:
        self._idents = idents
        self._serializer = Serializer()

    def write_main(self, world: World, root: Path) -> list[str]:
        """Пишет изменённые файлы main, удаляет опустевшие. Возвращает что сделано."""
        writes: dict[Path, str] = {}
        removes: list[Path] = []

        for rel, doc in sorted(world.docs.items()):
            path = root / rel
            text = self._serializer.serialize(doc)

            if not text.strip():
                if path.exists():
                    removes.append(path)

                continue

            if world.originals.get(rel) != text:
                writes[path] = text

        for path, text in writes.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

        for path in removes:
            path.unlink()

            if path.parent != root and not any(path.parent.iterdir()):
                path.parent.rmdir()

        return ([f"записан: {p.relative_to(root).as_posix()}" for p in writes]
                + [f"удалён: {p.relative_to(root).as_posix()}" for p in removes])

    def transfer_adrs(self, root: Path, adrs: list[tuple[str, Document]], slug: str) -> list[str]:
        """Переносит ADR фичи в main/_project/adr/: «Source:» фичи, без «Replaces:»;
        удаляет заменённые. ADR остаётся в delta/ фичи.
        """
        folder = root / "_project" / "adr"
        out = []

        for name, doc in adrs:
            path = folder / f"{name}.md"
            text = self._serializer.serialize(self._stamp_adr(doc, slug))

            if not path.exists() or path.read_text(encoding="utf-8") != text:
                folder.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
                out.append(f"ADR перенесён: {path.name}")

            for old in (self._idents.prop_idents(doc.header.prop(REPLACES)) if doc.header else []):
                old_path = folder / f"{old}.md"

                if old != name and old_path.exists():
                    old_path.unlink()
                    out.append(f"ADR заменён и удалён: {old_path.name}")

        return out

    def _stamp_adr(self, doc: Document, slug: str) -> Document:
        """ADR, как он ляжет в main: без свойств изменения и «Replaces:», «Source:»
        фичи.
        """
        out = deepcopy(doc)

        def stamp(part: Part) -> None:
            seen = False

            for p in part.props:
                if p.name in SERVICE_ADR:
                    p.emit = False
                elif p.name == SOURCE and not seen:
                    p.value = FEATURE + slug
                    seen = True

            if not seen:
                part.props.insert(0, Prop(SOURCE, FEATURE + slug, part.line))

            for s in part.sections:
                stamp(s)

        if out.header:
            stamp(out.header)

        for b in out.blocks:
            stamp(b)

        return out
