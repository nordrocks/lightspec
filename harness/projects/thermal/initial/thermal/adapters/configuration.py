"""Строгий формат эксперимента version=1."""

import json

from ..application.simulation import Experiment
from ..domain.model import Thermostat, Vessel
from ..scheduling.events import Event


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def fields(value, required, optional=()):
    if not isinstance(value, dict) or set(value) - set(required) - set(optional) or set(required) - set(value):
        raise ValueError(f"Expected fields {sorted(required)} with optional {sorted(optional)}")
    return value


def parse(text: str) -> Experiment:
    root = fields(json.loads(text, object_pairs_hook=unique_object),
                  ("version", "duration_seconds", "vessels"), ("sample_every_seconds", "events"))
    if type(root["version"]) is not int or root["version"] != 1:
        raise ValueError("Unsupported configuration version")
    if not isinstance(root["vessels"], list) or not isinstance(root.get("events", []), list):
        raise ValueError("vessels and events must be arrays")
    vessels = []
    for raw in root["vessels"]:
        item = fields(raw, ("id", "capacity_j_per_k", "initial_c", "heater_w"),
                      ("load_w", "initially_on", "thermostat"))
        thermostat = None
        if "thermostat" in item:
            thresholds = fields(item["thermostat"], ("lower_c", "upper_c"))
            thermostat = Thermostat(**thresholds)
        vessels.append(Vessel(item["id"], item["capacity_j_per_k"], item["initial_c"], item["heater_w"],
                              item.get("load_w", 0.0), item.get("initially_on", False), thermostat))
    events = []
    for raw in root.get("events", []):
        item = fields(raw, ("at", "vessel", "kind", "value"))
        events.append(Event(**item))
    return Experiment(tuple(vessels), root["duration_seconds"], root.get("sample_every_seconds", 1), tuple(events))
