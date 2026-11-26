"""Варианты запросов delta с отдельным набором полей для каждого действия."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

from ...core.models.common.builtins import ChangeKind
from ...core.models.formats.creation import PartInput
from ...core.models.syntax import PartSyntax, PropertySyntax
from .errors import OperationError


def _require_data(data: object) -> None:
    if not isinstance(data, PartInput):
        raise OperationError("author.input", "ADDED/MODIFIED requires part data")


def _require_identifier(identifier: object) -> None:
    if not isinstance(identifier, str) or not identifier:
        raise OperationError("author.input", "An existing-object change requires an ID")


@dataclass(frozen=True)
class AddDeltaInput:
    """Добавление нового объекта; ID выдаёт фабрика по указанной схеме."""

    # Путь результата относительно main; не физический путь файла delta.
    path: str
    # Формат знаний, по схеме которого будет создан объект.
    format: str
    # Содержательные данные, из которых фабрика соберёт отдельный AST.
    data: PartInput
    # Метка адресуемой части в схеме формата.
    label: str = "Header"
    # ID ближайшего адресуемого родителя; None для нового документа.
    parent: str | None = None
    # Служебный вид действия; общий для всех экземпляров этого варианта.
    change: ClassVar[ChangeKind] = ChangeKind.ADDED

    def __post_init__(self) -> None:
        _require_data(self.data)

        if not isinstance(self.format, str) or not self.format:
            raise OperationError("author.format", "ADDED requires a knowledge format")


@dataclass(frozen=True)
class ModifyDeltaInput:
    """Замена собственного содержимого существующего объекта с сохранением ID."""

    # Путь результата относительно main; не физический путь файла delta.
    path: str | None
    # ID существующей цели операции.
    identifier: str
    # Содержательные данные, из которых фабрика соберёт отдельный AST.
    data: PartInput | PartSyntax[PropertySyntax]
    # ID ближайшего адресуемого родителя; None сохраняет текущего.
    parent: str | None = None
    # Проверка формата существующей цели; None выводит формат из объекта.
    format: str | None = None
    # Служебный вид действия; общий для всех экземпляров этого варианта.
    change: ClassVar[ChangeKind] = ChangeKind.MODIFIED

    def __post_init__(self) -> None:
        _require_identifier(self.identifier)
        if not isinstance(self.data, PartSyntax):
            _require_data(self.data)


@dataclass(frozen=True)
class MoveDeltaInput:
    """Перенос объекта без замены собственного содержимого."""

    # Путь результата относительно main; не физический путь файла delta.
    path: str | None
    # ID существующей цели операции.
    identifier: str
    # ID ближайшего адресуемого родителя; None сохраняет текущего.
    parent: str | None = None
    # Проверка формата существующей цели; None выводит формат из объекта.
    format: str | None = None
    # Служебный вид действия; общий для всех экземпляров этого варианта.
    change: ClassVar[ChangeKind] = ChangeKind.MOVE

    def __post_init__(self) -> None:
        _require_identifier(self.identifier)


@dataclass(frozen=True)
class RemoveDeltaInput:
    """Удаление объекта и оставшихся внутри него потомков."""

    # Путь результата относительно main; не физический путь файла delta.
    path: str | None
    # ID существующей цели операции.
    identifier: str
    # ID ближайшего адресуемого родителя; None сохраняет текущего.
    parent: str | None = None
    # Проверка формата существующей цели; None выводит формат из объекта.
    format: str | None = None
    # Служебный вид действия; общий для всех экземпляров этого варианта.
    change: ClassVar[ChangeKind] = ChangeKind.REMOVED

    def __post_init__(self) -> None:
        _require_identifier(self.identifier)


@dataclass(frozen=True)
class DropDeltaInput:
    """Убрать черновую запись из delta, сохранив объект в исходном main."""

    identifier: str
    change: ClassVar[str] = "DROP"

    def __post_init__(self) -> None:
        _require_identifier(self.identifier)


DeltaChangeInput = AddDeltaInput | ModifyDeltaInput | MoveDeltaInput | RemoveDeltaInput | DropDeltaInput
