"""Один пресет проекта; пути разрешаются относительно lightspec.json."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path

from .inputs import CliInputError


MATERIAL_FORMATS = Path(__file__).resolve().parents[2] / "formats"


@dataclass(frozen=True)
class ProjectConfiguration:
    path: Path
    preset: Path

    @property
    def formats(self) -> Path:
        return self.preset / "formats"

    @property
    def profile(self) -> Path:
        return self.preset / "profile.md"

    def describe(self) -> dict[str, object]:
        return {"file": str(self.path), "preset": str(self.preset),
                "formats": [str(MATERIAL_FORMATS), str(self.formats)], "profile": str(self.profile)}


def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate configuration key: {key}")
        result[key] = value
    return result


def read_configuration(root: str | Path, explicit: str | None = None) -> ProjectConfiguration:
    path = Path(explicit).resolve() if explicit else Path(root).resolve() / "lightspec.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    except (ValueError, OSError) as error:
        raise CliInputError(f"Cannot read configuration {path}: {error}") from error
    if not isinstance(raw, dict) or set(raw) != {"version", "preset"}:
        raise CliInputError("Configuration requires exactly version and preset")
    if type(raw["version"]) is not int or raw["version"] != 1:
        raise CliInputError("Configuration version must be integer 1")
    if not isinstance(raw["preset"], str) or not raw["preset"].strip():
        raise CliInputError("Configuration preset requires a nonempty path")
    config = ProjectConfiguration(path, (path.parent / raw["preset"]).resolve())
    if not config.formats.is_dir() or not config.profile.is_file():
        raise CliInputError(f"Preset requires formats/ and profile.md: {config.preset}")
    return config
