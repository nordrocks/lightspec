"""Проверка компактного профиля по реальным типам каталога Registry."""

from __future__ import annotations

import re

from ..models.common import Diagnostic
from ..models.formats import (
    Cardinality, EnumType, PartSchema, ReferenceListType, ReferenceType, SchemaCatalog,
    TextType,
)
from ..models.process import Event
from ..models.profiles import Assertion, Guard, Profile, ProfileResult, Selector


FORWARD_EVENTS = frozenset(event.value for event in (
    Event.APPROVE_SPEC, Event.APPROVE_PLAN, Event.COMPLETE, Event.CLOSE))


def cardinality(value: object) -> Cardinality:
    """Разобрать строку кратности и отклонить неверную форму или обратные границы."""
    if not isinstance(value, str) or not re.fullmatch(r'(0|[1-9][0-9]*)(?:\.\.(0|[1-9][0-9]*|\*))?', value):
        raise ValueError('Expected a cardinality string: N, M..N or N..*')

    bounds = value.split('..')
    low = int(bounds[0])
    high = low if len(bounds) == 1 else None if bounds[1] == '*' else int(bounds[1])

    if high is not None and low > high:
        raise ValueError('Cardinality lower bound exceeds upper bound')

    return Cardinality(low, high)


class ProfileCompiler:
    """Привязывает селекторы профиля к реальным частям и свойствам Registry."""

    def __init__(self, catalog: SchemaCatalog) -> None:
        self.catalog = catalog

    def compile(self, data: object) -> ProfileResult:
        """Проверить неизвестный вход JSON и вернуть профиль либо диагностику."""
        try:
            return ProfileResult(self._compile(data))
        except (ValueError, TypeError) as error:
            return ProfileResult(None, [Diagnostic('profile.schema', str(error), None)])

    def _compile(self, data: object) -> Profile:
        """Проверить структуру профиля и привязать все правила к каталогу схем.

        Сначала проверяются события и поля каждой группы. Затем селекторы
        разрешаются в объявления, а значения — в литералы или кратности.
        При первой неверной форме бросается ошибка; частичный профиль не выдаётся.
        """
        if not isinstance(data, dict) or set(data) != {'version', 'guards'}:
            raise ValueError('Profile requires only version and guards')

        if type(data['version']) is not int or data['version'] != 1:
            raise ValueError('Unsupported profile version; expected integer 1')

        if not isinstance(data['guards'], list):
            raise ValueError('guards must be an array')

        guards = []

        for index, raw in enumerate(data['guards']):
            if not isinstance(raw, dict) or set(raw) - {'before', 'when', 'count', 'equals', 'coverage'}:
                raise ValueError(f'Guard {index + 1}: unknown fields')

            before = raw.get('before')

            if (not isinstance(before, list) or not before or
                    not all(isinstance(event, str) and event in FORWARD_EVENTS for event in before) or
                    len(before) != len(set(before))):
                raise ValueError(f'Guard {index + 1}: before needs unique forward events')

            if not any(op in raw for op in ('count', 'equals', 'coverage')):
                raise ValueError(f'Guard {index + 1}: at least one assertion is required')

            compiled = {}

            for op in ('when', 'count', 'equals', 'coverage'):
                if op not in raw:
                    continue

                if not isinstance(raw[op], dict) or not raw[op]:
                    raise ValueError(f'{op} must be a nonempty selector map')

                assertions = []

                for key, value in raw[op].items():
                    selected = self.selector(key, property_required=op != 'count', unique=op == 'when')

                    if op in ('count', 'coverage'):
                        value = cardinality(value)

                        if op == 'coverage':
                            assert selected.property is not None

                            if not isinstance(selected.property.value_type, (ReferenceType, ReferenceListType)):
                                raise ValueError(f'{key}: coverage requires ref or list(ref)')
                    else:
                        assert selected.property is not None
                        kind = selected.property.value_type

                        if not isinstance(value, str) or not value.strip() or '\n' in value or '\r' in value:
                            raise ValueError(f'{key}: expected a nonempty one-line literal')

                        if isinstance(kind, EnumType):
                            if value not in kind.members:
                                raise ValueError(f'{key}: {value!r} is not a member of {kind.owner}.{kind.name}')
                        elif not isinstance(kind, TextType):
                            raise ValueError(f'{key}: literal equality requires text or enum')

                    assertions.append(Assertion(selected, value))

                compiled[op] = tuple(assertions)

            guards.append(Guard(tuple(before), **compiled))

        return Profile(tuple(guards), catalog=self.catalog)

    def selector(self, key: object, *, property_required: bool, unique: bool = False) -> Selector:
        """Разрешить имя format.Label[.Property] в единственное объявление схемы.

        Для when каждый участок пути обязан иметь не более одного экземпляра,
        чтобы значение условия не зависело от выбора элемента коллекции.
        """
        if not isinstance(key, str) or len(key.split('.')) != (3 if property_required else 2):
            raise ValueError(f'{key!r}: expected format.Label' + ('.Property' if property_required else ''))

        names = key.split('.')
        schema = self.catalog.schemas.get(names[0])

        if schema is None:
            raise ValueError(f'{key}: unknown format')

        paths = []

        def visit(part: PartSchema, path: tuple[PartSchema, ...]) -> None:
            if part.label == names[1]:
                paths.append((*path, part))

            for child in part.children:
                visit(child, (*path, part))

        visit(schema.root, ())

        if len(paths) != 1:
            raise ValueError(f'{key}: missing or ambiguous part label')

        path = paths[0]

        if unique and any(part.count.maximum != 1 for part in path):
            raise ValueError(f'{key}: when requires a unique owner, not a collection')

        part = path[-1]
        prop = next((p for p in part.properties if p.name == names[2]), None) if property_required else None

        if property_required and prop is None:
            raise ValueError(f'{key}: unknown property')

        return Selector(key, names[0], part, prop)
