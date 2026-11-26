"""Матрица delta, независимые версии и построение полного предполагаемого состояния."""

from .compiler import DeltaCompiler
from .applier import DeltaApplier

__all__ = ["DeltaApplier", "DeltaCompiler"]
