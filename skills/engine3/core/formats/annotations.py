"""Общие проверки формы аннотаций с допустимыми именами из контекста."""

from __future__ import annotations

from ..models.common import Diagnostic, Span
from ..models.syntax import AnnotationItemSyntax, AnnotationSyntax


class Annotations:
    """Общие контекстные проверки аннотаций для компилятора и валидатора.

    allowed/required передаёт вызывающий компонент: одна форма {...}
    используется и в схемах, и в документах. Форма значения известного
    параметра проверяется отдельно, например count должен быть CountSyntax.
    """

    def __init__(self, diagnostics: list[Diagnostic], prefix: str) -> None:
        self.diagnostics = diagnostics
        self.prefix = prefix

    def error(
        self,
        code: str,
        message: str,
        span: Span | None,
        related: Span | None = None,
    ) -> None:
        """Добавить код с префиксом этапа и необязательной связанной позицией."""
        self.diagnostics.append(Diagnostic(self.prefix + "." + code, message, span,
                                           (related,) if related is not None else ()))

    def read(self, annotation: AnnotationSyntax | None, allowed: set[str],
             required: set[str], owner: Span | None) -> dict[str, AnnotationItemSyntax]:
        """Проверить неизвестные/повторные/отсутствующие ключи и вернуть первые.

        Например, при {body=none, body=required} сохраняется первый body,
        а ошибка связывает повтор с его исходной позицией. Это позволяет
        продолжить сбор диагностики, не считая вход корректным.
        """
        items: dict[str, AnnotationItemSyntax] = {}

        for item in annotation.items if annotation is not None else ():
            name = item.name.text

            if name in items:
                self.error("duplicate_annotation", f"Duplicate annotation parameter {name}",
                           item.name.span or owner, items[name].name.span)
                continue

            items[name] = item

            if name not in allowed:
                self.error("unknown_annotation", f"Annotation parameter {name} is not allowed here",
                           item.name.span or owner)

        for name in sorted(required - items.keys()):
            self.error("missing_annotation", f"Annotation parameter {name} is required", owner)

        return items
