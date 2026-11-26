"""Модель узлов: дерево — единственное представление файла. docs/engine2.md, «Модель».

Узел хранит свой текст и номер строки источника; массива строк файла, через
который узлы смотрят в источник, нет. emit=False — служебный узел: в памяти есть,
в файл не пишется (призрак REMOVED, служебные свойства delta после склейки).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .lexer import H1, H2, H3, Problem

HEADINGS = (H1, H2, H3)


@dataclass
class Prop:
    """Свойство части: элемент списка Part.props. Порядок и дубликаты значимы."""

    name: str
    value: str
    line: int
    emit: bool = True


@dataclass
class BodyLine:
    """Строка тела: лист дерева, хранит текст строки файла как есть."""

    text: str
    line: int
    fenced: bool = False


@dataclass
class Part:
    """Шапка (H1), блок (H2) или раздел (H3)."""

    kind: str
    title: str
    line: int
    emit: bool = True
    props: list[Prop] = field(default_factory=list)
    body: list[BodyLine] = field(default_factory=list)
    sections: list[Part] = field(default_factory=list)

    @property
    def level(self) -> int:
        return int(self.kind[1])

    def prop(self, name: str) -> str | None:
        """Значение первого свойства с этим именем."""
        return next((p.value for p in self.props if p.name == name), None)

    def props_named(self, name: str) -> list[Prop]:
        """Все свойства с этим именем, по порядку."""
        return [p for p in self.props if p.name == name]

    def body_text(self) -> list[str]:
        """Строки тела вне fence."""
        return [b.text for b in self.body if not b.fenced]


@dataclass
class Document:
    header: Part | None
    blocks: list[Part]
    problems: list[Problem]

    @property
    def parts(self) -> list[Part]:
        return ([self.header] if self.header else []) + self.blocks

    def where(self, line: int) -> str:
        """Часть, в которой строка: «шапка», «<блок>» или «<блок>, «<раздел>»»."""
        label = "до шапки"

        for part in self.parts:
            if line >= part.line:
                label = "шапка" if part.kind == H1 else part.title

                for s in part.sections:
                    if line >= s.line:
                        label = f"{part.title}, «{s.title}»"

        return label
