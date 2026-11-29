"""События одного момента исполняются в порядке исходного списка."""

from dataclasses import dataclass

from ..domain.model import PlantState, integer, number


@dataclass(frozen=True)
class Event:
    at: int
    vessel: str
    kind: str
    value: float | bool

    def __post_init__(self):
        integer(self.at, "event.at")
        if not isinstance(self.vessel, str) or not self.vessel:
            raise ValueError("event.vessel must be a nonempty identifier")
        if self.kind == "set_heater":
            if type(self.value) is not bool:
                raise ValueError("set_heater requires a boolean value")
        elif self.kind == "set_load":
            number(self.value, "set_load.value", nonnegative=True)
        else:
            raise ValueError(f"Unknown event kind: {self.kind}")


def event_queue(events: tuple[Event, ...]) -> dict[int, tuple[Event, ...]]:
    groups: dict[int, list[Event]] = {}
    for event in events:
        groups.setdefault(event.at, []).append(event)
    return {at: tuple(group) for at, group in groups.items()}


def apply(events: tuple[Event, ...], state: PlantState) -> list[dict[str, object]]:
    records = []
    for event in events:
        if event.kind == "set_heater":
            state.heaters_on[event.vessel] = bool(event.value)
        else:
            state.loads_w[event.vessel] = float(event.value)
        records.append({"at": state.time_seconds, "vessel": event.vessel,
                        "kind": event.kind, "value": event.value})
    return records
