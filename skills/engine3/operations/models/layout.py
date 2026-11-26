"""Физическое размещение материалов workspace."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class WorkspaceLayout:
    """Физическое размещение; logical path delta/main не содержит этих префиксов."""

    # Каталог актуальных знаний относительно корня проекта.
    main: str = "specs/main"
    # Каталог активных фич; каждая хранится в собственной подпапке.
    active: str = "specs/new"
    # Каталог завершённых фич с их материалами и delta.
    archive: str = "specs/archive"
    # Имя файла постановки задачи и метаданных процесса.
    spec: str = "spec.md"
    # Имя файла плана реализации внутри фичи.
    plan: str = "plan.md"
    # Имя файла результатов проверок внутри фичи.
    testrun: str = "testrun.md"
    # Имя подкаталога с изменениями знаний внутри фичи.
    delta: str = "delta"
