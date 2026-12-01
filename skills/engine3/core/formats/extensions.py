"""Добавление свойств в явно расширяемые части без изменения исходных AST."""

from __future__ import annotations

from copy import deepcopy
from typing import Iterable, Iterator

from ..models.common import Diagnostic
from ..models.common.builtins import DELTA_SERVICE_PROPERTIES
from ..models.syntax import (
    ExtensionSyntax, FormatSyntax, NamedTypeSyntax, ParseResult, PartSyntax,
    PropertyDeclarationSyntax, SymbolSyntax, TextSyntax,
)


def parts(definition: FormatSyntax) -> Iterator[PartSyntax[PropertyDeclarationSyntax]]:
    def walk(part: PartSyntax[PropertyDeclarationSyntax]) -> Iterator[PartSyntax[PropertyDeclarationSyntax]]:
        yield part
        for child in part.children:
            yield from walk(child)
    for root in definition.parts:
        yield from walk(root)


def format_name(definition: FormatSyntax) -> str:
    return next((item.value.text for item in definition.header.items
                 if item.name.text == "type" and isinstance(item.value, SymbolSyntax)), "")


def extension_targets(definitions: Iterable[FormatSyntax], key: str
                      ) -> list[tuple[FormatSyntax, PartSyntax[PropertyDeclarationSyntax]]]:
    return [(definition, part) for definition in definitions for part in parts(definition)
            if part.annotation is not None
            and any(item.name.text == "extendable" for item in part.annotation.items)
            and any(item.name.text == "label" and isinstance(item.value, SymbolSyntax)
                    and item.value.text.casefold() == key.casefold() for item in part.annotation.items)]


def extend_formats(definitions: Iterable[FormatSyntax],
                   extensions: Iterable[tuple[str, ExtensionSyntax]]) -> ParseResult[list[FormatSyntax]]:
    """Ключ приходит из адаптера; ни имён файлов, ни Task в ядре нет."""
    result = deepcopy(list(definitions))
    diagnostics: list[Diagnostic] = []
    used: set[tuple[str, int]] = set()
    for key, extension in extensions:
        targets = extension_targets(result, key)
        if len(targets) != 1:
            names = ", ".join(f"{format_name(definition)}.{key}" for definition, _ in targets)
            diagnostics.append(Diagnostic("schema.extension_target",
                f"Extension {key} requires one extendable target; candidates: {names or 'none'}", extension.span))
            continue
        definition, target = targets[0]
        if extension.description:
            target.body.append(TextSyntax(extension.description))
        identity = format_name(definition), id(target)
        if identity in used:
            diagnostics.append(Diagnostic("schema.extension_duplicate", f"Multiple extensions for {key}", extension.span))
            continue
        used.add(identity)
        if not extension.properties:
            diagnostics.append(Diagnostic("schema.extension_empty", "An extension requires properties", extension.span))
        names_by_property = {prop.name.text: prop for prop in target.properties}
        for prop in extension.properties:
            name = prop.name.text
            if name in DELTA_SERVICE_PROPERTIES:
                diagnostics.append(Diagnostic("schema.extension_service_property", f"{name} is reserved", prop.span))
            elif name in names_by_property:
                previous = names_by_property[name].span
                diagnostics.append(Diagnostic("schema.duplicate_property", f"Cannot redefine {name}", prop.span,
                                              (previous,) if previous else ()))
            elif (isinstance(prop.type_expr, NamedTypeSyntax) and prop.type_expr.name.text != "text"
                  and len(prop.type_expr.name.parts) == 1):
                diagnostics.append(Diagnostic("schema.extension_type", "Extension enums require a qualified name", prop.span))
            else:
                target.properties.append(deepcopy(prop))
            names_by_property[name] = prop
    return ParseResult(None if diagnostics else result, diagnostics)
