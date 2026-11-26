"""Shared service data; independent of the engine composition root."""

from __future__ import annotations

from dataclasses import dataclass

from ..model.history import History
from ..model.merge import Stitcher
from ..model.write import MainWriter
from ..registries.ports import EntitiesPort, IdentifiersPort, PathsPort, PropsPort, SchemasPort
from ..schema.form import Form
from ..schema.semantics import Semantics
from ..verify.facts import IndexBuilder
from ..verify.links import DocLinks
from ..verify.refs import RefScanner
from ..verify.rules import Rules
from .feature import FeatureLoader


@dataclass
class Services:
    """Сервисы движка, собранные из реестров. Поля — порты и классы слоёв."""

    idents: IdentifiersPort
    entities: EntitiesPort
    paths: PathsPort
    schemas: SchemasPort
    props: PropsPort
    form: Form
    semantics: Semantics
    facts: IndexBuilder
    scanner: RefScanner
    doc_links: DocLinks
    rules: Rules
    stitcher: Stitcher
    writer: MainWriter
    history: History
    features: FeatureLoader
