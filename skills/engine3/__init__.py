"""Третий движок lightspec на стандартной библиотеке Python."""

from __future__ import annotations

from .core.delta import DeltaApplier, DeltaCompiler
from .core.formats import DocumentFactory, DocumentValidator, FormatLoader, SchemaCompiler
from .core.models.common import Source, Span
from .core.process import ProcessStateMachine
from .core.syntax import Lexer, Parser, Serializer
from .core.workspace import QueryError, WorkspaceBuilder, WorkspaceQueries


__all__ = [
    "DocumentFactory", "DocumentValidator", "FormatLoader", "SchemaCompiler",
    "Lexer", "Parser", "Serializer", "Source", "Span",
    "QueryError", "WorkspaceBuilder", "WorkspaceQueries",
    "DeltaApplier", "DeltaCompiler",
    "ProcessStateMachine",
]
