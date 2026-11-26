"""Центральная машина состояний и проверки пакета очередной стадии."""

from .checks import ProcessStageChecker, ProcessStageCheckResult
from .machine import ProcessStateMachine


# Явный публичный набор имён для импорта и статической проверки типов.
__all__ = [
    'ProcessStateMachine',
    'ProcessStageCheckResult',
    'ProcessStageChecker',
]
