"""Следующий свободный номер фичи или требования домена.

Номера не переиспользуются: учитываются main, spec и delta/ всех фич в new/ и archive/.
"""

from __future__ import annotations

import re
from pathlib import Path

from ..core.ident import NUMBER


def next_feature(specs: Path) -> str:
    numbers = [
        int(m.group(1))
        for folder in ("new", "archive") if (specs / folder).is_dir()
        for path in (specs / folder).iterdir()
        if path.is_dir() and (m := re.match(rf"^({NUMBER})-", path.name))
    ]

    return f"{max(numbers, default=0) + 1:03d}"


def next_requirement(specs: Path, domain: str) -> str:
    """Следующий номер требования: `domain-NNN` (key-number, lowercase domain)."""
    pattern = re.compile(r"(?<![a-z0-9-])" + re.escape(domain) + rf"-({NUMBER})\b")
    files = [*(specs / "main" / domain).glob("*.md")]

    for folder in ("new", "archive"):
        files += [*specs.glob(f"{folder}/*/spec.md"), *specs.glob(f"{folder}/*/delta/**/*.md")]

    numbers = [int(n) for f in files for n in pattern.findall(f.read_text(encoding="utf-8"))]

    return f"{domain}-{max(numbers, default=0) + 1:03d}"
