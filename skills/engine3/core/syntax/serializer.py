"""Запись служебных строк и сохранение Markdown-тел без файлового ввода-вывода."""

from __future__ import annotations

import re
from typing import TypeVar

from ..models.common import Source, Span
from ..models.syntax import (
    AnnotationSyntax, AnnotationValueSyntax, AtomSyntax, CodeBlockSyntax, ConditionSyntax,
    CountSyntax, DocumentSyntax, FormatSyntax, ListTypeSyntax, NamedTypeSyntax, PartSyntax,
    PropertyDeclarationSyntax, PropertySyntax, ReferenceSyntax, RefTypeSyntax, StringSyntax,
    SymbolSyntax, TypeExpressionSyntax,
)
from .strings import quote_string


P = TypeVar("P")


class Serializer:
    """Возвращает Markdown из AST, не проверяя соответствие схеме и не записывая файл.

    Служебные строки оформляются канонически, собственные тела/блоки кода
    сохраняются буквально. Исходный Source задаёт BOM, окончания структурных
    строк и наличие последнего перевода; у нового документа используется LF.
    """

    def document(self, tree: DocumentSyntax) -> str:
        """Сериализовать все физические корни, в том числе набор записей delta."""
        newline = self._newline(tree.source, tree.span)
        parts: list[str] = []

        for part in tree.parts:
            if parts and not parts[-1].endswith(("\r", "\n")):
                parts.append(newline)

            parts.append(self._document_part(part, newline))

        text = "".join(parts)

        return self._finish(text, tree.source, tree.span, newline)

    def reference(self, value: ReferenceSyntax) -> str:
        """Готовая ref-ссылка с тем же экранированием, что в свойствах."""
        return self._atom(value)

    def schema(self, tree: FormatSyntax) -> str:
        """Сериализовать содержимое Registry без внешнего кодового ограждения."""
        newline = self._newline(tree.source, tree.span)
        text = self.annotation(tree.header, ("type",)) + newline + newline

        for declaration in tree.enums:
            members = ", ".join(member.text for member in declaration.members)
            text += f"{declaration.name.text}: enum({members})" + newline

        if tree.enums:
            text += newline

        text += newline.join(self._schema_part(part, newline) for part in tree.parts)

        return self._finish(text, tree.source, tree.span, newline)

    def annotation(self, annotation: AnnotationSyntax, order: tuple[str, ...] = ()) -> str:
        """Записать {...} с заданным приоритетом ключей, сохранив остальные.

        Например, order=("type", "id") ставит type перед id независимо
        от исходного порядка. Повторы не удаляются: диагностика не задача записи.
        """
        ranks = {name: index for index, name in enumerate(order)}
        items = sorted(annotation.items, key=lambda item: ranks.get(item.name.text, len(order)))
        values = []

        for item in items:
            text = item.name.text

            if item.value is not None:
                text += "=" + self._annotation_value(item.value)

            values.append(text)

        return "{" + ", ".join(values) + "}"

    def _annotation_value(self, value: AnnotationValueSyntax) -> str:
        if isinstance(value, SymbolSyntax):
            return value.text

        if isinstance(value, StringSyntax):
            return quote_string(value.text)

        if isinstance(value, CountSyntax):
            if value.maximum == value.minimum:
                return str(value.minimum)

            maximum = "*" if value.maximum is None else str(value.maximum)

            return f"{value.minimum}..{maximum}"

        if isinstance(value, ConditionSyntax):
            return value.property.text + ":" + "|".join(item.text for item in value.alternatives)

        raise TypeError(f"Unsupported annotation value: {type(value).__name__}")

    def _atom(self, value: AtomSyntax) -> str:
        if isinstance(value, SymbolSyntax):
            return value.text

        if isinstance(value, StringSyntax):
            return quote_string(value.text)

        if isinstance(value, ReferenceSyntax):
            label = value.label.replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")

            return f"[{label}](ref:{value.target})"

        raise TypeError(f"Unsupported property value: {type(value).__name__}")

    def _type(self, value: TypeExpressionSyntax) -> str:
        if isinstance(value, NamedTypeSyntax):
            return value.name.text

        if isinstance(value, RefTypeSyntax):
            return "ref(" + ", ".join(target.text for target in value.targets) + ")"

        if isinstance(value, ListTypeSyntax):
            return "list(" + self._type(value.item) + ")"

        raise TypeError(f"Unsupported type expression: {type(value).__name__}")

    def _heading(self, part: PartSyntax[P], schema: bool) -> str:
        """Экранировать буквальные скобки, чтобы заголовок не стал аннотацией."""
        title = part.title.text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")
        text = "#" * part.level + " " + title

        if part.annotation is not None:
            order = ("label", "identifiable", "extendable", "count", "body", "when") if schema else ("type", "id")
            text += " " + self.annotation(part.annotation, order)

        return text

    def _document_part(self, part: PartSyntax[PropertySyntax], newline: str) -> str:
        """Записать собственные строки и тело, затем детей в сохранённом порядке."""
        text = self._heading(part, False) + newline

        for prop in part.properties:
            text += prop.name.text + ": " + ", ".join(self._atom(item) for item in prop.value.items)

            if prop.annotation is not None:
                text += " " + self.annotation(prop.annotation)

            text += newline

        if part.body:
            # Одна структурная пустая строка закрывает блок свойств.
            # Переводы внутри raw-тела не заменяются выбранным newline.
            text += newline
            text += "".join(fragment.raw if isinstance(fragment, CodeBlockSyntax) else fragment.text
                            for fragment in part.body)

        for child in part.children:
            if text and not text.endswith(("\r", "\n")):
                text += newline

            text += self._document_part(child, newline)

        return text

    def _schema_part(self, part: PartSyntax[PropertyDeclarationSyntax], newline: str) -> str:
        """Записать объявления и пояснения из комментариев Registry."""
        text = self._heading(part, True) + newline
        text += "".join(item.raw if isinstance(item, CodeBlockSyntax) else item.text for item in part.body)

        for prop in part.properties:
            text += prop.name.text + ": " + self._type(prop.type_expr)

            if prop.annotation is not None:
                text += " " + self.annotation(prop.annotation, ("count", "when"))

            text += newline
            if prop.description:
                text += prop.description.rstrip("\r\n") + newline

        for child in part.children:
            text += newline + self._schema_part(child, newline)

        return text

    @staticmethod
    def _newline(source: Source | None, extent: Span | None) -> str:
        """Выбрать первый стиль перевода в самом фрагменте либо всём источнике."""
        if extent is not None:
            match = re.search(r"\r\n|\r|\n", extent.text)

            return match.group() if match else "\n"

        return source.newline if source is not None else "\n"

    @staticmethod
    def _finish(text: str, source: Source | None, extent: Span | None, newline: str) -> str:
        """Восстановить политику последнего перевода и BOM исходного диапазона.

        BOM добавляется только у начала полного источника, а не при записи
        одного Registry-фрагмента. Новому документу добавляется финальный LF.
        """
        original = extent.text if extent is not None else (source.text if source is not None else None)
        final_newline = original is None or original.endswith(("\r", "\n"))

        if final_newline:
            if not text.endswith(("\r", "\n")):
                text += newline
        elif text.endswith("\r\n"):
            text = text[:-2]
        elif text.endswith(("\r", "\n")):
            text = text[:-1]

        if source is not None and source.bom and (extent is None or extent.start == 0):
            text = "\ufeff" + text

        return text
