"""Shared wire primitives; callers own schema validation and error codes."""

import base64
import json

from .models import FileImage


def image_json(image):
    return None if image is None else {
        "data": base64.b64encode(image.content).decode("ascii"), "mode": image.mode,
    }


def image_input(value):
    return None if value is None else FileImage(
        base64.b64decode(value["data"], validate=True), value["mode"])


def read_json(source):
    def unique(pairs):
        result = {}

        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key}")

            result[key] = value

        return result

    return json.loads(source, object_pairs_hook=unique)
