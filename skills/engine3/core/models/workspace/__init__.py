"""Модели слоя workspace; сервисы подключаются отдельно."""

from ..common.builtins import ChangeKind
from .inputs import DeltaInput, DocumentInput, IdentityDeclaration
from .queries import ContextCursor, ContextPage, Direction, ObjectContent, SearchHit, SearchPage
from .state import (
    IdIndex, NavigationLink, ObjectNode, ReferenceLabelUpdate, Relation, Workspace,
    WorkspaceDocument, WorkspaceResult, WorkspaceView,
)


# Явный публичный набор имён для импорта и статической проверки типов.
__all__ = [
    'ChangeKind',
    'DocumentInput',
    'IdentityDeclaration',
    'DeltaInput',
    'WorkspaceDocument',
    'ObjectNode',
    'Relation',
    'NavigationLink',
    'ReferenceLabelUpdate',
    'IdIndex',
    'WorkspaceView',
    'Workspace',
    'WorkspaceResult',
    'Direction',
    'ObjectContent',
    'SearchHit',
    'SearchPage',
    'ContextCursor',
    'ContextPage',
]
