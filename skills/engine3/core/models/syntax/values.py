"""Синтаксические значения без разрешения типов и имён."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TypeAlias

from ..common.source import Span


@dataclass
class SymbolSyntax:
    """Символ без кавычек: имя, член enum или значение вроде body=required."""

    # Символ без кавычек в декодированном виде.
    text: str
    # Диапазон исходного текста; None у узла без исходной записи.
    span: Span | None = None


@dataclass
class StringSyntax:
    """Декодированная строка из двойных кавычек; span хранит исходную запись."""

    # Содержимое строки без кавычек и экранирования.
    text: str
    # Диапазон исходного текста; None у узла без исходной записи.
    span: Span | None = None


@dataclass
class ReferenceSyntax:
    """Ссылка [подпись](ref:ID), ещё не связанная с объектом.

    Подпись хранится после снятия экранирования, адрес — без префикса ref:.
    Формат ID проверяет валидатор, существование и тип цели — сборщик Workspace.
    """

    # Подпись ссылки после снятия экранирования.
    label: str
    # Адресуемый ID без префикса ref:.
    target: str
    # Диапазон исходного текста; None у узла без исходной записи.
    span: Span | None = None
    # Исходная позиция подписи.
    label_span: Span | None = None
    # Исходная позиция ID цели.
    target_span: Span | None = None


@dataclass
class CountSyntax:
    """Синтаксическое число или диапазон, независимо от имени параметра.

    1 даёт (1, 1), 0..1 — (0, 1), 1..* — (1, None).
    Например, count=2..5 разбирается здесь, но отклоняется компилятором.
    """

    # Нижняя граница, прочитанная из записи кратности.
    minimum: int
    # Верхняя граница; None соответствует звёздочке.
    maximum: int | None
    # Диапазон исходного текста; None у узла без исходной записи.
    span: Span | None = None
    # Позиция нижней границы.
    minimum_span: Span | None = None
    # Позиция верхней границы или звёздочки.
    maximum_span: Span | None = None


@dataclass
class ConditionSyntax:
    """Условие вида Type:operation|event как имя свойства и альтернативы.

    Parser не проверяет наличие Type и принадлежность альтернатив enum.
    """

    # Символ контролирующего свойства до проверки его типа.
    property: SymbolSyntax
    # Альтернативы условия до проверки принадлежности enum.
    alternatives: list[SymbolSyntax]
    # Диапазон исходного текста; None у узла без исходной записи.
    span: Span | None = None


AtomSyntax: TypeAlias = SymbolSyntax | StringSyntax | ReferenceSyntax


AnnotationValueSyntax: TypeAlias = SymbolSyntax | StringSyntax | CountSyntax | ConditionSyntax


@dataclass
class ValueSyntax:
    """Непустая по грамматике последовательность атомов через запятую.

    Одинакова для скаляра и списка: text потребует одну StringSyntax,
    list(ref(...)) — одну или несколько ReferenceSyntax. Скобок [] нет.
    """

    # Атомы скаляра или списка; необходимое количество задаёт схема.
    items: list[AtomSyntax]
    # Диапазон исходного текста; None у узла без исходной записи.
    span: Span | None = None


@dataclass
class AnnotationItemSyntax:
    """Элемент аннотации: имя со значением либо флаг при value=None.

    identifiable — флаг, id="..." — строка, count=1 — CountSyntax.
    Допустимость сочетания имени и формы значения проверяется семантически.
    """

    # Имя параметра либо флага аннотации.
    name: SymbolSyntax
    # Значение параметра; None для флага без знака равенства.
    value: AnnotationValueSyntax | None = None
    # Диапазон исходного текста; None у узла без исходной записи.
    span: Span | None = None


@dataclass
class AnnotationSyntax:
    """Упорядоченные элементы {...}; повторы не теряются при разборе."""

    # Элементы аннотации в исходном порядке с сохранением повторов.
    items: list[AnnotationItemSyntax] = field(default_factory=list)
    # Диапазон исходного текста; None у узла без исходной записи.
    span: Span | None = None
