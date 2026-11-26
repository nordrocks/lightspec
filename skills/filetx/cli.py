"""One-shot JSON CLI over the independent file transaction library."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .codec import (
    VERSION, read_request, receipt_json, replay_input, snapshot_json, transaction_input,
)
from .filesystem import FileStorage
from .ports import StorageError


class Arguments(argparse.ArgumentParser):
    def error(self, message):
        raise StorageError("input.arguments", message)


def arguments():
    parser = Arguments(prog="filetx", description="Journaled file transactions (JSON contract v1)")
    parser.add_argument("--root", default=".", help="Existing workspace directory")
    parser.add_argument("--journal-dir", default=".filetx", help="Relative service directory inside root")
    commands = parser.add_subparsers(dest="command", required=True)
    snapshot = commands.add_parser("snapshot", help="Read all files in guarded scopes")
    snapshot.add_argument("--scope", action="append", required=True)
    apply = commands.add_parser("apply", help="Commit a prepared transaction")
    apply.add_argument("--input", required=True, help="JSON file, or - for stdin")
    replay = commands.add_parser("replay", help="Check the saved completion status by operation ID")
    replay.add_argument("--input", required=True, help="JSON file, or - for stdin")
    recover = commands.add_parser("recover", help="Complete or roll back an interrupted transaction")
    direction = recover.add_mutually_exclusive_group()
    direction.add_argument("--complete", action="store_true")
    direction.add_argument("--rollback", action="store_true")

    return parser


def main(argv=None, *, stdin=None, stdout=None):
    stdin = sys.stdin if stdin is None else stdin
    stdout = sys.stdout if stdout is None else stdout

    try:
        args = arguments().parse_args(argv)
        request = None

        if args.command in {"apply", "replay"}:
            source = stdin.read() if args.input == "-" else Path(args.input).read_text(encoding="utf-8")
            request = read_request(source)
            payload = transaction_input(request) if args.command == "apply" else replay_input(request)

        storage = FileStorage(args.root, journal_dir=args.journal_dir)

        if args.command == "snapshot":
            data = snapshot_json(storage.snapshot(tuple(args.scope)))
        elif args.command == "apply":
            data = receipt_json(storage.commit(payload))
        elif args.command == "replay":
            data = receipt_json(storage.replay(*payload))
        else:
            rollback = True if args.rollback else False if args.complete else None
            data = receipt_json(storage.recover(rollback=rollback))

        result = {"version": VERSION, "ok": True, "data": data}
        code = 0
    except StorageError as error:
        result = {"version": VERSION, "ok": False,
                  "error": {"code": error.code, "message": str(error), "path": error.path}}
        code = 1
    except (OSError, UnicodeError) as error:
        result = {"version": VERSION, "ok": False,
                  "error": {"code": "storage.io", "message": str(error),
                            "path": str(error.filename) if isinstance(error, OSError) and error.filename else None}}
        code = 1

    stdout.write(json.dumps(result, ensure_ascii=True, sort_keys=True) + "\n")

    return code
