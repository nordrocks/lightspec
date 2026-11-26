"""Публичный синтаксический API: исходник → токены → AST → текст.

Общий Lexer передаётся Parser через конструктор. Ни один из этих сервисов
не знает схем, Workspace или файловой системы.
"""

from .lexer import Lexer, LexMode, LexResult, Token, TokenKind
from .parser import Parser
from .serializer import Serializer


__all__ = ["Lexer", "LexMode", "LexResult", "Parser", "Serializer", "Token", "TokenKind"]
