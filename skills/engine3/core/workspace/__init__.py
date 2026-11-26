"""Полные рабочие состояния, разрешение ссылок и запросы без файловых операций."""

from .builder import WorkspaceBuilder
from .queries import QueryError, WorkspaceQueries


__all__ = ["QueryError", "WorkspaceBuilder", "WorkspaceQueries"]
