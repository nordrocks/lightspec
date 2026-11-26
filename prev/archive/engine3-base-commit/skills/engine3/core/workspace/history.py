"""Извлечение свидетельств ID из delta без применения её операций."""

from __future__ import annotations

from ..models.common.builtins import ChangeKind

from ..identifiers import valid_id
from ..models.common import Diagnostic
from ..models.syntax import ReferenceSyntax, StringSyntax, SymbolSyntax
from ..models.workspace import IdentityDeclaration


def history_declarations(history, diagnostics):
    """Прочитать Change/Source/Previous и ID, достаточные для индекса идентичности.

    Пример: минимальный ## Element {id="..."} с Change: REMOVED и Previous
    сохраняет занятость ID, не становясь действующим объектом. Собственное
    содержимое, Parent и допустимость размещения здесь не проверяются.
    """
    records = []
    paths = set()

    def error(code, message, span):
        diagnostics.append(Diagnostic("workspace." + code, message, span))

    for entry in history:
        tree = entry.document.tree
        if not valid_id(entry.feature):
            error("history_id", "History owner must be a full feature ID", tree.span)
            continue
        key = (entry.feature, entry.document.path)
        if key in paths:
            error("duplicate_history", "A history document was supplied more than once", tree.span)
            continue
        paths.add(key)

        def visit(part):
            identifiers = [item for item in part.annotation.items if item.name.text == "id"] if part.annotation else []
            properties = {}
            for prop in part.properties:
                if prop.name.text in {"Change", "Source", "Previous"}:
                    if prop.name.text in properties:
                        error("history_field", f"Duplicate history property {prop.name.text}", prop.span)
                    properties[prop.name.text] = prop
            if identifiers or "Change" in properties:
                if (len(identifiers) != 1 or not isinstance(identifiers[0].value, StringSyntax)
                        or not valid_id(identifiers[0].value.text)):
                    error("history_id", "A delta record needs one valid string id", part.span)
                else:
                    def atom(name, kind):
                        prop = properties.get(name)
                        if prop is None:
                            return None
                        if len(prop.value.items) != 1 or not isinstance(prop.value.items[0], kind):
                            error("history_field", f"Invalid identity property {name}", prop.span)
                            return None
                        return prop.value.items[0]

                    change = atom("Change", SymbolSyntax)
                    source = atom("Source", ReferenceSyntax)
                    previous = atom("Previous", ReferenceSyntax)
                    if change is None or change.text not in {item.value for item in ChangeKind}:
                        error("history_change", "A delta identity record needs a known Change", part.span)
                    elif change.text == "REMOVED" and "Source" in properties:
                        error("history_source", "REMOVED cannot declare a new Source", part.span)
                    elif change.text != "REMOVED" and (source is None or source.target != entry.feature):
                        error("history_source", "Source must identify the feature containing this record", part.span)
                    else:
                        records.append(IdentityDeclaration(identifiers[0].value.text, ChangeKind(change.text),
                            entry.feature, previous.target if previous else None, entry.document.path, part.span))
            for child in part.children:
                visit(child)

        for root in tree.parts:
            visit(root)
    return records
