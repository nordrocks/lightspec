"""Дискретный термостат с сохранением предыдущего состояния внутри полосы."""

from .model import Thermostat


def heater_state(thermostat: Thermostat | None, temperature_c: float, previous: bool) -> bool:
    if thermostat is None:
        return previous
    if temperature_c <= thermostat.lower_c:
        return True
    if temperature_c >= thermostat.upper_c:
        return False
    return previous
