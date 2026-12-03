"""Резолвер учётных данных и настроек (ADR-0001, гибридное хранилище).

Порядок разрешения: переменные окружения (MIREA_LOGIN / MIREA_PASSWORD) >
keychain ОС (только пароль, service "mirea-mcp") > config.toml в каталоге
конфигурации platformdirs. Каждый Resolved несёт провенанс (source, origin),
который показывает `mirea-mcp config` — но не сам пароль.

Пароль пишется в keychain; если backend недоступен (headless Linux без
secret-service) или запись падает — пароль падает в config.toml
([credentials] password, файл 0600) с source=PLAINTEXT.

`.env` остаётся источником bootstrap: он подгружается по CWD (find_dotenv
usecwd), реальные переменные окружения всегда сильнее (override=False).
"""

from __future__ import annotations

import os
import tempfile
import tomllib
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

import keyring
import keyring.errors
import platformdirs
from dotenv import find_dotenv, load_dotenv

# Bootstrap окружения из .env относительно CWD (не относительно пакета,
# чтобы работал и в установленном wheel). override=False: реальные env
# сильнее значений из файла.
load_dotenv(find_dotenv(usecwd=True), override=False)

SERVICE = "mirea-mcp"

# Имя пользователя (account) в keychain, когда email ещё не разрешён:
# без email нельзя построить персональный ключ, поэтому пароль кладётся
# под нейтральным service-именем и переезжает при set_email повторным
# set_password (CLI делает это сам).
KEYCHAIN_FALLBACK_USER = "mirea-mcp"

CONFIG_DIR = Path(platformdirs.user_config_dir(SERVICE))
CONFIG_FILE: Path = CONFIG_DIR / "config.toml"


class Source(StrEnum):
    ENV = "env"  # разрешено из MIREA_LOGIN / MIREA_PASSWORD
    KEYCHAIN = "keychain"  # keychain ОС через keyring
    FILE = "file"  # config.toml
    PLAINTEXT = "plaintext"  # пароль в config.toml (fallback без keychain)


@dataclass(frozen=True)
class Resolved:
    value: str
    source: Source
    origin: str  # имя env-переменной или путь config.toml; "" для keychain


# --------------------------------------------------------------- окружение


def _env(name: str) -> str | None:
    v = os.environ.get(name)
    return v if v else None


# ----------------------------------------------------------------- config.toml


def _load_toml() -> dict:
    try:
        return tomllib.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return {}


def _dump_toml(data: dict) -> str:
    """Минимальный сериализатор: таблицы со строковыми значениями."""
    lines: list[str] = []
    for section, values in data.items():
        if not isinstance(values, dict):
            continue
        lines.append(f"[{section}]")
        for k, v in values.items():
            lines.append(f"{k} = {v!r}")
        lines.append("")
    return "\n".join(lines)


def _save_toml(data: dict) -> None:
    """Атомарно записать config.toml (каталог 0700, файл 0600, best-effort)."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(CONFIG_DIR, 0o700)
    except OSError:
        pass
    fd, tmp = tempfile.mkstemp(dir=CONFIG_DIR, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(_dump_toml(data))
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, CONFIG_FILE)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def _credentials_section() -> dict:
    section = _load_toml().get("credentials")
    return section if isinstance(section, dict) else {}


def _set_credential(key: str, value: str) -> None:
    data = _load_toml()
    section = data.setdefault("credentials", {})
    section[key] = value
    _save_toml(data)


def _del_credential(key: str) -> None:
    if not CONFIG_FILE.exists():
        return
    data = _load_toml()
    section = data.get("credentials")
    if isinstance(section, dict) and key in section:
        del section[key]
        if not section:
            data.pop("credentials", None)
        _save_toml(data)


# ------------------------------------------------------------------ keychain


def _keyring_usable() -> bool:
    """False для fail-бэкендов (headless Linux без secret-service)."""
    try:
        backend = keyring.get_keyring()
        return float(getattr(backend, "priority", 0)) > 0
    except Exception:  # noqa: BLE001 — любой сбой бэкенда = нет keychain
        return False


def _keyring_username() -> str:
    """Ключ пароля в keychain = разрешённый email, иначе нейтральное имя."""
    email = get_email()
    return email.value if email else KEYCHAIN_FALLBACK_USER


def _keyring_get() -> str | None:
    if not _keyring_usable():
        return None
    try:
        return keyring.get_password(SERVICE, _keyring_username())
    except keyring.errors.KeyringError:
        return None


# ------------------------------------------------------------------- API


def get_email() -> Resolved | None:
    """MIREA_LOGIN (env) > config.toml [credentials] email; None = не задан."""
    v = _env("MIREA_LOGIN")
    if v:
        return Resolved(v, Source.ENV, "MIREA_LOGIN")
    stored = _credentials_section().get("email")
    if isinstance(stored, str) and stored:
        return Resolved(stored, Source.FILE, str(CONFIG_FILE))
    return None


def get_password() -> Resolved | None:
    """MIREA_PASSWORD (env) > keychain > config.toml [credentials] password.

    Пароль из файла помечается PLAINTEXT (fallback без keychain).
    """
    v = _env("MIREA_PASSWORD")
    if v:
        return Resolved(v, Source.ENV, "MIREA_PASSWORD")
    stored = _keyring_get()
    if stored:
        return Resolved(stored, Source.KEYCHAIN, "")
    stored = _credentials_section().get("password")
    if isinstance(stored, str) and stored:
        return Resolved(stored, Source.PLAINTEXT, str(CONFIG_FILE))
    return None


def set_email(value: str) -> None:
    """Сохранить email в config.toml [credentials] email."""
    _set_credential("email", value)


def set_password(value: str) -> None:
    """Сохранить пароль: keychain, при сбое/отсутствии бэкенда — config.toml."""
    if _keyring_usable():
        try:
            keyring.set_password(SERVICE, _keyring_username(), value)
            return
        except keyring.errors.KeyringError:
            pass  # fallback в файл ниже
    _set_credential("password", value)


def unset_email() -> None:
    _del_credential("email")


def unset_password() -> None:
    """Удалить пароль и из keychain, и из config.toml."""
    if _keyring_usable():
        try:
            keyring.delete_password(SERVICE, _keyring_username())
        except keyring.errors.KeyringError:
            pass  # не задан или другой бэкенд — файл всё равно чистим
    _del_credential("password")


def is_configured() -> bool:
    """True, если и email, и пароль разрешаются (из любого источника)."""
    return get_email() is not None and get_password() is not None
