"""Скомпилированные правила над привязанными частями AST."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..common import Diagnostic
from ..formats import Cardinality, PartSchema, PropertySchema, SchemaCatalog


@dataclass(frozen=True)
class Selector:
    """key сохраняет запись профиля; part/property уже разрешены в данном Registry."""

    # Исходная запись format.Label[.Property] для сообщений.
    key: str
    # Имя выбранного формата.
    format: str
    # Разрешённое объявление части в этом каталоге.
    part: PartSchema
    # Разрешённое свойство; None для выбора самих частей.
    property: PropertySchema | None = None


@dataclass(frozen=True)
class Assertion:
    """Проверенный литерал equals/when либо Cardinality для count/coverage."""

    # Проверенная область выбора данных.
    selector: Selector
    # Литерал для equals/when или кратность для count/coverage.
    value: str | Cardinality


@dataclass(frozen=True)
class Guard:
    """Правила для событий before; все подходящие when и проверки соединены И."""

    # События, перед которыми выполняются проверки.
    before: tuple[str, ...]
    # Условия применимости; все условия должны выполняться.
    when: tuple[Assertion, ...] = ()
    # Ограничения числа выбранных частей.
    count: tuple[Assertion, ...] = ()
    # Проверки значений свойств каждой выбранной части.
    equals: tuple[Assertion, ...] = ()
    # Кратность разных частей-источников, ссылающихся на каждую цель.
    coverage: tuple[Assertion, ...] = ()


@dataclass(frozen=True)
class Profile:
    """Правила, скомпилированные для catalog; ссылка предотвращает смешение Registry."""

    # Все группы правил, выполняемые перед подходящим событием.
    guards: tuple[Guard, ...] = ()
    # Версия формата данных профиля.
    version: int = 1
    # Каталог, к которому привязаны селекторы; защищает от смешения схем.
    catalog: SchemaCatalog | None = field(default=None, repr=False, compare=False)


@dataclass
class ProfileResult:
    """Целый профиль либо диагностика; частичные правила не публикуются."""

    # Целый проверенный профиль либо None при ошибках.
    profile: Profile | None
    # Ошибки в порядке обнаружения; пустой список при успехе.
    diagnostics: list[Diagnostic] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.profile is not None and not self.diagnostics
