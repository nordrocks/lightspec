"""Сборка зависимостей прикладных сценариев независимо от аргументов CLI."""

from __future__ import annotations

from typing import Mapping

from ..core.composition import FeatureWorkspaceComposer
from ..core.formats import DocumentValidator
from ..core.models.profiles import Profile
from ..core.process import ProcessStageChecker, ProcessStateMachine
from ..operations import StoragePort, WorkspaceLayout
from ..operations.authoring import AuthoringOperations
from ..operations.files import WorkspaceFiles
from ..operations.ports import FileImage
from ..operations.service import WorkspaceOperations
from .inputs import load_profile


def assemble_workspace(
    validator: DocumentValidator,
    storage: StoragePort,
    layout: WorkspaceLayout | None = None,
    *,
    profile: Profile | None = None,
    target_main: Mapping[str, FileImage] | None = None,
    target_feature: str | None = None,
) -> tuple[WorkspaceOperations, AuthoringOperations]:
    """Создать два сервиса с общими файлами, сборщиком и конфигурацией процесса.

    validator задаёт один каталог схем, storage — одно хранилище проекта.
    При отсутствии profile загружается стандартный профиль движка.
    target_main подменяет вход T для обоих сервисов. Состояние конкретной
    операции не создаётся до вызова соответствующего метода.
    """
    profile = load_profile(None, validator) if profile is None else profile
    files = WorkspaceFiles(storage, layout, target_main=target_main, target_feature=target_feature)
    composer = FeatureWorkspaceComposer(validator)
    checker = ProcessStageChecker(validator, composer)
    process = ProcessStateMachine(validator, profile, checker=checker)
    workspace = WorkspaceOperations(validator, files, process, composer)
    authoring = AuthoringOperations(validator, files, composer, process.configuration)

    return workspace, authoring
