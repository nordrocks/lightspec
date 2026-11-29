"""Извлечение технической декларации без интерпретации авторских разделов."""

from __future__ import annotations

from ..models.common import Diagnostic, Source, Span
from ..models.formats.descriptions import FormatDescription
from ..models.syntax import CodeBlockSyntax, ParseResult, PartSyntax, PropertySyntax, StringSyntax
from ..syntax import LexMode, Parser, TokenKind
from .loader import schema_diagnostics


def author_body(source: Source, root: PartSyntax[PropertySyntax], hidden: list[Span]) -> str:
    """Сохранить Markdown после заголовка, исключив только машинные диапазоны."""
    assert root.span is not None
    end = root.span.end
    newline = source.text.find("\n", root.span.start, end)
    start = newline + 1 if newline >= 0 else end
    cursor = start
    chunks = []
    for span in sorted(hidden, key=lambda item: item.start):
        left, right = max(start, span.start), min(end, span.end)
        if right <= left:
            continue
        chunks.append(source.text[cursor:left])
        cursor = right
    chunks.append(source.text[cursor:end])
    return "".join(chunks).strip("\r\n")


class DescriptionLoader:
    def __init__(self, parser: Parser) -> None:
        self.parser = parser

    def parse(self, source: Source) -> ParseResult[FormatDescription]:
        parsed = self.parser.parse_document(source)
        if parsed.tree is None or parsed.diagnostics:
            return ParseResult(None, schema_diagnostics(parsed.diagnostics))
        document = parsed.tree

        def fail(code: str, message: str) -> ParseResult[FormatDescription]:
            return ParseResult(None, [Diagnostic("schema." + code, message, document.span)])

        if len(document.parts) != 1 or document.parts[0].level != 1:
            return fail("description_root", "A format description requires one level-1 heading")
        root = document.parts[0]
        declarations: list[tuple[PartSyntax[PropertySyntax], CodeBlockSyntax]] = []
        pending = [root]
        while pending:
            part = pending.pop()
            declarations.extend((part, block) for block in part.body
                                if isinstance(block, CodeBlockSyntax) and block.info == "lightspec")
            pending.extend(part.children)
        if len(declarations) != 1:
            return fail("description_block", "A description requires exactly one lightspec declaration block")
        owner, block = declarations[0]
        assert block.content_span is not None and block.span is not None
        metadata = {}
        for prop in owner.properties:
            if (prop.name.text not in {"Purpose", "Placement"} or prop.name.text in metadata
                    or prop.annotation is not None or len(prop.value.items) != 1
                    or not isinstance(prop.value.items[0], StringSyntax)
                    or not prop.value.items[0].text.strip()):
                return ParseResult(None, [Diagnostic("schema.description_metadata",
                    "A declaration requires unique, nonempty string Purpose and Placement", prop.span)])
            metadata[prop.name.text] = prop.value.items[0].text
        scanned = self.parser.lexer.scan(block.content_span, LexMode.SCHEMA)
        if not scanned.ok:
            return ParseResult(None, schema_diagnostics(scanned.diagnostics))
        first = next(token for token in scanned.tokens if token.kind != TokenKind.EOL)
        is_extension = first.kind != TokenKind.LBRACE
        if is_extension and metadata:
            return fail("description_metadata", "Property extensions do not accept metadata")
        if not is_extension and set(metadata) != {"Purpose", "Placement"}:
            return fail("description_metadata", "A full format requires Purpose and Placement")
        schema = None
        extension = None
        if is_extension:
            result = self.parser.parse_extension(block.content_span)
            if result.tree is None or result.diagnostics:
                return ParseResult(None, schema_diagnostics(result.diagnostics))
            extension = result.tree
        else:
            full = self.parser.parse_schema(block.content_span)
            if full.tree is None or full.diagnostics:
                return ParseResult(None, schema_diagnostics(full.diagnostics))
            schema = full.tree
        hidden = [block.span]
        for prop in owner.properties:
            assert prop.span is not None
            hidden.append(prop.span)
        # Пустая техническая оболочка тоже исключается независимо от её заголовка.
        if (owner is not root and not owner.children and owner.annotation is None
                and all(item is block or (not isinstance(item, CodeBlockSyntax)
                                          and not item.text.strip()) for item in owner.body)):
            assert owner.span is not None
            hidden = [owner.span]
        return ParseResult(FormatDescription(root.title.text, author_body(source, root, hidden),
            metadata.get("Purpose"), metadata.get("Placement"), schema=schema, extension=extension))
