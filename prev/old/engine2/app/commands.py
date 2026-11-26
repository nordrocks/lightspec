"""Переходы статусов: проверки условий из rules.md, «Условия переходов», и вливание.

Порядок: форма spec, plan и delta → main до и после delta → связи. Форма с нарушениями —
связи не проверяются: delta нельзя наложить на main без ложных нарушений. Нарушения,
которые есть в main и без delta, — предупреждения: переход они не блокируют.

Критерий слоя (docs/engine2.md, «Границы системы»): читает деревья/индекс — правило
(verify/), читает мир вокруг (папки, mtime, git) — код команд (app/). Все зависимости
команд — сервисы из Services, переданные один раз в конструктор.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING

from ..core.document import Document
from ..model.merge import World
from ..registries.entities import EntityDelta, EntityRole
from ..registries.props import ACTIONS, CHANGE, NONE, REASON, SOURCE
from ..schema.form import SEE_PLAN
from .feature import ADR, HEADER, REPLACES, Feature, OWNERS
from .report import Report

if TYPE_CHECKING:
    from .services import Services

QUESTIONS = "Open questions"
SEE_DELTA = " → formats/delta.md"
# ADR — сущность с частью-файлом: в форму main он не входит (перенос при записи).
SPEC_ENTITIES = frozenset(OWNERS["spec"])


class Commands:
    """Команды check-spec/check-plan/sync. Сервисы — один раз в конструкторе."""

    def __init__(self, services: Services) -> None:
        self._s = services
        self._feature_ref = re.compile(r"feature:" + services.idents.by_name["feature-id"].rx)
        # Форма main: сущности с частями-файлами в main (roles из entities.md, не пин).
        self._main_part_entities = frozenset(
            entity for entity, role in services.entities.roles.items()
            if role == EntityRole.MAIN and services.entities.delta.get(entity) == EntityDelta.PARTS.value)

    # --- форма ---

    def questions(self, feature: Feature, plan: bool = False) -> list[str]:
        """Пункты списка в блоке «Открытые вопросы» spec или plan."""
        src = feature.plan if plan else feature.spec

        if src is None:
            return []

        block = next((b for b in src.doc.blocks if b.title == QUESTIONS), None)

        if block is None:
            return []

        return [f"открытый вопрос {'plan' if plan else 'spec'}: {line[2:].strip()}"
                for line in block.body_text() if line.startswith("- ")]

    def delta_form(self, feature: Feature) -> list[str]:
        """Пути и синтаксис файлов delta/, свойства изменения и их сочетания."""
        out = list(feature.bad)

        for src in feature.delta:
            out += self._s.form.syntax(f"delta/{src.loc.main_rel}", src.doc)

        keys = set()

        for c in feature.changes:
            where = f"delta/{c.file}, {c.name}"
            names = [p.name for p in c.part.props]

            if names[:3] != [CHANGE, SOURCE, REASON]:
                out.append(f"{where}: первые свойства не «{CHANGE}:», «{SOURCE}:», «{REASON}:»{SEE_DELTA}")
                continue

            action, source, reason = c.part.prop(CHANGE), c.part.prop(SOURCE), c.part.prop(REASON)

            if action not in ACTIONS:
                out.append(f"{where}: «{CHANGE}: {action}» не из {', '.join(ACTIONS)}{SEE_DELTA}")
                continue

            if action == "ADDED" and source != NONE:
                out.append(f"{where}: у ADDED «{SOURCE}: {NONE}»{SEE_DELTA}")

            if action != "ADDED" and not re.fullmatch(self._feature_ref, source or ""):
                out.append(f"{where}: «{SOURCE}:» не `feature:<feature-id>` — значение из блока в main{SEE_DELTA}")

            if action == "REMOVED" and reason == NONE:
                out.append(f"{where}: у REMOVED «{REASON}:» — почему часть удаляется{SEE_DELTA}")

            if action != "REMOVED" and reason != NONE:
                out.append(f"{where}: «{REASON}:» — только у REMOVED, здесь {NONE}{SEE_DELTA}")

            if action == "REMOVED" and (any(b.text.strip() for b in c.part.body) or c.part.sections):
                out.append(f"{where}: у REMOVED после свойств изменения ничего нет{SEE_DELTA}")

            if c.entity == ADR and action != "ADDED":
                out.append(f"{where}: ADR — только ADDED, замена — «{REPLACES}:» → formats/adr.md")

            if names.count(SOURCE) > 1:
                out.append(f"{where}: второй «{SOURCE}:» — в main его ставит вливание")

            if (c.file, c.name) in keys:
                out.append(f"{where}: вторая часть на блок {c.name}")

            keys.add((c.file, c.name))

        return out

    def spec_form(self, feature: Feature) -> list[str]:
        """Открытые вопросы, форма spec и delta."""
        spec = feature.spec

        return (self.questions(feature)
                + self._s.form.check("spec.md", spec.doc, "spec", self._s.paths.bind(spec.loc))
                + self.delta_form(feature))

    def plan_form(self, feature: Feature) -> list[str]:
        """Форма plan, «Implements:» и «Docs:» задач против delta, открытые вопросы
        plan.
        """
        if feature.plan is None:
            return [f"нет plan.md{SEE_PLAN}"]

        out = self._s.form.check("plan.md", feature.plan.doc, "plan",
                                 self._s.paths.bind(feature.plan.loc))
        changed = {c.name for c in feature.owned("spec") if c.name != HEADER}
        done = {i for t in self._s.form.tasks(feature.plan.doc)
                for i in self._s.idents.prop_idents(t.prop("Implements"))}
        out += [f"plan: часть {n} из delta/ не в «Implements:» ни одной задачи{SEE_PLAN}"
                for n in sorted(changed - done)]
        out += [f"plan: «Implements: {n}» — такой части нет в delta/ требований и контрактов{SEE_PLAN}"
                for n in sorted(done - changed)]
        docs = {c.file.removesuffix(".md") for c in feature.changes
                if c.entity in self._s.entities.doc_entities()}
        described = {i for t in self._s.form.tasks(feature.plan.doc)
                     for i in self._s.idents.prop_idents(t.prop("Docs"))}
        out += [f"plan: файл delta/{n}.md не в «Docs:» ни одной задачи{SEE_PLAN}"
                for n in sorted(docs - described)]
        out += [f"plan: «Docs: doc:{n}» — такого файла нет в delta/ документации{SEE_PLAN}"
                for n in sorted(described - docs)]

        return out + self.questions(feature, plan=True)

    # --- main до и после delta ---

    def main_form(self, world: World, entities: frozenset[str]) -> list[str]:
        """Форма файлов main сущностей: синтаксис и схема. Пустые (весь файл в
        призраках) — пропуск.
        """
        out = []

        for rel, doc in sorted(world.docs.items()):
            entity = self._s.paths.main_entity(rel)

            if entity in entities and any(p.emit for p in doc.parts):
                out += self._s.form.check(rel, doc, entity, self._s.paths.main_bind(rel), lines=False)

        return out

    def unique_requirements(self, world: World) -> list[str]:
        """ID требования уникален в домене: syntax.md, «Схема сущности»."""
        seen: dict[str, str] = {}
        out = []
        schema = self._s.schemas.load("requirements")

        for rel in sorted(world.docs):
            if self._s.paths.main_entity(rel) != "requirements":
                continue

            for b in world.docs[rel].blocks:
                key = rel.split("/")[0] + "/" + schema.block_name(b.title)

                if key in seen and seen[key] != rel:
                    out.append(f"{rel}, {schema.block_name(b.title)}: ID уже есть в {seen[key]}")

                seen.setdefault(key, rel)

        return out

    def stitch_all(self, root: Path, feature: Feature) -> tuple[World, list[str]]:
        """Мир main с наложенной delta и конфликтами наложения."""
        world, bad = self._s.stitcher.load_world(root)
        conflicts = list(bad)

        for src in feature.delta:
            if src.loc.entity == ADR:
                continue

            conflicts += self._s.stitcher.stitch(world, src.loc.main_rel, src.doc, feature.slug)

        return world, conflicts

    @staticmethod
    def split(before: list[str], after: list[str]) -> tuple[list[str], list[str]]:
        """Нарушения после delta: новые и те, что уже были в main."""
        old = set(before)

        return [p for p in after if p not in old], [p for p in after if p in old]

    # --- команды ---

    def check_spec(self, feature: Feature, report: Report) -> None:
        """draft → approved."""
        problems = self.spec_form(feature)

        if feature.status == "done":
            problems.insert(0, "spec в done не меняется → новая spec со ссылкой на эту")

        if problems:
            report.result("форма spec (целостность не проверялась)", problems)

        root = feature.specs / "main"
        features = tuple(sorted(self._s.features.names(feature.specs)))
        adrs, _ = self._s.features.main_adrs(root)
        slugs = self._s.features.active_adrs(adrs, feature.adrs)

        before_world, _ = self._s.stitcher.load_world(root)
        before = self.main_form(before_world, SPEC_ENTITIES) + self.unique_requirements(before_world)
        before += self._s.rules.verify(before_world, adrs=tuple(a for a, _ in adrs), features=features)
        after, conflicts = self.stitch_all(root, feature)
        current = self.main_form(after, SPEC_ENTITIES) + self.unique_requirements(after)
        current += self._s.rules.verify(after, plan=feature.plan.doc if feature.plan else None,
                                        testrun=feature.testrun.doc if feature.testrun else None,
                                        adrs=tuple(slugs), features=features)
        new, old = self.split(before, current)
        problems = new + conflicts + self._s.doc_links.doc_problems(
            "spec", feature.spec.doc, self._s.facts.build(after),
            adrs=slugs, features=set(features))
        report.changes("spec", feature.owned("spec"))
        report.result("spec", problems, old)

    def sync_status(self, feature: Feature) -> list[str]:
        """Статус и папка фичи перед вливанием, отметки задач, свежесть прогона."""
        out = []

        if feature.folder.parent.name != "new":
            out.append("папка фичи не в specs/new/")
        elif (feature.specs / "archive" / feature.slug).exists():
            out.append(f"archive/{feature.slug} уже есть")

        # done в new/ — вливание прервалось после «Status: done», до переноса папки
        if feature.status != "implementing" and not (feature.status == "done" and feature.folder.parent.name == "new"):
            out.append(f"spec в {feature.status}: вливать можно только из implementing")

        empty = Document(None, [], [])
        tasks = self._s.form.tasks(feature.plan.doc if feature.plan else empty)

        for task in tasks:
            m = self._s.form.task.match(task.title)

            if m and m.group(1) != "x":
                out.append(f"задача {m.group(2)} не отмечена → sdd-apply")

        tested = [t for t in tasks if t.prop("Tests") == "auto"]

        if tested:
            if feature.testrun is None:
                out.append("задачи с «Tests: auto» есть, а testrun.md нет → sdd-apply: прогони тесты")
            elif feature.plan and feature.testrun.path.stat().st_mtime < feature.plan.path.stat().st_mtime:
                out.append("testrun.md старше plan.md → после последней правки плана прогон не перезаписывался")

        return out

    def check_adrs(self, feature: Feature, main: list[tuple[str, Document]]) -> list[str]:
        """ADR фичи: форма и «Replaces:» на действующие ADR."""
        out = []
        by_slug = {slug: doc for slug, doc in main}

        for slug, doc in feature.adrs:
            where = f"delta/_project/adr/{slug}.md"

            if not doc.problems:
                out += self._s.form.check(where, doc, ADR, {})

            replaces = self._s.idents.prop_idents(doc.header.prop(REPLACES) if doc.header else None)

            for target in replaces:
                if target not in by_slug:
                    out.append(f"{where}: «{REPLACES}: {target}» — нет действующего ADR с таким `<adr-id>`"
                               " → formats/adr.md")

            if slug in by_slug and slug not in replaces:
                out.append(f"{where}: `<adr-id>` уже у действующего {slug}.md."
                           f" Другой `<adr-id>` или «{REPLACES}: adr:{slug}» → formats/adr.md")

        return out

    def docs_warnings(self, feature: Feature) -> list[str]:
        """Требования изменены, а документация того же поддомена в delta не тронута —
        проверь глазами.

        В язык правил не выразилось: связь requirements → domain-docs — по имени
        файла-пары, а джойн по имени узла её не берёт. Живёт кодом команд, как и раньше.
        """
        files = {c.file for c in feature.changes if c.entity == "domain-docs"}

        return sorted({
            f"{c.file}: требования изменены, а {doc} в delta нет — проверь, не устарела ли документация"
            " → rules.md, «Обязательные связи»"
            for c in feature.changes
            if c.entity == "requirements" and (doc := c.file.removesuffix("-requirements.md") + ".md") not in files
        })

    def check_plan(self, feature: Feature, report: Report, sync: bool = False) -> None:
        """approved → planned: только проверки. sync — implementing → done: проверки,
        затем вливание.
        """
        title = "вливание отменено, ничего не менялось" if sync else "проверка перед вливанием"

        if sync:
            problems = self.sync_status(feature)
        elif feature.status not in ("approved", "planned", "implementing"):
            problems = [f"spec в {feature.status}: проверка нужна в approved, planned или implementing"]
        else:
            problems = []

        root = feature.specs / "main"
        _, conflicts = self.stitch_all(root, feature)
        adrs, bad_names = self._s.features.main_adrs(root)
        problems += self.spec_form(feature) + self.plan_form(feature)
        problems += conflicts + bad_names
        problems += self.check_adrs(feature, adrs)

        if problems:
            report.result(title, problems)

        features = tuple(sorted(self._s.features.names(feature.specs)))
        old_slugs = tuple(slug for slug, _ in adrs)
        slugs = self._s.features.active_adrs(adrs, feature.adrs)
        before_world, _ = self._s.stitcher.load_world(root)
        baseline = self.main_form(before_world, self._main_part_entities)
        baseline += self._s.rules.verify(before_world, adrs=old_slugs, features=features)
        after, _ = self.stitch_all(root, feature)
        current = self.main_form(after, self._main_part_entities)
        current += self._s.rules.verify(after, plan=feature.plan.doc if feature.plan else None,
                                        testrun=feature.testrun.doc if feature.testrun else None,
                                        adrs=tuple(slugs), features=features)
        new, old = self.split(baseline, current)
        problems = new

        for name, doc in (("spec", feature.spec.doc), ("plan", feature.plan.doc if feature.plan else None)):
            if doc is not None:
                problems += self._s.doc_links.doc_problems(name, doc, self._s.facts.build(after),
                                                           adrs=slugs, features=set(features))

        report.notice("документация", self.docs_warnings(feature))

        if not sync:
            report.changes("plan", feature.owned("plan"))
            report.result(title, problems, old)

            return

        if problems:
            report.result(title, problems, old)

        report.old("вливание", old)
        log = self._s.writer.write_main(after, root) + self._s.writer.transfer_adrs(root, feature.adrs, feature.slug)
        self.set_status(feature.spec.path, "done")
        archive = feature.specs / "archive" / feature.slug
        archive.parent.mkdir(exist_ok=True)
        feature.folder.rename(archive)
        log += ["Status: done", f"фича перенесена: archive/{feature.slug}"]

        for line in log:
            print(line)

        print("вливание: OK")

    @staticmethod
    def set_status(path: Path, status: str) -> None:
        text = path.read_text(encoding="utf-8")
        path.write_text(re.sub(r"(?m)^Status: .*$", f"Status: {status}", text, count=1), encoding="utf-8")
