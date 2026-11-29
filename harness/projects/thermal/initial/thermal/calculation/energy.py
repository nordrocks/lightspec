"""Одна секунда постоянной мощности; входное состояние не изменяется."""

import math

from ..domain.model import PlantState, Vessel


def advance(vessels: tuple[Vessel, ...], state: PlantState) -> PlantState:
    temperatures = {}
    supplied = {}
    removed = {}
    for vessel in vessels:
        identifier = vessel.identifier
        power = float(vessel.heater_w) if state.heaters_on[identifier] else 0.0
        load = state.loads_w[identifier]
        temperatures[identifier] = state.temperatures_c[identifier] + (power - load) / vessel.capacity_j_per_k
        supplied[identifier] = state.supplied_j[identifier] + power
        removed[identifier] = state.removed_j[identifier] + load
        if not all(math.isfinite(value) for value in (temperatures[identifier], supplied[identifier], removed[identifier])):
            raise ArithmeticError(f"Non-finite result for vessel {identifier}")
    return PlantState(state.time_seconds + 1, temperatures, dict(state.heaters_on),
                      dict(state.loads_w), supplied, removed)
