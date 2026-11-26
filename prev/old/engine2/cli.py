"""Команды пакета: разбор аргументов и запуск. engine2: check-spec, check-plan, sync.

Сборка движка — Engine (app/engine.py): сервисы из реестров skills/-доков.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .app.engine import Engine
from .app.report import WARN_LIMIT, Report


def find_feature(arg: str, specs: Path | None) -> Path:
    """Папка фичи: путь к spec.md, путь к папке, `<feature-id>` или `<number>`."""
    path = Path(arg)

    if path.is_file():
        return path.resolve().parent

    if path.is_dir():
        return path.resolve()

    root = specs or Path("specs")

    for folder in ("new", "archive"):
        found = [d for d in sorted((root / folder).glob("*")) if d.is_dir() and (d.name == arg or d.name.startswith(arg + "-"))]

        if found:
            return found[0].resolve()

    sys.exit(f"нет фичи {arg}: ни файла, ни папки, ни фичи в {root}/new и {root}/archive")


def main() -> None:
    parser = argparse.ArgumentParser(prog="engine2", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    for name, help_ in (("check-spec", "условия draft → approved"),
                        ("check-plan", "условия approved → planned, ничего не меняет"),
                        ("sync", "условия implementing → done и вливание delta в main")):
        p = sub.add_parser(name, help=help_)
        p.add_argument("feature", help="путь к spec.md или папке фичи, <feature-id> или <number>")
        p.add_argument("--specs", type=Path, help="папка specs/, по умолчанию ./specs — для поиска по ID")
        p.add_argument("--all", action="store_true", help=f"все предупреждения, а не первые {WARN_LIMIT}")

    args = parser.parse_args()
    folder = find_feature(args.feature, args.specs)

    if not (folder / "spec.md").is_file():
        sys.exit(f"нет файла {folder / 'spec.md'}")

    if not (folder.parent.parent / "main").is_dir():
        sys.exit(f"нет папки {folder.parent.parent / 'main'}")

    engine = Engine()
    feature, report = engine.services.features.load(folder), Report(args.all)

    if args.command == "check-spec":
        engine.commands.check_spec(feature, report)
    else:
        engine.commands.check_plan(feature, report, sync=args.command == "sync")


if __name__ == "__main__":
    main()
