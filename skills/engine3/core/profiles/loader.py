"""Профиль Markdown/JSON; файловый ввод остаётся в адаптере."""

from __future__ import annotations

from dataclasses import replace
import json
from typing import Iterable, Iterator

from ..models.common import Diagnostic, Source, Span
from ..models.formats import SchemaCatalog
from ..models.profiles import ProfileResult
from ..models.syntax import CodeBlockSyntax, PartSyntax, PropertySyntax
from ..syntax import Lexer, Parser
from .compiler import ProfileCompiler


def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Собрать JSON-объект, отклоняя повторные ключи вместо потери первого значения."""
    result = {}

    for key, value in pairs:
        if key in result:
            raise ValueError(f'Duplicate JSON key: {key}')

        result[key] = value

    return result


class ProfileLoader:
    """Читает JSON-профиль целиком или из единственного блока Markdown."""

    def __init__(self, catalog: SchemaCatalog) -> None:
        self.compiler = ProfileCompiler(catalog)

    def parse(self, source: Source) -> ProfileResult:
        """Извлечь JSON, скомпилировать профиль и привязать ошибки к исходному тексту."""
        content = source.text
        span: Span | None = source.span()

        if not content.lstrip().startswith('{'):
            parsed = Parser(Lexer()).parse_document(source)

            if parsed.tree is None or parsed.diagnostics:
                return ProfileResult(None, parsed.diagnostics)

            def blocks(parts: Iterable[PartSyntax[PropertySyntax]]) -> Iterator[CodeBlockSyntax]:
                for part in parts:
                    yield from (item for item in part.body if isinstance(item, CodeBlockSyntax) and item.info == 'json')
                    yield from blocks(part.children)

            found = list(blocks(parsed.tree.parts))

            if len(found) != 1:
                return ProfileResult(None, [Diagnostic('profile.block', 'A profile needs exactly one JSON block', parsed.tree.span)])

            content = found[0].content
            span = found[0].content_span or found[0].span

        try:
            data = json.loads(content, object_pairs_hook=unique_object)
        except ValueError as error:
            return ProfileResult(None, [Diagnostic('profile.json', str(error), span)])

        result = self.compiler.compile(data)
        result.diagnostics = [replace(item, span=item.span or span) for item in result.diagnostics]

        return result
