"""Сборка движка: композиция сервисов из skills-доков.

Engine — корень композиции: по папке skills/ собирает реестры (registries) и
сервисы слоёв, каждый получает зависимости через конструктор. CLI и тесты берут
готовые сервисы; подмена (фейковые реестры, другие пути) — через конструкторы.
"""

from __future__ import annotations

from pathlib import Path

from ..model.history import History
from ..model.merge import Stitcher
from ..model.write import MainWriter
from ..registries.compile import RegistryFactory
from ..registries.props import PropsView
from ..registries.views import EntitiesView, IdentifiersView, PathsView, SchemasView
from ..schema.form import Form
from ..schema.semantics import Semantics
from ..verify.facts import IndexBuilder
from ..verify.links import DocLinks
from ..verify.refs import RefScanner
from ..verify.rules import Rules
from .commands import Commands
from .feature import FeatureLoader
from .services import Services

SKILLS = Path(__file__).resolve().parent.parent.parent


class Engine:
    """Собирает Services из папки skills/ и команды поверх них."""

    def __init__(self, skills: Path = SKILLS) -> None:
        registries = RegistryFactory(skills).build()
        idents = IdentifiersView(registries)
        entities = EntitiesView(registries)
        paths = PathsView(entities, idents)
        schemas = SchemasView(registries)
        props = PropsView(registries, idents)
        semantics = Semantics(idents, props)
        form = Form(schemas, idents, semantics)
        facts = IndexBuilder(paths, schemas, idents, entities)
        scanner = RefScanner(schemas, idents)
        doc_links = DocLinks(idents, scanner)
        rules = Rules(schemas, skills / "rules" / "links.rules.md", facts)
        stitcher = Stitcher(paths, schemas)
        writer = MainWriter(idents)
        history = History(paths, schemas, stitcher)
        features = FeatureLoader(paths, schemas, idents)
        self.services = Services(idents, entities, paths, schemas, props, form, semantics,
                                 facts, scanner, doc_links, rules, stitcher, writer,
                                 history, features)
        self.commands = Commands(self.services)
