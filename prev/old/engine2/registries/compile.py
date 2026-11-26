"""Сборка реестров из docs: идентификаторы, сущности, схемы.

Источники — распределённые, владелец объявляет сам: formats/idents.md (идентификаторы),
formats/entities.md (сущности: роль, вид ссылки Ref, идентификатор Id, путь, формат),
«Registry» форматов. Значения enum живут в тех же строках свойств. Ручные копии
этих данных в коде не хранятся.

Компиляция — RegistryFactory: компиляторы цепочкой, зависимости через конструктор.
Глобального синглтона нет: сборку делает корень композиции (app/engine.py) или тест.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..core.syntax import Parser
from .entities import Entities, EntitiesCompiler
from .format_decl import FormatReader
from .idents import Identifiers, IdentifiersCompiler
from .schemas import Schemas, SchemasCompiler


@dataclass(frozen=True)
class Registries:
    """Скомпилированные реестры (неизменяемые данные для вьюх-сервисов)."""

    idents: Identifiers
    entities: Entities
    schemas: Schemas

    @property
    def ref_format(self) -> dict[str, tuple[str, ...]]:
        """Вид ссылки → имена идентификаторов его форм (doc: — две формы)."""
        return self.entities.ref_format


class RegistryFactory:
    """Собирает реестры из skills-доков. Компилятору — готовая читалка FormatReader
    его файла; Parser и пути — здесь.
    """

    def __init__(self, skills: Path) -> None:
        self._skills = skills
        self._parser = Parser()

    def build(self) -> Registries:
        formats = self._skills / "formats"
        idents = IdentifiersCompiler(
            FormatReader(self._parser, formats / "idents.md", "formats/idents.md")).compile()
        entities = EntitiesCompiler(
            FormatReader(self._parser, formats / "entities.md", "formats/entities.md"),
            idents).compile()
        readers = {name: FormatReader(self._parser, formats / name, f"formats/{name}")
                  for name in {e.format for e in entities.by_name.values() if e.format}}
        schemas = SchemasCompiler(
            readers,
            idents, entities).compile()

        return Registries(idents, entities, schemas)
