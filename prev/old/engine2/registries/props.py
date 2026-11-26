"""Свойства: пины движка и проверка значений по типам из «Registry» форматов.

Пины — литералы механики движка (не копии таблиц docs): тройка изменения
delta и её значения зафиксированы кодом, форматы декларируют их же — расхождение
докларации и пина ловится компилятором схем. Всё остальное — производное:
имена свойств, enum'ы и свойства-ссылки читаются из Registries, ручных копий нет.
"""

from __future__ import annotations

from .compile import Registries

CHANGE = "Change"
SOURCE = "Source"
REASON = "Reason"
NONE = "None"
ACTIONS = ("ADDED", "MODIFIED", "REMOVED")  # порядок — порядок в сообщениях

SEE_SYNTAX = " → syntax.md"
SEE_PROPS = " → syntax.md, «Свойства»"


class PropsView:
    """Значения свойств по Checker их объявления: ссылки — вид и правило, enum —
    значения.
    """

    def __init__(self, registries: Registries, idents: IdentifiersView) -> None:
        self._names = registries.schemas.names
        self._idents = idents

    def value_errors(self, where: str, name: str, value: str) -> list[str]:
        checker = self._names.get(name)

        if checker is None:
            return []

        if checker.kind in ("ref", "ref_list"):
            return self._ref_errors(where, name, value, checker.kinds)

        if checker.kind == "enum":
            allowed = checker.values

            if allowed and value not in allowed:
                return [f"{where}: «{name}: {value}» — не из {', '.join(allowed)}{SEE_PROPS}"]

        return []

    def _ref_errors(self, where: str, name: str, value: str, ref_kinds: tuple[str, ...]) -> list[str]:
        """Значение свойства со ссылками: только ссылки его видов, идентификаторы по
        правилу.
        """
        out: list[str] = []

        for item in self._idents.split_list(value):
            kind, sep, ident = item.partition(":")

            if not sep or kind not in ref_kinds:
                out.append(f"{where}: «{name}: {item}» — нужна ссылка {' или '.join(k + ':' for k in ref_kinds)}"
                           f"{SEE_PROPS}")
            else:
                for ident_name in self._idents.ref_format.get(kind, ()):
                    if self._idents.is_ident(self._idents.by_name[ident_name], ident):
                        break
                else:
                    out.append(f"{where}: «{name}: {item}» — идентификатор не по правилу{SEE_SYNTAX}")

        return out
