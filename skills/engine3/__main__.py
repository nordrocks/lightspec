"""Запуск движка как модуля skills.engine3 либо установленного пакета engine3."""

from __future__ import annotations

if __package__:
    from .adapters.cli import main
else:
    from pathlib import Path
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from engine3.adapters.cli import main

raise SystemExit(main())
