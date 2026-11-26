"""Сервисы схем: Registry → FormatSyntax → SchemaCatalog → проверка/создание.

FormatLoader использует syntax, SchemaCompiler разрешает объявления,
DocumentValidator проверяет экземпляры, DocumentFactory собирает их
по тем же правилам и передаёт тому же валидатору.
"""

from .compiler import SchemaCompiler
from .factory import DocumentFactory
from .loader import FormatLoader
from .validator import DocumentValidator


__all__ = ["DocumentFactory", "DocumentValidator", "FormatLoader", "SchemaCompiler"]
