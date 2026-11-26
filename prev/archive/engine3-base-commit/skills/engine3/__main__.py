"""Run as python -m skills.engine3 or python /installed/skills/engine3."""

if __package__:
    from .adapters.cli import main
else:
    from pathlib import Path
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from engine3.adapters.cli import main

raise SystemExit(main())
