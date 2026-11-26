"""Переэкспорт для обратной совместимости.

Внешний код импортирует Location из ports — теперь он в entities.py.
*View классы — конкретные сервисы, порты-абстракции удалены.
"""

from __future__ import annotations

from .entities import Location, Ref
from .views import EntitiesView as EntitiesPort
from .views import IdentifiersView as IdentifiersPort
from .views import PathsView as PathsPort
from .props import PropsView as PropsPort
from .views import SchemasView as SchemasPort
