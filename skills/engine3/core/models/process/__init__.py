"""Модели слоя process; сервисы подключаются отдельно."""

from .stages import Event, Route, Stage
from .transitions import (
    PreparedTransition, ProcessConfiguration, StageEvidence, TransitionRequest,
    TransitionResult,
)


# Явный публичный набор имён для импорта и статической проверки типов.
__all__ = [
    'Route',
    'Stage',
    'Event',
    'ProcessConfiguration',
    'TransitionRequest',
    'StageEvidence',
    'PreparedTransition',
    'TransitionResult',
]
