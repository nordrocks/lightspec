"""Семантика файла: дерево против схемы его сущности (schemas.py в registries).
Правила — «Схема сущности» в syntax.md.

Проверяет заголовки по шаблонам, порядок и повторы частей, обязательные части и
свойства, порядок и значения свойств по Checker'ам, «только разделы», применимость по
Depends, идентификаторы из пути, уникальность имён в файле и блоке. Уникальность ID
требования в домене и связи между файлами — в правилах links.rules.md.
"""

from __future__ import annotations

from ..core.syntax import Document, Part
from ..registries.ports import IdentifiersPort, PropsPort
from ..registries.props import SEE_SYNTAX
from ..registries.schemas import Row, Schema

_EXTRA = "Если это текст — отдели его пустой строкой"


class Semantics:
    """Проверка дерева по схеме. Порты идентификаторов и свойств — в конструкторе."""

    def __init__(self, idents: IdentifiersPort, props: PropsPort) -> None:
        self._idents = idents
        self._props = props

    def check(self, doc: Document, schema: Schema, bind: dict[str, str], prefix: str) -> list[str]:
        """Нарушения схемы в файле без ошибок синтаксиса. prefix — файл. Место — часть
        файла, без номеров строк.
        """
        return _Checker(doc, schema, bind, prefix, self._idents, self._props).run()


class _Checker:
    def __init__(self, doc: Document, schema: Schema, bind: dict[str, str], prefix: str,
                 idents: IdentifiersPort, props: PropsPort):
        self.doc = doc
        self.prefix = prefix
        self.bind = bind
        self.see = f" → formats/{schema.format}"
        self.schema = schema
        self.out: list[str] = []
        self._idents = idents
        self._props = props

    def place(self, where: str) -> str:
        """Место: файл, затем часть. Пустая часть — файл целиком."""
        return f"{self.prefix}, {where}" if where else self.prefix

    def add(self, where: str, message: str) -> None:
        self.out.append(f"{self.place(where)}: {message}{self.see}")

    def run(self) -> list[str]:
        head, row = self.doc.header, self.schema.header

        if head is None or not head.emit:
            if row and row.required:
                self.add("", f"нет шапки {row.text}")
        elif row is None or not row.match(head.title):
            self.add("шапка", f"«{head.title}» не по шаблону {row.text if row else '—'}")
        else:
            self.part(head, row, "шапка")

        blocks = [b for b in self.doc.blocks if b.emit]

        for block, brow in self.level(None, blocks, self.schema.blocks, "блок"):
            self.part(block, brow, brow.name(block.title))

        return self.out

    def level(self, parent: str | None, parts: list[Part], rows: list[Row], noun: str) -> list[tuple[Part, Row]]:
        """Части одного уровня: шаблоны, порядок, повторы, обязательные, уникальность
        имён.
        """
        where = parent or ""
        matched: list[tuple[Part, Row]] = []

        for part in parts:
            row = next((r for r in rows if r.match(part.title)), None)

            if row is None:
                variants = ", ".join(r.text for r in rows) or "нет"
                self.add(where, f"{noun} «{part.title}» не по формату. Возможные: {variants}")
            else:
                matched.append((part, row))

        last = -1

        for part, row in matched:
            if row.index < last:
                self.add(where, f"{noun} «{part.title}» не на месте. Порядок: {', '.join(r.text for r in rows)}")

            last = max(last, row.index)

        count: dict[int, int] = {}
        names: dict[str, int] = {}

        for part, row in matched:
            count[row.index] = count.get(row.index, 0) + 1

            if count[row.index] == 2 and not row.repeat:
                self.add(where, f"{noun} {row.text} повторяется")

            name = row.name(part.title)
            names[name] = names.get(name, 0) + 1

            if names[name] == 2 and row.repeat:
                self.add(where, f"имя «{name}» повторяется")

        for row in rows:
            if row.required and row.index not in count:
                self.add(where, f"нет {row.text}")

        return matched

    def part(self, part: Part, row: Row, where: str) -> None:
        self.bound(part, row, where)
        self.props(part, row, where)

        if row.only_sections and any(b.text.strip() for b in part.body):
            self.add(where, "текст до разделов — здесь только разделы `###`")

        if part.kind != "H2":
            return

        for s, srow in self.level(where, [s for s in part.sections if s.emit],
                                  self.applicable(row, part, declared=row.sections), "раздел"):
            self.part(s, srow, f"{where}, «{s.title}»")

    def applicable(self, row: Row, part: Part, declared: list[Row]) -> list[Row]:
        """Строки схемы, применимые к части: без Depends или с совпавшими условиями.

        Домен дискриминатора — все значения его Depends по блоку целиком (разделы
        и свойства): «Type: model» валиден для Element, хотя ни одно свойство на
        model не зависит. Сторож: дискриминатор отсутствует или его значение не
        входит в домен — фильтрацию не делаем: об ошибке значения уже сказал
        Checker, каскад «лишних» свойств и разделов к ней не добавляется.
        """
        domain: dict[str, set[str]] = {}

        for r in [*row.sections, *row.props]:
            for prop, vals in r.depends:
                domain.setdefault(prop, set()).update(vals)

        if not domain:
            return declared

        for prop, values in domain.items():
            value = part.prop(prop)

            if value is None or value not in values:
                return declared

        return [r for r in declared
                if not r.depends or all(part.prop(prop) in vals for prop, vals in r.depends)]

    def bound(self, part: Part, row: Row, where: str) -> None:
        """Идентификаторы в заголовке совпадают с путём файла."""
        _, found = row.match(part.title)

        for ident, value in found:
            for name, got in self._idents.components(ident, value).items():
                want = self.bind.get(name)

                if want is not None and got != want:
                    self.add(where, f"`<{name}>` в заголовке — «{got}», по пути файла — «{want}»")

    def props(self, part: Part, row: Row, where: str) -> None:
        declared = row.props
        allowed = self.applicable(row, part, declared)
        names = [pr.name for pr in allowed]
        by_name = {pr.name: pr for pr in declared}
        seen: list[str] = []

        for p in part.props:
            if not p.emit:  # служебные наложенной delta проверяет форма delta, не схема main
                continue

            if p.name in seen:
                self.add(where, f"свойство «{p.name}:» повторяется")
                continue

            seen.append(p.name)

            if p.name in names:
                self.out += self._props.value_errors(self.place(where), p.name, p.value)
            elif p.name in by_name:
                prop, vals = by_name[p.name].depends[0]
                self.add(where, f"свойство «{p.name}:» не для «{prop}: {part.prop(prop)}»")
            else:
                self.out.append(f"{self.place(where)}: лишнее свойство «{p.name}:». {_EXTRA}{SEE_SYNTAX}")

        for pr in allowed:
            if pr.required and pr.name not in seen:
                self.add(where, f"нет свойства «{pr.name}:»")

        order = [n for n in seen if n in names]

        if order != sorted(order, key=names.index):
            self.add(where, f"свойства не по порядку. Порядок: {', '.join(n + ':' for n in names if n in order)}")
