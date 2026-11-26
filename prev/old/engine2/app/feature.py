"""Папка specs/: фича — spec, plan, testrun и delta, прочитанные в деревья.

Фича — не узлы индекса: spec и plan участвуют отдельными проходами (форма,
doc_problems),
testrun — узлами индекса. Части delta для формы, итога «Части delta/» и наложения —
поддеревья тех же файлов.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..core.lexer import H1
from ..core.syntax import Document, Part, Parser
from ..registries.ports import IdentifiersPort, Location, PathsPort, SchemasPort
from ..registries.props import NONE

HEADER = "#"
DELTA = "delta"
REPLACES = "Replaces"
ADR = "adr"  # особая сущность: часть — файл целиком, переносится при записи main
# Части delta, которыми владеет скил документа: rules.md, «Доступ к сущностям».
OWNERS = {"spec": ("requirements", "contracts"),
          "plan": ("domain-docs", "project-doc", "adr")}


@dataclass
class SourceFile:
    path: Path
    loc: Location
    doc: Document


@dataclass
class DeltaPart:
    """Часть delta: шапка или блок со свойствами изменения."""

    file: str      # путь от delta/: он же путь от main/
    entity: str
    name: str      # имя части: `#` у шапки
    part: Part

    @property
    def action(self) -> str | None:
        return self.part.prop("Change")

    @property
    def source(self) -> str | None:
        value = self.part.prop("Source")

        return None if value in (None, NONE) else value.removeprefix("feature:")

    @property
    def label(self) -> str:
        return f"{self.action} {self.file} — {self.name}"


@dataclass
class Feature:
    folder: Path
    spec: SourceFile
    plan: SourceFile | None
    testrun: SourceFile | None
    delta: list[SourceFile]
    changes: list[DeltaPart]
    adrs: list[tuple[str, Document]]  # (slug, дерево) ADR из delta/_project/adr/
    bad: list[str]                    # пути delta/ не по правилам и ADR без шапки

    @property
    def slug(self) -> str:
        return self.folder.name

    @property
    def specs(self) -> Path:
        return self.folder.parent.parent

    @property
    def status(self) -> str | None:
        head = self.spec.doc.header

        return head.prop("Status") if head else None

    def owned(self, doc: str) -> list[DeltaPart]:
        """Части delta, которыми владеет скил документа."""
        return [c for c in self.changes if c.entity in OWNERS[doc]]

    @property
    def blocks(self) -> list[DeltaPart]:
        """Части, которые вливаются в файлы main. ADR переносится отдельно."""
        return [c for c in self.changes if c.entity != ADR]


class FeatureLoader:
    """Читает фичу из папки specs/. Пути и схемы — в конструкторе."""

    def __init__(self, paths: PathsPort, schemas: SchemasPort, idents: IdentifiersPort) -> None:
        self._paths = paths
        self._schemas = schemas
        self._idents = idents
        self._parser = Parser()

    def load(self, folder: Path) -> Feature:
        specs = folder.parent.parent

        def source(path: Path) -> SourceFile:
            loc = self._paths.locate(path.relative_to(specs).as_posix())

            return SourceFile(path, loc, self._parser.parse(path.read_text(encoding="utf-8"), loc.start))

        spec = source(folder / "spec.md")
        plan = source(folder / "plan.md") if (folder / "plan.md").is_file() else None
        testrun = source(folder / "testrun.md") if (folder / "testrun.md").is_file() else None
        delta, changes, adrs, bad = [], [], [], []
        root = folder / DELTA

        for path in sorted(root.rglob("*.md")) if root.is_dir() else []:
            rel = path.relative_to(root).as_posix()
            loc = self._paths.locate(path.relative_to(specs).as_posix())

            if loc is None or loc.feature != folder.name:
                bad.append(f"delta/{rel}: путь не повторяет файл main → formats/delta.md")
                continue

            doc = self._parser.parse(path.read_text(encoding="utf-8"), loc.start)
            src = SourceFile(path, loc, doc)
            delta.append(src)

            if loc.entity == ADR:
                if doc.header is None:
                    bad.append(f"delta/{rel}: нет шапки `#` → formats/adr.md")
                    continue

                adrs.append((path.stem, doc))
                continue

            schema = self._schemas.load(loc.entity)

            for part in ([doc.header] if doc.header else []) + doc.blocks:
                name = HEADER if part.kind == H1 else schema.block_name(part.title)
                changes.append(DeltaPart(rel, loc.entity, name, part))

        return Feature(folder, spec, plan, testrun, delta, changes, adrs, bad)

    def names(self, specs: Path) -> set[str]:
        """Фичи в new/ и archive/."""
        return {d.name for folder in ("new", "archive") if (specs / folder).is_dir()
                for d in (specs / folder).iterdir() if d.is_dir()}

    def main_adrs(self, root: Path) -> tuple[list[tuple[str, Document]], list[str]]:
        """ADR в main/_project/adr/ и файлы с именем не по правилу."""
        adrs, bad = [], []

        for path in sorted((root / "_project" / "adr").glob("*.md")):
            if self._paths.main_entity(f"_project/adr/{path.name}") != ADR:
                bad.append(f"_project/adr/{path.name}: имя не `<adr-id>.md` → formats/adr.md")
            else:
                adrs.append((path.stem, self._parser.parse(path.read_text(encoding="utf-8"))))

        return adrs, bad

    def active_adrs(self, main: list[tuple[str, Document]],
                    feature: list[tuple[str, Document]]) -> set[str]:
        """ID действующих ADR после переноса ADR фичи."""
        replaced = {s for _, doc in feature
                    for s in self._idents.prop_idents(doc.header.prop(REPLACES) if doc.header else None)}

        return {slug for slug, _ in main if slug not in replaced} | {slug for slug, _ in feature}
