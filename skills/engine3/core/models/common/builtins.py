"""Единственный источник встроенных перечислений движка."""

from __future__ import annotations

from enum import Enum
from typing import Final, Mapping


# Имена служебных свойств едины для схем, delta и сборки рабочих состояний.
# Это именно запись в документе; имена полей Python от неё не зависят.
CHANGE_PROPERTY: Final = "Change"
PARENT_PROPERTY: Final = "Parent"
PREVIOUS_PROPERTY: Final = "Previous"
SOURCE_PROPERTY: Final = "Source"

# Поля операции удаляются при выводе main. Source остаётся частью собственной версии.
DELTA_OPERATION_PROPERTIES: Final = frozenset({
    CHANGE_PROPERTY, PARENT_PROPERTY, PREVIOUS_PROPERTY,
})
# Создание delta заполняет все эти поля само и запрещает передавать их в PartInput.
DELTA_SERVICE_PROPERTIES: Final = DELTA_OPERATION_PROPERTIES | {SOURCE_PROPERTY}


class EngineStringEnum(str, Enum):
    """Строковые значения протокола с одинаковым выводом в Python 3.10 и новее.

    При подстановке в Markdown возвращается сама запись значения,
    например ADDED, без имени класса перечисления.
    """

    def __str__(self) -> str:
        """Вернуть внешнюю запись значения для текста и сообщений."""
        return str.__str__(self)


class ChangeKind(EngineStringEnum):
    """Виды действий delta над собственными версиями объектов."""

    ADDED = "ADDED"
    MODIFIED = "MODIFIED"
    MOVE = "MOVE"
    REMOVED = "REMOVED"


class Route(EngineStringEnum):
    """Маршруты процесса: полный либо быстрый без отдельного согласования spec."""

    FULL = "full"
    QUICK = "quick"


class Stage(EngineStringEnum):
    """Стадии фичи от черновика до завершения и помещения в архив."""

    DRAFT = "DRAFT"
    SPEC_APPROVED = "SPEC_APPROVED"
    PLAN_APPROVED = "PLAN_APPROVED"
    IMPLEMENTED = "IMPLEMENTED"
    CLOSED = "CLOSED"


# Registry ссылается на engine.change/stage/route. Объявления этих enum
# принадлежат движку; прикладные статусы задач и проверок задают сами форматы.
ENGINE_TYPES: Mapping[str, type[Enum]] = {"change": ChangeKind, "stage": Stage, "route": Route}
