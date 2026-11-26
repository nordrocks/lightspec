"""Сериализатор: дерево → текст файла. docs/engine2.md, «Сериализатор».

Один рекурсивный обход; Schema не читается, ничего не проверяет (глупый):
порядок записи = порядок узлов, заголовок пишется из хранимого Part.title,
свойства подряд под заголовком, тело после одной пустой строки, разделы каждый
через пустую строку, fence как есть, emit=False не пишется. Файл кончается \n.

Пустые строки — части тела в дереве, но краевые серии тела на выходе срезаются:
между частями и между частью и телом ровно одна пустая строка, внутренние
серии тела пишутся как есть.
"""

from __future__ import annotations

from .document import Document, Part


class Serializer:
    """Дерево → текст файла. Состояния между вызовами serialize() нет."""

    def serialize(self, doc: Document) -> str:
        lines: list[str] = []
        parts = [p for p in doc.parts if p.emit]

        for n, part in enumerate(parts):
            if n:
                lines.append("")  # одна пустая строка между частями

            self._part(lines, part)

        return "\n".join(lines) + "\n"

    def _part(self, lines: list[str], part: Part) -> None:
        lines.append("#" * part.level + " " + part.title)

        for prop in part.props:
            if prop.emit:
                lines.append(f"{prop.name}: {prop.value}")

        body = [b.text for b in part.body]

        while body and not body[0].strip():
            body.pop(0)

        while body and not body[-1].strip():
            body.pop()

        if body:
            lines.append("")
            lines.extend(body)

        for section in part.sections:
            if section.emit:
                lines.append("")
                self._part(lines, section)
