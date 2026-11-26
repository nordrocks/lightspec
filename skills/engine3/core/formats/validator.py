"""Проверка полного документа по схеме без поиска внешних объектов."""

from __future__ import annotations

from collections import defaultdict

from ..identifiers import valid_id
from ..models.common import Span
from ..models.formats import (
    EnumType, PartBinding, PartSchema, PendingReference, PropertySchema, ReferenceListType,
    ReferenceType, SchemaCatalog, TextType, ValidationResult, When,
)
from ..models.syntax import (
    AnnotationItemSyntax, AtomSyntax, CodeBlockSyntax, DocumentSyntax, PartSyntax,
    PropertySyntax, ReferenceSyntax, StringSyntax, SymbolSyntax,
)
from .annotations import Annotations


class DocumentValidator:
    """Проверяет полный документ по SchemaCatalog без изменения его AST.

    Каталог должен быть результатом успешной компиляции. Проверки касаются
    структуры, значений и формы/локальных повторов ID. Ссылки на конкретные
    объекты не разрешаются: их ожидаемые типы возвращаются в PendingReference.
    """

    def __init__(self, catalog: SchemaCatalog) -> None:
        self.catalog = catalog

    def validate(self, document: DocumentSyntax) -> ValidationResult:
        """Выбрать схему по type Header и проверить документ в отдельном состоянии.

        Например, Type: "model" разбирается Parser, но будет отвергнут
        здесь, если Type объявлен enum. result.ok не подтверждает наличие
        целей ссылок в проекте — это следующая, междокументная проверка.
        """
        return _Validation(self.catalog, document).run()


class _Validation:
    """Один обход документа: диагностика, привязки схем и увиденные ID.

    Состояние не переносится между вызовами validate: повторный просмотр
    того же документа не создаёт ложных коллизий ID.
    """

    def __init__(self, catalog: SchemaCatalog, document: DocumentSyntax) -> None:
        self.catalog = catalog
        self.result = ValidationResult(document)
        self.annotations = Annotations(self.result.diagnostics, "doc")
        # Первое объявление ID внутри этого документа для диагностики повторов.
        self.ids: dict[str, Span | None] = {}

    def error(
        self,
        code: str,
        message: str,
        span: Span | None,
        related: Span | None = None,
    ) -> None:
        self.annotations.error(code, message, span, related)

    def run(self) -> ValidationResult:
        """Проверить Header и запустить обход, если схему удалось выбрать."""
        document = self.result.document

        if len(document.parts) != 1:
            self.error("header_count", "A document needs exactly one Header", document.span)

        if not document.parts:
            return self.result

        root = document.parts[0]
        items = self.annotations.read(root.annotation, {"type", "id"}, {"type"}, root.span)
        type_item = items.get("type")

        if type_item is None:
            return self.result

        if not isinstance(type_item.value, SymbolSyntax):
            self.error("annotation_value", "type requires a format symbol", type_item.span or root.span)

            return self.result

        schema = self.catalog.schemas.get(type_item.value.text)

        if schema is None:
            self.error("unknown_format", f"Unknown format {type_item.value.text}", type_item.value.span or root.span)

            return self.result

        self.part(root, schema.root, items)

        return self.result

    def part(
        self,
        part: PartSyntax[PropertySyntax],
        schema: PartSchema,
        header_items: dict[str, AnnotationItemSyntax] | None = None,
    ) -> None:
        """Проверить собственные данные части, затем её свойства и детей.

        header_items передаётся для уже прочитанной аннотации корня,
        чтобы не дублировать ошибки её параметров.
        """
        self.result.bindings.append(PartBinding(part, schema))
        owner = part.span or schema.span

        if part.level != schema.level:
            self.error("part_level", f"{schema.label} must have heading level {schema.level}",
                       part.title.span or owner, schema.title_span)

        if not part.title.text.strip() or any(char in part.title.text for char in "\r\n"):
            self.error("title", "A heading needs a nonempty one-line title", part.title.span or owner)
        elif schema.title is not None and part.title.text != schema.title:
            self.error("title", f"Expected heading {schema.title}", part.title.span or owner, schema.title_span)

        items = header_items if header_items is not None else self.annotations.read(
            part.annotation, {"id"} if schema.identifiable else set(), set(), owner)
        self.identity(part, schema, items)
        # Непустые Fields/Steps у ребёнка не заменяют описание самого Element.
        body = "".join(item.raw if isinstance(item, CodeBlockSyntax) else item.text for item in part.body)

        if schema.body == "required" and not body.strip():
            self.error("missing_body", f"{schema.label} requires its own body", owner, schema.span)
        elif schema.body == "none" and body.strip():
            self.error("forbidden_body", f"{schema.label} cannot have a body", owner, schema.span)

        values = self.properties(part, schema)
        self.children(part, schema, values)

    def identity(
        self,
        part: PartSyntax[PropertySyntax],
        schema: PartSchema,
        items: dict[str, AnnotationItemSyntax],
    ) -> None:
        """Проверить требуемый ID и его повтор среди проверяемых частей документа."""
        item = items.get("id")
        owner = part.span or schema.span

        if item is None:
            if schema.identifiable:
                self.error("missing_id", f"{schema.label} requires an id", owner, schema.span)

            return

        # Недопустимый id у неадресуемой части уже отмечен при чтении аннотации.
        if not schema.identifiable:
            return

        if not isinstance(item.value, StringSyntax) or not valid_id(item.value.text):
            self.error("invalid_id", "id requires a string containing 16 lowercase Base32 characters",
                       item.span or owner)
        elif item.value.text in self.ids:
            self.error("duplicate_id", f"Duplicate id {item.value.text}",
                       item.span or owner, self.ids[item.value.text])
        else:
            self.ids[item.value.text] = item.span or owner

    def properties(
        self,
        part: PartSyntax[PropertySyntax],
        schema: PartSchema,
    ) -> dict[str, str | None]:
        """Проверить строки и вернуть значения дискриминаторов для when детей.

        Сначала собираются повторы и проверяются дискриминаторы, затем
        применимость, обязательность, типы и порядок зависимых свойств.
        Так неверный Type не порождает каскад ошибок у всех его вариантов.
        """
        declarations = {prop.name: prop for prop in schema.properties}
        groups: dict[str, list[PropertySyntax]] = defaultdict(list)

        for prop in part.properties:
            name = prop.name.text
            groups[name].append(prop)
            self.annotations.read(prop.annotation, set(), set(), prop.span)

            if name not in declarations:
                self.error("unknown_property", f"Unknown property {name}", prop.name.span or part.span)

            if len(groups[name]) == 2:
                self.error("duplicate_property", f"Property {name} occurs more than once",
                           prop.name.span or part.span, groups[name][0].span)

        declarations_with_conditions: tuple[PropertySchema | PartSchema, ...] = (*schema.properties, *schema.children)
        controllers = {item.when.property for item in declarations_with_conditions
                       if item.when is not None}
        values: dict[str, str | None] = {}
        checked = set()

        # Сначала проверяем свойства, от которых зависят условия when.
        # None означает неизвестное значение, а не несовпадение с условием.
        for name in sorted(controllers):
            declaration = declarations[name]  # Наличие гарантирует компилятор схем.
            occurrences = groups.get(name, ())
            checked.add(name)

            if not occurrences:
                self.error("missing_discriminator", f"Condition property {name} is required to evaluate when",
                           part.span or schema.span, declaration.span)
                values[name] = None
            elif len(occurrences) != 1:
                values[name] = None
            else:
                valid = self.value(occurrences[0], declaration, part)
                atom = occurrences[0].value.items[0]
                values[name] = atom.text if valid and isinstance(atom, SymbolSyntax) else None

        active = {prop.name: self.condition(prop.when, values) for prop in schema.properties}

        for declaration in schema.properties:
            occurrences = groups.get(declaration.name, ())
            applies = active[declaration.name]

            if applies is None:
                # Неизвестное условие не означает запрет или обязательность.
                # Ошибка дискриминатора уже объясняет невозможность проверки.
                continue

            if not applies:
                for prop in occurrences:
                    self.error("forbidden_property", f"Property {declaration.name} is forbidden by when",
                               prop.span or part.span, declaration.span)

                continue

            if not occurrences and declaration.name not in checked and declaration.count.minimum:
                self.error("missing_property", f"Property {declaration.name} is required",
                           part.span or schema.span, declaration.span)

            if declaration.name not in checked:
                for prop in occurrences:
                    self.value(prop, declaration, part)

        ranks = {prop.name: rank for rank, prop in enumerate(schema.properties)}
        highest = -1

        for prop in part.properties:
            if active.get(prop.name.text) is not True:
                continue

            rank = ranks[prop.name.text]

            if rank < highest:
                self.error("property_order", f"Property {prop.name.text} is out of schema order",
                           prop.span or part.span, declarations[prop.name.text].span)

            highest = max(highest, rank)

        return values

    def value(
        self,
        prop: PropertySyntax,
        schema: PropertySchema,
        owner: PartSyntax[PropertySyntax],
    ) -> bool:
        """Проверить форму/содержимое значения и собрать оформленные ссылки.

        Один ValueSyntax используется и для скаляров, и для списков:
        количество атомов проверяется здесь, отдельно от count строки.
        Валидные ссылки добавляются даже при других ошибках документа;
        вызывающая сторона должна учитывать result.ok.
        """
        items = prop.value.items
        value_type = schema.value_type
        span = prop.value.span or prop.span or owner.span or schema.span

        expected: type[AtomSyntax]

        if isinstance(value_type, ReferenceListType):
            expected = ReferenceSyntax
            valid_shape = bool(items) and all(isinstance(item, expected) for item in items)
        else:
            expected = StringSyntax if isinstance(value_type, TextType) else (
                SymbolSyntax if isinstance(value_type, EnumType) else ReferenceSyntax)
            valid_shape = len(items) == 1 and isinstance(items[0], expected)

        if not valid_shape:
            name = "one string" if expected is StringSyntax else (
                "one enum symbol" if expected is SymbolSyntax else (
                    "one or more references" if isinstance(value_type, ReferenceListType) else "one reference"))
            self.error("value_type", f"{schema.name} requires {name}", span, schema.span)

            return False

        if isinstance(value_type, TextType):
            assert isinstance(items[0], StringSyntax)  # Форму проверили выше.

            if not items[0].text.strip() or any(char in items[0].text for char in "\r\n"):
                self.error("text_value", f"{schema.name} requires nonempty one-line text", span, schema.span)

                return False
        elif isinstance(value_type, EnumType):
            assert isinstance(items[0], SymbolSyntax)

            if items[0].text not in value_type.members:
                self.error("enum_value", f"Unknown {value_type.owner}.{value_type.name} member {items[0].text}",
                           span, value_type.span)

                return False
        elif isinstance(value_type, (ReferenceType, ReferenceListType)):
            reference = value_type.reference if isinstance(value_type, ReferenceListType) else value_type
            seen: dict[str, Span | None] = {}
            valid = True

            for item in items:
                assert isinstance(item, ReferenceSyntax)

                if not item.label or any(char in item.label for char in "\r\n"):
                    self.error("reference_label", "A reference label must be nonempty and fit on one line",
                               item.label_span or span)
                    valid = False
                elif not valid_id(item.target):
                    self.error("reference_id", f"Invalid reference id {item.target}", item.target_span or span)
                    valid = False
                elif item.target in seen:
                    self.error("duplicate_reference", f"Duplicate reference {item.target}",
                               item.span or span, seen[item.target])
                    valid = False
                else:
                    seen[item.target] = item.span or span
                    self.result.references.append(PendingReference(item, reference, owner, prop))

            return valid

        return True

    @staticmethod
    def condition(condition: When | None, values: dict[str, str | None]) -> bool | None:
        """Три результата when: True применим, False запрещён, None неизвестен.

        Type=model для условия Type:operation даст False; отсутствующий
        или неверный Type даст None. Отсутствие самого when даёт True.
        """
        if condition is None:
            return True

        value = values.get(condition.property)

        return None if value is None else value in condition.alternatives

    def children(
        self,
        part: PartSyntax[PropertySyntax],
        schema: PartSchema,
        values: dict[str, str | None],
    ) -> None:
        """Сопоставить детей, проверить when, порядок и count у этого родителя.

        Например, второе Notes при count=0..1 остаётся Notes и даёт ошибку
        количества; оно не превращается в экземпляр свободного <text>.
        """
        fixed = {child.title: index for index, child in enumerate(schema.children) if child.title is not None}
        free = next((index for index, child in enumerate(schema.children) if child.title is None), None)
        states = [self.condition(child.when, values) for child in schema.children]
        counts = [0] * len(schema.children)
        # Ранг объявления может только расти: A, A, B допустимо,
        # A, B, A нарушает порядок, даже если count(A) разрешает повторы.
        highest = -1

        for child in part.children:
            # Сначала выбираем объявление, затем проверяем when, порядок и количество.
            index = fixed.get(child.title.text, free)

            if index is None:
                self.error("unknown_part", f"Unexpected heading {child.title.text}", child.title.span or child.span)
                continue

            declaration = schema.children[index]
            counts[index] += 1

            if states[index] is None:
                continue

            if not states[index]:
                self.error("forbidden_part", f"Part {declaration.label} is forbidden by when",
                           child.span or part.span, declaration.span)
                continue

            if index < highest:
                self.error("part_order", f"Part {declaration.label} is out of schema order",
                           child.title.span or child.span, declaration.span)

            highest = max(highest, index)
            self.part(child, declaration)

        for index, declaration in enumerate(schema.children):
            if states[index] is True and not declaration.count.allows(counts[index]):
                self.error("part_count", f"Part {declaration.label} requires count {declaration.count}, found {counts[index]}",
                           part.span or schema.span, declaration.span)
