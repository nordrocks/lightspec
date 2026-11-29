"""JSON-результат публикуется заменой полностью записанного файла."""

import json
import os
from pathlib import Path
import tempfile


def encode(result: dict[str, object]) -> str:
    return json.dumps(result, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2) + "\n"


def write(path: Path, text: str) -> None:
    descriptor, temporary = tempfile.mkstemp(prefix=".thermal-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(text)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
