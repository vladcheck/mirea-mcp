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

# Единственный account, под которым пароль живёт в keychain. Email не
# участвует в ключе: он меняется, а пароль — нет. Легаси-записи (под
# старым нейтральным именем или под email) мигрируются лениво при чтении.
KEYCHAIN_USER = "mirea-mcp"

CONFIG_DIR = Path(platformdirs.user_config_dir(SERVICE))
CONFIG_FILE: Path = CONFIG_DIR / "config.toml"


class Source(StrEnum):
    ENV = "env"  # разрешено из MIREA_LOGIN / MIREA_PASSWORD
    KEYCHAIN = "keychain"  # keychain ОС через keyring
    FILE = "file"  # config.toml
    PLAINTEXT = "plaintext"  # пароль в config.toml (fallback без keychain)
    DEFAULT = "default"  # встроенное значение по умолчанию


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


def _set_setting(section_name: str, key: str, value: str) -> None:
    data = _load_toml()
    section = data.setdefault(section_name, {})
    section[key] = value
    _save_toml(data)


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


def _legacy_keyring_usernames() -> list[str]:
    """Аккаунты, под которыми пароль мог быть записан старыми версиями."""
    email = get_email()
    return [email.value] if email is not None else []


def _keyring_get() -> str | None:
    if not _keyring_usable():
        return None
    try:
        current = keyring.get_password(SERVICE, KEYCHAIN_USER)
        if current is not None:
            return current
        # Ленивая миграция легаси-записей (email-ключ или старый fallback).
        for legacy in _legacy_keyring_usernames():
            value = keyring.get_password(SERVICE, legacy)
            if value is not None:
                keyring.set_password(SERVICE, KEYCHAIN_USER, value)
                try:
                    keyring.delete_password(SERVICE, legacy)
                except keyring.errors.KeyringError:
                    pass  # запись-сирота лучше потери пароля
                return value
    except keyring.errors.KeyringError:
        return None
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
            # Подчистить легаси-ключи, чтобы не оставлять сирот в keychain.
            for legacy in _legacy_keyring_usernames():
                try:
                    keyring.delete_password(SERVICE, legacy)
                except keyring.errors.KeyringError:
                    pass
            keyring.set_password(SERVICE, KEYCHAIN_USER, value)
            return
        except keyring.errors.KeyringError:
            pass  # fallback в файл ниже
    _set_credential("password", value)


def unset_email() -> None:
    _del_credential("email")


def unset_password() -> None:
    """Удалить пароль и из keychain, и из config.toml."""
    if _keyring_usable():
        for username in [KEYCHAIN_USER, *_legacy_keyring_usernames()]:
            try:
                keyring.delete_password(SERVICE, username)
            except keyring.errors.KeyringError:
                pass  # не задан или другой бэкенд — файл всё равно чистим
    _del_credential("password")


def is_configured() -> bool:
    """True, если и email, и пароль разрешаются (из любого источника)."""
    return get_email() is not None and get_password() is not None


# --------------------------------------------------------------- downloads_dir


DOWNLOADS_DIR_ENV = "MIREA_DOWNLOADS_DIR"

DEFAULT_DOWNLOADS_DIR = Path.home() / "Downloads" / "mirea"


def get_downloads_dir() -> Resolved:
    """Корень загрузок: MIREA_DOWNLOADS_DIR (env) > config.toml [downloads] dir
    > встроенное значение по умолчанию (~/Downloads/mirea). ADR-0001: env > файл."""
    v = _env(DOWNLOADS_DIR_ENV)
    if v:
        return Resolved(v, Source.ENV, DOWNLOADS_DIR_ENV)
    section = _load_toml().get("downloads")
    if isinstance(section, dict):
        stored = section.get("dir")
        if isinstance(stored, str) and stored:
            return Resolved(stored, Source.FILE, str(CONFIG_FILE))
    return Resolved(str(DEFAULT_DOWNLOADS_DIR), Source.DEFAULT, "")


def downloads_dir() -> Path:
    """Корень загрузок как Path (путь для записи файлов; ~ раскрывается)."""
    return Path(get_downloads_dir().value).expanduser()


def set_downloads_dir(value: str) -> None:
    """Сохранить корень загрузок в config.toml [downloads] dir (как введено)."""
    _set_setting("downloads", "dir", value)
