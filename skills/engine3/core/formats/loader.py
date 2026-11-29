"""Извлечение декларации из Registry с сохранением исходных координат."""

from __future__ import annotations

from ..models.common import Diagnostic, Source
from ..models.syntax import CodeBlockSyntax, DocumentSyntax, FormatSyntax, ParseResult
from ..syntax import Parser


class FormatLoader:
    """Извлекает AST декларации из обычного Markdown-описания формата.

    Использует переданный общий Parser дважды: для внешнего документа
    и для содержимого lightspec-блока. Не открывает файлы и не компилирует
    схему; ошибки внешнего и вложенного синтаксиса помечаются schema.
    """

    def __init__(self, parser: Parser) -> None:
        self.parser = parser

    def parse(self, source: Source | DocumentSyntax) -> ParseResult[FormatSyntax]:
        """Найти ровно один ## Registry и прямой lightspec-блок в его теле.

        Например, FormatLoader(parser).parse(Source("format.md", markdown))
        возвращает FormatSyntax с позициями в format.md. Можно передать
        уже разобранный DocumentSyntax, чтобы повторно не разбирать оболочку.
        """
        if isinstance(source, Source):
            parsed = self.parser.parse_document(source)

            if parsed.tree is None or parsed.diagnostics:
                return ParseResult(None, schema_diagnostics(parsed.diagnostics))

            document = parsed.tree
        else:
            document = source

        registries = [part for root in document.parts for part in root.children
                      if part.level == 2 and part.title.text == "Registry"]

        if len(registries) != 1:
            return ParseResult(None, [Diagnostic("schema.registry_count",
                "A format definition needs exactly one ## Registry section", document.span)])

        registry = registries[0]
        blocks = [item for item in registry.body
                  if isinstance(item, CodeBlockSyntax) and item.info == "lightspec"]

        if len(blocks) != 1:
            return ParseResult(None, [Diagnostic("schema.registry_block_count",
                "Registry needs exactly one lightspec code block", registry.span)])

        block = blocks[0]

        if block.content_span is None:
            return ParseResult(None, [Diagnostic("schema.registry_source",
                "The declaration block needs an original source range", block.span)])

        # Передаётся исходный диапазон, а не Source из block.content:
        # иначе номера строк стали бы относиться к началу кодового блока.
        declaration = self.parser.parse_schema(block.content_span)

        return ParseResult(declaration.tree, schema_diagnostics(declaration.diagnostics))



def schema_diagnostics(diagnostics: list[Diagnostic]) -> list[Diagnostic]:
    """Обозначить внешний или вложенный синтаксис как ошибку описания схемы."""
    return [Diagnostic("schema." + item.code, item.message, item.span, item.related)
            for item in diagnostics]
