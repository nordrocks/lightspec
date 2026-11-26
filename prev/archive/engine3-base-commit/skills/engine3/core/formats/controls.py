"""Привязки управляющих свойств по встроенным типам, без имён полей."""
from ..models.common import Diagnostic
from ..models.formats import EnumType


def process_controls(catalog):
    schema = catalog.schemas.get('spec')
    if schema is None:
        return {}, [Diagnostic('schema.controls', 'Process requires a spec schema', None)]
    controls, diagnostics = {}, []
    for name in ('stage', 'route'):
        found = [prop for prop in schema.root.properties if isinstance(prop.value_type, EnumType)
                 and (prop.value_type.owner, prop.value_type.name) == ('engine', name)]
        if len(found) != 1 or found[0].count.minimum != 1 or found[0].count.maximum != 1 or found[0].when is not None:
            diagnostics.append(Diagnostic('schema.controls', f'Spec root requires exactly one unconditional, required engine.{name} property', schema.span))
        else:
            controls[name] = found[0].name
    return controls, diagnostics
