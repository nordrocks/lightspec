"""Контракты SDD и допустимости объектов delta поверх универсального Registry."""

from __future__ import annotations

from dataclasses import replace

from ..models.common import Diagnostic
from ..models.common.builtins import DELTA_OPERATION_PROPERTIES, SOURCE_PROPERTY
from ..models.formats import (
    Cardinality, EnumType, PartSchema, PropertySchema, ReferenceTarget, ReferenceType,
    Schema, SchemaCatalog,
)


MATERIALS = frozenset({'spec', 'plan', 'testrun'})


def with_implicit_source(schema: Schema) -> Schema:
    """Добавить Source адресуемым знаниям в каталоге SDD.

    Материалы процесса не версионируются через Source. Явное объявление
    сохраняется для совместимости и проверяется обычным контрактом Source.
    """
    if schema.name in MATERIALS:
        return schema

    def visit(part: PartSchema) -> PartSchema:
        properties = part.properties

        if part.identifiable and not any(prop.name == SOURCE_PROPERTY for prop in properties):
            source = PropertySchema(SOURCE_PROPERTY, ReferenceType((ReferenceTarget('spec'),)),
                                    Cardinality(1, 1), span=part.span)
            properties = (source, *properties)

        return replace(part, properties=properties, children=tuple(visit(child) for child in part.children))

    return replace(schema, root=visit(schema.root))


def feature_reference(prop: PropertySchema, target: str) -> bool:
    """Проверить обязательную одиночную ссылку на корень материала заданного типа."""
    kind = prop.value_type

    return (isinstance(kind, ReferenceType) and len(kind.targets) == 1
            and kind.targets[0].format == target and kind.targets[0].part is None
            and prop.count.minimum == prop.count.maximum == 1 and prop.when is None)


def delta_eligible(format_name: str, part: PartSchema) -> bool:
    """Определить, допускает ли схема собственную версию объекта в delta."""
    return (format_name not in MATERIALS and part.identifiable
            and any(prop.name == SOURCE_PROPERTY and feature_reference(prop, 'spec') for prop in part.properties))


def delta_contract(catalog: SchemaCatalog) -> list[Diagnostic]:
    """Проверить правила Source и запрет служебных полей delta в схемах знаний."""
    diagnostics = []

    for schema in catalog.schemas.values():
        for part in schema.root.walk():
            for prop in part.properties:
                if prop.name in DELTA_OPERATION_PROPERTIES:
                    diagnostics.append(Diagnostic('schema.service_property',
                        f'{schema.name}.{part.label}.{prop.name} is reserved for the delta protocol', prop.span))
                elif prop.name == SOURCE_PROPERTY and (schema.name in MATERIALS or not part.identifiable
                                                or not feature_reference(prop, 'spec')):
                    diagnostics.append(Diagnostic('schema.source',
                        f'{schema.name}.{part.label}.Source requires an identifiable knowledge object and unconditional ref(spec) count=1', prop.span))

    return diagnostics


def process_controls(catalog: SchemaCatalog) -> tuple[dict[str, str], list[Diagnostic]]:
    """Найти управляющие свойства по их типам и проверить контракт SDD.

    Возвращает назначение → имя свойства и все ошибки. Имена полей
    не зашиты в движок: их задают скомпилированные схемы Registry.
    """
    controls, diagnostics = {}, delta_contract(catalog)

    for name in MATERIALS:
        schema = catalog.schemas.get(name)

        if schema is None or not schema.root.identifiable:
            diagnostics.append(Diagnostic('schema.controls', f'SDD requires an identifiable {name} root', schema.span if schema else None))

    schema = catalog.schemas.get('spec')

    if schema is not None:
        for name in ('stage', 'route'):
            found = [prop for prop in schema.root.properties if isinstance(prop.value_type, EnumType)
                     and (prop.value_type.owner, prop.value_type.name) == ('engine', name)]

            if (len(found) != 1 or found[0].count.minimum != 1 or found[0].count.maximum != 1
                    or found[0].when is not None):
                diagnostics.append(Diagnostic('schema.controls', f'Spec root requires one unconditional, required engine.{name} property', schema.span))
            else:
                controls[name] = found[0].name

    return controls, diagnostics
