"""Компиляция всего набора деклараций с проверкой связей между форматами."""

from __future__ import annotations

import re
from typing import AbstractSet, cast, Iterable

from ..models.common import Diagnostic, Span
from ..models.common.builtins import ENGINE_TYPES
from ..models.formats import (
    BodyRule, Cardinality, CompileResult, EnumType, PartSchema, PropertySchema,
    ReferenceListType, ReferenceTarget, ReferenceType, Schema, SchemaCatalog, TextType,
    ValueType, When,
)
from ..models.syntax import (
    AnnotationItemSyntax, ConditionSyntax, CountSyntax, ExtensionSyntax, FormatSyntax, ListTypeSyntax,
    NamedTypeSyntax, PartSyntax, PropertyDeclarationSyntax, RefTypeSyntax, SymbolSyntax,
    TypeExpressionSyntax, TextSyntax,
)
from .annotations import Annotations
from .controls import MATERIALS, with_implicit_source
from .extensions import extend_formats


_BUILTINS = {"text", "enum", "ref", "list"}
_PART_COUNTS = {(1, 1), (0, 1), (1, None), (0, None)}
_PROPERTY_COUNTS = {(1, 1), (0, 1)}


class SchemaCompiler:
    """Преобразует набор AST деклараций в совместно проверенный каталог схем.

    Не знает файлов, документов проекта или конкретных ID. В полном каталоге
    SDD добавляет системный Source адресуемым знаниям. Имена типов,
    условия и ограничения целей ref разрешаются внутри всего набора.
    Для каждого вызова создаётся отдельное состояние _Compilation.
    """

    def compile(self, definitions: Iterable[FormatSyntax], *,
                extensions: Iterable[tuple[str, ExtensionSyntax]] = ()) -> CompileResult:
        """Скомпилировать весь набор либо вернуть catalog=None с диагностикой.

        Например, compile([plan_ast, spec_ast]) разрешит ref(spec) в plan
        независимо от порядка этих AST. Частично проверенные схемы наружу
        не возвращаются, даже если ошибка обнаружена только в одном формате.
        """
        merged = extend_formats(definitions, extensions)
        if merged.tree is None:
            return CompileResult(None, merged.diagnostics)
        return _Compilation(merged.tree).run()


class _Compilation:
    """Один запуск: таблицы имён, строящиеся схемы и накопленные ошибки.

    Фазы: объявление форматов/enum → построение дерева → проверка условий
    и межформатных целей. Схемы доступны потребителю только после всех фаз.
    """

    def __init__(self, definitions: list[FormatSyntax]) -> None:
        self.definitions = definitions
        self.diagnostics: list[Diagnostic] = []
        self.annotations = Annotations(self.diagnostics, "schema")
        # Все имена объявляются до разрешения межформатных ссылок.
        self.asts: dict[str, FormatSyntax] = {}
        # Ключ включает владельца, поэтому локальные имена enum не конфликтуют.
        self.enums: dict[tuple[str, str], EnumType] = {
            ("engine", name): EnumType("engine", name, tuple(item.value for item in kind))
            for name, kind in ENGINE_TYPES.items()}
        # Промежуточные схемы публикуются только после проверки всего каталога.
        self.schemas: dict[str, Schema] = {}

    def error(
        self,
        code: str,
        message: str,
        span: Span | None,
        related: Span | None = None,
    ) -> None:
        self.annotations.error(code, message, span, related)

    def run(self) -> CompileResult:
        """Выполнить фазы с отложенным разрешением межформатных ссылок."""
        if not self.definitions:
            self.error("empty_catalog", "At least one format definition is required", None)

        # Сначала объявляем все имена: разрешение типов не зависит от порядка входа.
        for definition in self.definitions:
            items = self.annotations.read(definition.header, {"type"}, {"type"}, definition.span)
            name = self.symbol_parameter(items.get("type"), definition.span)

            if name is None:
                continue

            if name == "engine":
                self.error("builtin_redefinition", "The engine namespace is reserved", definition.span)
                continue

            if name in self.asts:
                self.error("duplicate_format", f"Format {name} is declared more than once",
                           definition.span, self.asts[name].span)
                continue

            self.asts[name] = definition
            self.declare_enums(name, definition)

        for name, definition in self.asts.items():
            if len(definition.parts) != 1 or definition.parts[0].level != 1:
                self.error("header_count", "A schema needs one level-1 Header", definition.span)
                continue

            root = self.part(name, definition.parts[0], 1, root=True)

            if root is not None:
                enums = {enum_name: value for (owner, enum_name), value in self.enums.items() if owner == name}
                self.schemas[name] = Schema(name, root, enums, definition.span)

        # Полный каталог SDD задаёт служебный Source для всех адресуемых знаний.
        # Отдельные каталоги без материалов процесса остаются общими Registry.
        if MATERIALS <= self.schemas.keys():
            self.schemas = {name: with_implicit_source(schema) for name, schema in self.schemas.items()}

        # Все деревья уже построены: ref(plan.Task) может смотреть на формат,
        # который был передан после использующего его определения.
        for schema in self.schemas.values():
            self.check_conditions(schema.root, None)

            for part in schema.root.walk():
                for prop in part.properties:
                    reference = prop.value_type

                    if isinstance(reference, ReferenceListType):
                        reference = reference.reference

                    if isinstance(reference, ReferenceType):
                        self.check_reference_targets(reference)

        if self.diagnostics:
            return CompileResult(None, self.diagnostics)

        return CompileResult(SchemaCatalog(self.schemas))

    def declare_enums(self, owner: str, definition: FormatSyntax) -> None:
        """Зарегистрировать локальные enum, проверив повторы и встроенные имена."""
        for declaration in definition.enums:
            key = owner, declaration.name.text

            if declaration.name.text in _BUILTINS:
                self.error("builtin_redefinition", f"Cannot redefine built-in type {key[1]}", declaration.name.span)
                continue

            if key in self.enums:
                self.error("duplicate_enum", f"Duplicate enum {owner}.{key[1]}",
                           declaration.name.span, self.enums[key].span)
                continue

            members: dict[str, SymbolSyntax] = {}

            for member in declaration.members:
                if member.text in members:
                    self.error("duplicate_enum_member", f"Duplicate enum member {member.text}",
                               member.span, members[member.text].span)
                else:
                    members[member.text] = member

            if not members:
                self.error("empty_enum", "An enum must have at least one member", declaration.span)

            self.enums[key] = EnumType(owner, key[1], tuple(members), declaration.span)

    def symbol_parameter(self, item: AnnotationItemSyntax | None, owner: Span | None) -> str | None:
        if item is None:
            return None

        if not isinstance(item.value, SymbolSyntax):
            self.error("annotation_value", f"{item.name.text} requires a symbol", item.span or owner)

            return None

        return item.value.text

    def count_parameter(
        self,
        item: AnnotationItemSyntax | None,
        owner: Span | None,
        allowed: AbstractSet[tuple[int, int | None]],
    ) -> Cardinality | None:
        """Проверить форму CountSyntax и разрешённые пары границ для контекста.

        Свойствам доступны 1/0..1; частям также 1..*/0..*; корню только 1.
        Это ограничения схемы, не ограничение чисел в общей грамматике.
        """
        if item is None:
            return None

        if not isinstance(item.value, CountSyntax):
            self.error("annotation_value", "count requires a number or range", item.span or owner)

            return None

        pair = item.value.minimum, item.value.maximum

        if pair not in allowed:
            self.error("count_value", f"Count {Cardinality(*pair)} is not allowed in this context",
                       item.value.span or owner)

            return None

        return Cardinality(*pair)

    def condition_parameter(
        self,
        item: AnnotationItemSyntax | None,
        owner: Span | None,
    ) -> When | None:
        """Перенести форму ConditionSyntax в When; имена проверяются позднее."""
        if item is None:
            return None

        if not isinstance(item.value, ConditionSyntax):
            self.error("annotation_value", "when requires a property condition", item.span or owner)

            return None

        value = item.value

        return When(value.property.text, tuple(member.text for member in value.alternatives),
                    value.span or owner, value.property.span)

    def part(
        self,
        owner: str,
        declaration: PartSyntax[PropertyDeclarationSyntax],
        expected_level: int,
        root: bool = False,
    ) -> PartSchema | None:
        """Скомпилировать часть с её свойствами и детьми в порядке объявления.

        owner — имя формата для локальных типов. Отсутствие ключевых
        параметров мешает построить узел; остальные ошибки собираются
        с продолжением обхода, но весь каталог всё равно будет отклонён.
        """
        if declaration.level != expected_level:
            self.error("part_level", "Schema levels must increase by exactly one", declaration.title.span)

        if not declaration.title.text.strip() or any(char in declaration.title.text for char in "\r\n"):
            self.error("title_template", "A schema heading needs a nonempty one-line title", declaration.title.span)

        title = declaration.title.text

        if title != "<text>" and re.search(r"<[^<>]*>", title):
            self.error("title_template", "Only the whole-title <text> template is supported", declaration.title.span)

        description = "".join(item.text for item in declaration.body if isinstance(item, TextSyntax))
        if (any(not isinstance(item, TextSyntax) for item in declaration.body)
                or not re.fullmatch(r'(?:\s*<!--(?:(?!-->).)*-->\s*)*', description, re.DOTALL)):
            self.error('definition_body', 'Registry descriptions must be HTML comments', declaration.span)

        items = self.annotations.read(declaration.annotation,
            {"label", "identifiable", "extendable", "count", "body", "when"}, {"label", "count", "body"}, declaration.span)
        label = self.symbol_parameter(items.get("label"), declaration.span)
        body = self.symbol_parameter(items.get("body"), declaration.span)

        if body is not None and body not in {"none", "optional", "required"}:
            self.error("body_rule", "body must be none, optional or required", items["body"].span)
            body = None

        count = self.count_parameter(items.get("count"), declaration.span,
                                     {(1, 1)} if root else _PART_COUNTS)
        identifiable = "identifiable" in items

        if identifiable and items["identifiable"].value is not None:
            self.error("annotation_value", "identifiable is a flag without a value", items["identifiable"].span)

        if "extendable" in items and items["extendable"].value is not None:
            self.error("annotation_value", "extendable is a flag without a value", items["extendable"].span)

        if root and not identifiable:
            self.error("header_identity", "The Header must be identifiable", declaration.span)

        when = self.condition_parameter(items.get("when"), declaration.span)
        properties = []
        seen: dict[str, PropertyDeclarationSyntax] = {}

        for prop in declaration.properties:
            if prop.name.text in seen:
                self.error("duplicate_property", f"Duplicate property declaration {prop.name.text}",
                           prop.name.span, seen[prop.name.text].name.span)
                continue

            seen[prop.name.text] = prop
            property_items = self.annotations.read(prop.annotation, {"count", "when"}, {"count"}, prop.span)
            prop_count = self.count_parameter(property_items.get("count"), prop.span, _PROPERTY_COUNTS)
            prop_when = self.condition_parameter(property_items.get("when"), prop.span)
            value_type = self.value_type(owner, prop.type_expr)

            if prop_count is not None and value_type is not None:
                properties.append(PropertySchema(prop.name.text, value_type, prop_count, prop_when,
                                                 prop.span, prop.description))

        children = []

        for child in declaration.children:
            compiled = self.part(owner, child, expected_level + 1)

            if compiled is not None:
                children.append(compiled)

        self.check_siblings(children)

        if label is None or body is None or count is None:
            return None

        return PartSchema(label, None if title == "<text>" else title, declaration.level,
                          identifiable, count, cast(BodyRule, body), tuple(properties), tuple(children), when,
                          declaration.span, declaration.title.span, "extendable" in items, description)

    def check_siblings(self, children: Iterable[PartSchema]) -> None:
        """Исключить неоднозначность: одинаковые названия, два <text>, повтор метки.

        Ограничение действует у одного родителя, независимо от when:
        выбор объявления по заголовку должен предшествовать проверке условия.
        """
        titles: dict[str | None, PartSchema] = {}
        labels: dict[str, PartSchema] = {}

        for child in children:
            if child.title in titles:
                message = "Only one free heading is allowed per parent" if child.title is None else f"Duplicate fixed heading {child.title}"
                self.error("ambiguous_heading", message, child.title_span, titles[child.title].title_span)
            else:
                titles[child.title] = child

            if child.label in labels:
                self.error("ambiguous_label", f"Sibling label {child.label} is ambiguous",
                           child.span, labels[child.label].span)
            else:
                labels[child.label] = child

    def value_type(self, owner: str, expression: TypeExpressionSyntax) -> ValueType | None:
        """Разрешить синтаксическое выражение в семантический тип свойства.

        kind ищется только у owner, external.kind — у явно названного
        формата. ref/list сохраняют ограничения цели; конкретных ID здесь нет.
        """
        if isinstance(expression, NamedTypeSyntax):
            parts = [part.text for part in expression.name.parts]

            if parts == ["text"]:
                return TextType()

            key = (owner, parts[0]) if len(parts) == 1 else (parts[0], parts[1])
            value = self.enums.get(key)

            if value is None:
                self.error("unknown_type", f"Unknown enum type {expression.name.text}", expression.span)

            return value

        if isinstance(expression, RefTypeSyntax):
            return ReferenceType(tuple(ReferenceTarget(target.parts[0].text,
                target.parts[1].text if len(target.parts) == 2 else None, target.span)
                for target in expression.targets))

        if isinstance(expression, ListTypeSyntax):
            reference = self.value_type(owner, expression.item)

            return ReferenceListType(reference) if isinstance(reference, ReferenceType) else None

        self.error("unknown_type", "Unsupported value type", expression.span)

        return None

    def check_conditions(self, part: PartSchema, parent: PartSchema | None) -> None:
        """Проверить when свойства в своей части, when части — в её родителе."""
        if part.when is not None:
            self.check_condition(part.when, parent)

        for prop in part.properties:
            if prop.when is not None:
                self.check_condition(prop.when, part)

        for child in part.children:
            self.check_conditions(child, part)

    def check_condition(self, condition: When, context: PartSchema | None) -> None:
        """Убедиться, что контролирующее свойство — enum с указанными членами."""
        controller = next((prop for prop in context.properties if prop.name == condition.property), None) if context else None

        if controller is None:
            self.error("when_property", f"Condition property {condition.property} is not declared in this context",
                       condition.property_span or condition.span)
        elif not isinstance(controller.value_type, EnumType):
            self.error("when_type", f"Condition property {condition.property} must have an enum type",
                       condition.property_span or condition.span, controller.span)
        else:
            for alternative in condition.alternatives:
                if alternative not in controller.value_type.members:
                    self.error("when_member", f"Unknown condition alternative {alternative}",
                               condition.span, controller.value_type.span)

    def check_reference_targets(self, reference: ReferenceType) -> None:
        """Проверить существование и адресуемость объявленных типов целей.

        ref(format) выбирает корень; ref(format.Label) требует единственную
        identifiable-часть с меткой Label во всём формате. Поиск объектов
        с конкретным ID относится к Workspace, а не компиляции.
        """
        for target in reference.targets:
            schema = self.schemas.get(target.format)

            if schema is None:
                if target.format not in self.asts:
                    self.error("reference_format", f"Unknown reference format {target.format}", target.span)

                continue  # Ошибка самой декларации уже добавлена в диагностику.

            candidates = [part for part in schema.root.walk() if part.label == target.part] if target.part else [schema.root]

            if len(candidates) != 1:
                self.error("reference_part", f"Reference target {target.format}.{target.part} is missing or ambiguous", target.span)
            elif not candidates[0].identifiable:
                self.error("reference_identity", "A reference target must be identifiable", target.span, candidates[0].span)
