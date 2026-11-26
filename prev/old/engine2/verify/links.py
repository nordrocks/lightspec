"""Исходящие ссылки spec/plan: отдельный проход по тому же индексу. docs/engine2.md,
«Потоки».

Фича узлами индекса не становится: ссылки из spec.md и plan.md резолвятся по индексу
мира (сшитые main±delta + testrun), плюс проверка фич из «Base:» шапки spec.
Остальные проверки links.py старого движка — правилами links.rules.md: ref-resolves,
contracts-refs, delta-scenario, delta-doc — дубли здесь не живут.
"""

from __future__ import annotations

from ..core.document import Document
from ..registries.ports import IdentifiersPort
from .facts import Index
from .refs import RefScanner

SEE_ADR = " → formats/adr.md"


class DocLinks:
    """Исходящие ссылки spec/plan. Идентификаторы и сканер — в конструкторе."""

    def __init__(self, idents: IdentifiersPort, scanner: RefScanner) -> None:
        self._idents = idents
        self._scanner = scanner

    def check_ref(self, ref, index: Index, adrs: set[str] | None = None,
                  features: set[str] | None = None) -> str | None:
        """Ссылка ведёт на узел. adrs или features None — эти ссылки не проверяются."""
        if ref.kind == "adr":
            err = None if adrs is None or any(n.name == ref.ident for n in index.by_name.get(ref.ident, []) if n.entity == "adr") \
                else f"нет действующего ADR {ref.ident}{SEE_ADR}"
        elif ref.kind == "doc":
            err = None if index.resolve(ref) else f"нет документации {ref.ident}.md"
        elif ref.kind == "feature":
            err = None if features is None or any(n.entity == "feature" for n in index.by_name.get(ref.ident, [])) \
                else f"нет фичи {ref.ident}"
        else:
            err = None if index.resolve(ref) else (f"нет требования {ref.ident}" if ref.kind == "req"
                                                   else f"нет элемента {ref.ident}")

        return err and f"висячая ссылка — {err}"

    def doc_problems(self, name: str, doc: Document, index: Index,
                     adrs: set[str] | None = None, features: set[str] | None = None) -> list[str]:
        """Ссылки в тексте spec или plan и фичи из «Base:»."""
        out = [f"{name}: {err}" for r in self._scanner.text_refs(doc)
               if (err := self.check_ref(r, index, adrs, features))]
        based = self._idents.prop_idents(doc.header.prop("Base")) if doc.header else []

        return out + [f"{name}: «Base:» — нет фичи {f}" for f in based
                      if self._idents.is_ident("feature-id", f) and f not in (features or ())]
