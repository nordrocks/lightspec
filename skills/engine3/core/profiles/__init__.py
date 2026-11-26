"""Компиляция и исполнение декларативных правил над деревьями."""

from .compiler import ProfileCompiler
from .evaluator import ProfileEvaluator, RuleContext
from .loader import ProfileLoader


# Явный публичный набор имён для импорта и статической проверки типов.
__all__ = [
    'ProfileCompiler',
    'ProfileLoader',
    'ProfileEvaluator',
    'RuleContext',
]
