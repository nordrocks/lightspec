"""Синтаксические значения без разрешения типов и имён."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TypeAlias

from ..common.source import Span


@dataclass
class SymbolSyntax:
    """Символ без кавычек: имя, член enum или значение вроде body=required."""

    text: str
    span: Span | None = None


@dataclass
class StringSyntax:
    """Декодированная строка из двойных кавычек; span хранит исходную запись."""

    text: str
    span: Span | None = None


@dataclass
class ReferenceSyntax:
    """Разобранная ссылка [подпись](ref:ID), ещё не связанная с объектом.

    label хранит подпись после снятия экранирования; target — сам адрес
    без ref:. Формат ID проверяет валидатор, существование цели — Workspace.
    """

    label: str
    target: str
    span: Span | None = None
    label_span: Span | None = None
    target_span: Span | None = None


@dataclass
class CountSyntax:
    """Синтаксическое число или диапазон, независимо от имени параметра.

    1 даёт (1, 1), 0..1 — (0, 1), 1..* — (1, None).
    Например, count=2..5 разбирается здесь, но отклоняется компилятором.
    """

    minimum: int
    maximum: int | None  # None is the unbounded '*' endpoint.
    span: Span | None = None
    minimum_span: Span | None = None
    maximum_span: Span | None = None


@dataclass
class ConditionSyntax:
    """Условие вида Type:operation|event как имя свойства и альтернативы.

    Parser не проверяет наличие Type и принадлежность альтернатив enum.
    """

    property: SymbolSyntax
    alternatives: list[SymbolSyntax]
    span: Span | None = None


AtomSyntax: TypeAlias = SymbolSyntax | StringSyntax | ReferenceSyntax


AnnotationValueSyntax: TypeAlias = SymbolSyntax | StringSyntax | CountSyntax | ConditionSyntax


@dataclass
class ValueSyntax:
    """Непустая по грамматике последовательность атомов через запятую.

    Одинакова для скаляра и списка: text потребует одну StringSyntax,
    list(ref(...)) — одну или несколько ReferenceSyntax. Скобок [] нет.
    """

    items: list[AtomSyntax]
    span: Span | None = None


@dataclass
class AnnotationItemSyntax:
    """Элемент аннотации: имя со значением либо флаг при value=None.

    identifiable — флаг, id="..." — строка, count=1 — CountSyntax.
    Допустимость сочетания имени и формы значения проверяется семантически.
    """

    name: SymbolSyntax
    value: AnnotationValueSyntax | None = None
    span: Span | None = None


@dataclass
class AnnotationSyntax:
    """Упорядоченные элементы {...}; повторы не теряются при разборе."""

    items: list[AnnotationItemSyntax] = field(default_factory=list)
    span: Span | None = None
