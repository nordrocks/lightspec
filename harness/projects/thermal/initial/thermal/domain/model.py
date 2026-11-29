"""Параметры ёмкостей и полное рабочее состояние исходной установки."""

from dataclasses import dataclass
import math


def number(value: object, name: str, *, positive: bool = False, nonnegative: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number")
    try:
        finite = math.isfinite(value)
    except OverflowError:
        finite = False
    if not finite or (positive and value <= 0) or (nonnegative and value < 0):
        raise ValueError(f"{name} is outside its permitted range")
    return float(value)


def integer(value: object, name: str, *, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}")
    return value


@dataclass(frozen=True)
class Thermostat:
    lower_c: float
    upper_c: float

    def __post_init__(self):
        number(self.lower_c, "thermostat.lower_c")
        number(self.upper_c, "thermostat.upper_c")
        if self.lower_c >= self.upper_c:
            raise ValueError("thermostat.lower_c must be less than upper_c")


@dataclass(frozen=True)
class Vessel:
    identifier: str
    capacity_j_per_k: float
    initial_c: float
    heater_w: float
    load_w: float = 0.0
    initially_on: bool = False
    thermostat: Thermostat | None = None

    def __post_init__(self):
        if not isinstance(self.identifier, str) or not self.identifier or self.identifier.strip() != self.identifier:
            raise ValueError("vessel.id must be a nonempty identifier without surrounding whitespace")
        number(self.capacity_j_per_k, "capacity_j_per_k", positive=True)
        number(self.initial_c, "initial_c")
        number(self.heater_w, "heater_w", nonnegative=True)
        number(self.load_w, "load_w", nonnegative=True)
        if type(self.initially_on) is not bool:
            raise ValueError("initially_on must be boolean")
        if self.thermostat is not None and not isinstance(self.thermostat, Thermostat):
            raise ValueError("thermostat must be a Thermostat")


@dataclass
class PlantState:
    time_seconds: int
    temperatures_c: dict[str, float]
    heaters_on: dict[str, bool]
    loads_w: dict[str, float]
    supplied_j: dict[str, float]
    removed_j: dict[str, float]

    @classmethod
    def initial(cls, vessels: tuple[Vessel, ...]):
        return cls(0, {v.identifier: float(v.initial_c) for v in vessels},
                   {v.identifier: v.initially_on for v in vessels},
                   {v.identifier: float(v.load_w) for v in vessels},
                   {v.identifier: 0.0 for v in vessels}, {v.identifier: 0.0 for v in vessels})
