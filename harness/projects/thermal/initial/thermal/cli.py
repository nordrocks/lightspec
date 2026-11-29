"""Команды пользователя; ошибки не публикуют частичный результат."""

import argparse
import json
from pathlib import Path
import sys

from .adapters.configuration import parse
from .adapters.results import encode, write
from .application.simulation import run


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="thermal")
    commands = parser.add_subparsers(dest="command", required=True)
    execute = commands.add_parser("run")
    execute.add_argument("configuration", type=Path)
    execute.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.output is not None and args.output.resolve() == args.configuration.resolve():
            raise ValueError("Output must not overwrite the configuration")
        experiment = parse(args.configuration.read_text(encoding="utf-8"))
        text = encode(run(experiment))
        if args.output is None:
            sys.stdout.write(text)
        else:
            write(args.output, text)
        return 0
    except UnicodeError as error:
        code, message = "io_error", str(error)
    except (ValueError, TypeError) as error:
        code, message = "invalid_configuration", str(error)
    except ArithmeticError as error:
        code, message = "invalid_result", str(error)
    except OSError as error:
        code, message = "io_error", str(error)
    sys.stderr.write(json.dumps({"ok": False, "code": code, "message": message}, ensure_ascii=False) + "\n")
    return 1
