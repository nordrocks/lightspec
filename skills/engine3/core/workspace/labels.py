"""Единое обновление производных подписей ref/doc, без изменения Source и входа."""

from __future__ import annotations

from dataclasses import replace

from ..models.syntax import DocumentSyntax, PartSyntax, PropertySyntax, ReferenceSyntax, TextSyntax
from ..models.workspace import WorkspaceView
from .navigation import doc_text


def synchronized(tree: DocumentSyntax, view: WorkspaceView | None) -> DocumentSyntax:
    """Построить проекцию с актуальными подписями ref/doc без изменения входа.

    Цели ищутся только в переданном view. Если view не задан, возвращается
    исходное дерево. Неизвестные цели сохраняют прежнюю подпись.
    ID целей, Source и остальные содержательные данные не меняются.
    """
    if view is None:
        return tree

    def label_for(identifier: str) -> str | None:
        target = view.objects.get(identifier)

        return target.title if target is not None else None

    def visit(part: PartSyntax[PropertySyntax]) -> PartSyntax[PropertySyntax]:
        properties = [replace(prop, value=replace(prop.value, items=[
            replace(atom, label=label)
            if isinstance(atom, ReferenceSyntax) and (label := label_for(atom.target)) is not None else atom
            for atom in prop.value.items])) for prop in part.properties]
        body = []

        for fragment in part.body:
            if isinstance(fragment, TextSyntax):
                text = doc_text(fragment, label_for)
                fragment = replace(fragment, text=text, span=None) if text != fragment.text else fragment

            body.append(fragment)

        return replace(part, properties=properties, body=body,
                       children=[visit(child) for child in part.children])

    return replace(tree, parts=[visit(part) for part in tree.parts])
