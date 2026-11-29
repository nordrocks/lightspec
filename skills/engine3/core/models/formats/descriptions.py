"""Машинная декларация и непрозрачный для сборщика авторский Markdown."""

from dataclasses import dataclass

from ..syntax import ExtensionSyntax, FormatSyntax


@dataclass(frozen=True)
class FormatDescription:
    title: str
    body: str
    purpose: str | None = None
    placement: str | None = None
    schema: FormatSyntax | None = None
    extension: ExtensionSyntax | None = None
