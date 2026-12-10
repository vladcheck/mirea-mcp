"""Конфигурация: пути и фасад учётных данных над settings (ADR-0001).

Без side effects при импорте: ни mkdir, ни сети. Креды разрешаются лениво,
при вызове get_login()/get_password() — они могут жить в keychain и меняться
в процессе работы сервера; кэшировать их на уровне модуля нельзя.
Никогда не логировать креды.
"""

import os
from pathlib import Path

import platformdirs

from . import settings
from .settings import Resolved, Source, downloads_dir  # re-export для потребителей

__all__ = [
    "BRS_FILE",
    "PULSE_BASE",
    "SDO_BASE",
    "SDO_TOKEN_OVERRIDE",
    "STATE_DIR",
    "STATE_FILE",
    "Resolved",
    "Source",
    "downloads_dir",
    "get_login",
    "get_password",
    "is_configured",
    "state_dir",
]


def _get(key: str) -> str | None:
    v = os.environ.get(key)
    return v if v else None


# Снапшот на момент импорта; сознательно оставлен атрибутом модуля —
# тесты и sdo_client.monkeypatch-шов SDO_TOKEN_OVERRIDE на него опираются.
SDO_TOKEN_OVERRIDE: str | None = _get("MIREA_SDO_TOKEN")


def state_dir() -> Path:
    """Каталог состояния: MIREA_STATE_DIR или platformdirs user_data_dir."""
    return Path(_get("MIREA_STATE_DIR") or platformdirs.user_data_dir("mirea-mcp"))


# Атрибуты модуля: точка monkeypatch-шва для тестов (state.py разрешает
# пути по этим атрибутам в момент вызова).
STATE_DIR: Path = state_dir()
STATE_FILE: Path = STATE_DIR / "state.json"

# Копия в пакете (read-only); доступна только для чтения — записи в неё нет.
BRS_FILE: Path = Path(__file__).resolve().parent / "data" / "brs-semester.json"

SDO_BASE = "https://online-edu.mirea.ru"
PULSE_BASE = "https://pulse.mirea.ru"


def get_login() -> Resolved | None:
    """Учётная запись: env MIREA_LOGIN > keychain/config.toml (ADR-0001)."""
    return settings.get_email()


def get_password() -> Resolved | None:
    """Пароль: env MIREA_PASSWORD > keychain > config.toml (ADR-0001)."""
    return settings.get_password()


def is_configured() -> bool:
    """True, если и логин, и пароль разрешаются из любого источника."""
    return settings.is_configured()
