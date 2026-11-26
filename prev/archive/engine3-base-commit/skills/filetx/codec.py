"""Version 1 JSON contract for snapshots, transactions and receipts."""

from __future__ import annotations

import base64
import json

from .models import FileChange, FileImage, FileSnapshot, FileTransaction
from .ports import StorageError

VERSION = 1


def invalid(message):
    raise StorageError("input.invalid", message)


def fields(value, names, label):
    if type(value) is not dict or set(value) != set(names):
        invalid(f"{label} requires exactly these fields: {', '.join(names)}")
    return value


def text(value, label):
    if not isinstance(value, str):
        invalid(f"{label} must be text")
    return value


def read_request(source):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    try:
        value = json.loads(source, object_pairs_hook=unique)
    except ValueError as error:
        raise StorageError("input.json", str(error)) from error
    if type(value) is not dict:
        invalid("Request must be a JSON object")
    if type(value.get("version")) is not int or value["version"] != VERSION:
        raise StorageError("input.version", "Request requires version: 1")
    return value


def image_json(image):
    return None if image is None else {
        "data": base64.b64encode(image.content).decode("ascii"), "mode": image.mode,
    }


def image_input(value):
    fields(value, ("data", "mode"), "File image")
    data = text(value["data"], "File data")
    mode = value["mode"]
    if type(mode) is not int or not 0 <= mode <= 0o777:
        invalid("File mode must be an integer from 0 to 511 (0o777)")
    try:
        content = base64.b64decode(data, validate=True)
    except ValueError as error:
        raise StorageError("input.invalid", "File data must be base64") from error
    return FileImage(content, mode)


def snapshot_json(snapshot):
    return {"scopes": list(snapshot.scopes),
            "files": {path: image_json(image) for path, image in snapshot.files.items()}}


def snapshot_input(value):
    fields(value, ("scopes", "files"), "Snapshot")
    if type(value["scopes"]) is not list or type(value["files"]) is not dict:
        invalid("Snapshot requires a scopes array and a files object")
    scopes = tuple(text(scope, "Scope") for scope in value["scopes"])
    files = {path: image_input(image) for path, image in value["files"].items()}
    return FileSnapshot(scopes, files)


def transaction_input(value):
    fields(value, ("version", "id", "intent", "snapshot", "changes"), "Transaction")
    identifier = text(value["id"], "Operation ID")
    intent = text(value["intent"], "Intent")
    snapshot = snapshot_input(value["snapshot"])
    if type(value["changes"]) is not list:
        invalid("Changes must be an array")
    changes = []
    for item in value["changes"]:
        fields(item, ("path", "before", "after"), "Change")
        changes.append(FileChange(text(item["path"], "Change path"),
            image_input(item["before"]) if item["before"] is not None else None,
            image_input(item["after"]) if item["after"] is not None else None))
    return FileTransaction(identifier, intent, snapshot, tuple(changes))


def replay_input(value):
    fields(value, ("version", "id", "intent"), "Replay request")
    return text(value["id"], "Operation ID"), text(value["intent"], "Intent")


def receipt_json(receipt):
    return None if receipt is None else {
        "id": receipt.identifier, "status": receipt.status, "replayed": receipt.replayed,
    }
