"""Порядок шага: команды → управление → наблюдение → энергетический баланс."""

from dataclasses import dataclass

from ..calculation.energy import advance
from ..domain.control import heater_state
from ..domain.model import PlantState, Vessel, integer
from ..scheduling.events import Event, apply, event_queue


@dataclass(frozen=True)
class Experiment:
    vessels: tuple[Vessel, ...]
    duration_seconds: int
    sample_every_seconds: int = 1
    events: tuple[Event, ...] = ()

    def __post_init__(self):
        integer(self.duration_seconds, "duration_seconds", minimum=1)
        integer(self.sample_every_seconds, "sample_every_seconds", minimum=1)
        if not self.vessels or any(not isinstance(v, Vessel) for v in self.vessels):
            raise ValueError("vessels must contain Vessel objects")
        by_id = {v.identifier: v for v in self.vessels}
        if len(by_id) != len(self.vessels):
            raise ValueError("Vessel identifiers must be unique")
        for event in self.events:
            if not isinstance(event, Event) or event.vessel not in by_id:
                raise ValueError("Event must reference an existing vessel")
            if event.at >= self.duration_seconds:
                raise ValueError("Events must occur before duration_seconds")
            if event.kind == "set_heater" and by_id[event.vessel].thermostat is not None:
                raise ValueError("Manual heater events are forbidden for thermostat-controlled vessels")


def observe(state: PlantState) -> dict[str, object]:
    return {"at": state.time_seconds, "temperatures_c": dict(sorted(state.temperatures_c.items())),
            "heaters_on": dict(sorted(state.heaters_on.items()))}


def run(experiment: Experiment) -> dict[str, object]:
    vessels = tuple(sorted(experiment.vessels, key=lambda vessel: vessel.identifier))
    state = PlantState.initial(vessels)
    queue = event_queue(experiment.events)
    records: list[dict[str, object]] = []
    samples = []
    for tick in range(experiment.duration_seconds):
        records.extend(apply(queue.get(tick, ()), state))
        for vessel in vessels:
            identifier = vessel.identifier
            enabled = heater_state(vessel.thermostat, state.temperatures_c[identifier], state.heaters_on[identifier])
            if enabled != state.heaters_on[identifier]:
                records.append({"at": tick, "vessel": identifier, "kind": "control", "value": enabled})
            state.heaters_on[identifier] = enabled
        if tick % experiment.sample_every_seconds == 0:
            samples.append(observe(state))
        state = advance(vessels, state)
    samples.append(observe(state))
    return {"version": 1, "duration_seconds": state.time_seconds, "samples": samples, "events": records,
            "energy_j": {identifier: {"supplied": state.supplied_j[identifier],
                                       "removed": state.removed_j[identifier]}
                         for identifier in sorted(state.temperatures_c)}}
