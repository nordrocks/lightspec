"""Ссылки в дереве: syntax.md, «Поиск ссылок».

Свойства со ссылками читаются целиком (IdentifiersPort.prop_idents). Остальные свойства
и тело вне fence — поиском по строке. Заголовки и fence не читаются.
"""

from __future__ import annotations

from ..core.document import Document, Part
from ..registries.ports import IdentifiersPort, Ref, SchemasPort


class RefScanner:
    """Ссылки в тексте дерева. Свойства-ссылки — из реестра (schemas.ref_props)."""

    def __init__(self, schemas: SchemasPort, idents: IdentifiersPort) -> None:
        self._ref_props = schemas.ref_props
        self._idents = idents

    def part_text_refs(self, part: Part) -> list[Ref]:
        """Ссылки в тексте части и её разделов."""
        out = [r for p in part.props if p.name not in self._ref_props
               for r in self._idents.find_refs(p.value)]
        out += [r for line in part.body_text() for r in self._idents.find_refs(line)]

        return out + [r for s in part.sections for r in self.part_text_refs(s)]

    def text_refs(self, doc: Document) -> list[Ref]:
        return [r for part in doc.parts for r in self.part_text_refs(part)]
