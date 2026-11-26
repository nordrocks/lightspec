"""История версий блока: обход цепочки «Source:» по архиву. docs/engine2.md, миграция,
шаг 6.

Дельта-часть — полная версия блока: базовая версия всегда в дельте предка из «Source:»
(один хоп), main даёт только текущую. Предел цепочки — base-состояние: только git.

Заменяет строковые эвристики графа старого движка (replaced_text, mark_later):
история — свойство дерева, а не сопоставление текстов.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..core.document import Part
from ..core.syntax import Parser
from ..model.merge import Stitcher
from ..registries.ports import PathsPort, SchemasPort
from ..registries.props import NONE, SOURCE

HEADER = "#"


def source_id(value: str | None) -> str | None:
    """Фича из «Source:»: `feature:007-login-lockout` → 007-login-lockout, `None` →
    None.
    """
    return None if value in (None, NONE) else value.removeprefix("feature:")


@dataclass
class Version:
    """Одна версия блока. by — фича, написавшая версию (None — base, дальше только git)."""

    by: str | None
    part: Part

    @property
    def base(self) -> bool:
        return self.by is None


class History:
    """Цепочки версий блока по specs/. Склейка и порты — в конструкторе."""

    def __init__(self, paths: PathsPort, schemas: SchemasPort, stitcher: Stitcher) -> None:
        self._paths = paths
        self._schemas = schemas
        self._stitcher = stitcher
        self._parser = Parser()

    def chain(self, specs: Path, entity: str, rel: str, name: str) -> list[Version]:
        """Версии блока от текущей (main) к base. Блока нет в main — цепочка пуста."""
        world, _ = self._stitcher.load_world(specs / "main")
        found = self._stitcher.find_block(world, entity, rel, name)

        if found is None:
            return []

        part, out, seen = found[1], [], set()

        while True:
            by = source_id(part.prop(SOURCE))

            if by in seen:  # цикл: версия уже представлена, дальше только git
                break

            out.append(Version(by, part))

            if by is None:  # base
                break

            seen.add(by)
            nxt = self._archived_part(specs, by, entity, rel, name)

            if nxt is None:
                break

            part = nxt

        return out

    def previous_version(self, specs: Path, entity: str, rel: str, name: str,
                         slug: str) -> Part | None:
        """Версия, которую заменяет правка фичи slug: из main, если блок ещё с её
        «Source:», иначе из delta фичи.
        """
        world, _ = self._stitcher.load_world(specs / "main")
        found = self._stitcher.find_block(world, entity, rel, name)

        if found is not None and source_id(found[1].prop(SOURCE)) == slug:
            return found[1]

        return self._archived_part(specs, slug, entity, rel, name)

    def _archived_part(self, specs: Path, slug: str, entity: str, rel: str,
                       name: str) -> Part | None:
        """Часть delta фичи: версия блока, которую фича писала. Фича в archive/ или
        new/.
        """
        for folder in ("archive", "new"):
            path = specs / folder / slug / "delta" / rel

            if not path.is_file():
                continue

            loc = self._paths.locate(path.relative_to(specs).as_posix())

            if loc is None:
                return None

            doc = self._parser.parse(path.read_text(encoding="utf-8"), loc.start)

            if name == HEADER:
                return doc.header

            schema = self._schemas.load(entity)

            return next((b for b in doc.blocks if schema.block_name(b.title) == name), None)

        return None
