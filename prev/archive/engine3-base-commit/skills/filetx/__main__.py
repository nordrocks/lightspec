"""Run as python -m skills.filetx or python /installed/skills/filetx."""

if __package__:
    from .cli import main
else:
    from pathlib import Path
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from filetx.cli import main

raise SystemExit(main())
