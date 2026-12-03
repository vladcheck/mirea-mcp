"""Offline-тесты резолвера настроек (ADR-0001): precedence, keychain fallback,
провенанс и set/unset round-trips. Без реального keychain и сети."""

import os
import stat

import keyring.errors
import pytest

from mirea_mcp import settings
from mirea_mcp.settings import Resolved, Source


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    """config.toml в tmp; env и keychain изолированы."""
    monkeypatch.setattr(settings, "CONFIG_FILE", tmp_path / "config.toml")
    monkeypatch.setattr(settings, "CONFIG_DIR", tmp_path)
    for var in ("MIREA_LOGIN", "MIREA_PASSWORD", "MIREA_STATE_DIR"):
        monkeypatch.delenv(var, raising=False)
    store: dict[tuple[str, str], str] = {}
    calls: list[str] = []

    def fake_set(service, username, value):
        calls.append(f"set:{service}:{username}")
        store[(service, username)] = value

    def fake_get(service, username):
        calls.append(f"get:{service}:{username}")
        return store.get((service, username))

    def fake_delete(service, username):
        calls.append(f"delete:{service}:{username}")
        store.pop((service, username), None)

    monkeypatch.setattr(settings.keyring, "set_password", fake_set)
    monkeypatch.setattr(settings.keyring, "get_password", fake_get)
    monkeypatch.setattr(settings.keyring, "delete_password", fake_delete)
    monkeypatch.setattr(settings, "_keyring_usable", lambda: True)
    return {"store": store, "calls": calls, "tmp": tmp_path}


# ------------------------------------------------------------- precedence


def test_email_env_beats_file(cfg, monkeypatch):
    settings.set_email("file@edu.mirea.ru")
    monkeypatch.setenv("MIREA_LOGIN", "env@edu.mirea.ru")
    r = settings.get_email()
    assert r == Resolved("env@edu.mirea.ru", Source.ENV, "MIREA_LOGIN")


def test_email_from_file_when_no_env(cfg):
    settings.set_email("file@edu.mirea.ru")
    assert settings.get_email() == Resolved(
        "file@edu.mirea.ru", Source.FILE, str(settings.CONFIG_FILE)
    )


def test_password_env_beats_keychain_and_file(cfg, monkeypatch):
    settings.set_password("keychain-pass")
    settings.set_email("user@edu.mirea.ru")
    settings._set_credential("password", "plain-pass")
    monkeypatch.setenv("MIREA_PASSWORD", "env-pass")
    r = settings.get_password()
    assert r == Resolved("env-pass", Source.ENV, "MIREA_PASSWORD")


def test_password_keychain_beats_file(cfg):
    settings.set_email("user@edu.mirea.ru")
    settings.set_password("keychain-pass")
    settings._set_credential("password", "plain-pass")
    r = settings.get_password()
    assert r == Resolved("keychain-pass", Source.KEYCHAIN, "")
    assert "plain-pass" not in cfg["store"].values() or r.source == Source.KEYCHAIN


def test_plaintext_source_when_stored_in_file(cfg):
    settings._set_credential("password", "plain-pass")
    r = settings.get_password()
    assert r == Resolved("plain-pass", Source.PLAINTEXT, str(settings.CONFIG_FILE))


# ------------------------------------------------- keychain fail / fallback


def test_plaintext_fallback_when_backend_unusable(cfg, monkeypatch):
    monkeypatch.setattr(settings, "_keyring_usable", lambda: False)
    settings.set_password("headless-pass")
    assert settings.get_password().source == Source.PLAINTEXT
    assert not cfg["calls"]


def test_plaintext_fallback_when_keyring_set_raises(cfg, monkeypatch):
    def boom(service, username, value):
        raise keyring.errors.KeyringError("no secret service")

    monkeypatch.setattr(settings.keyring, "set_password", boom)
    settings.set_password("fallback-pass")
    assert settings.get_password() == Resolved(
        "fallback-pass", Source.PLAINTEXT, str(settings.CONFIG_FILE)
    )


def test_keyring_get_failure_falls_back_to_file(cfg, monkeypatch):
    def boom(service, username):
        raise keyring.errors.KeyringError("locked")

    monkeypatch.setattr(settings.keyring, "get_password", boom)
    settings._set_credential("password", "plain-pass")
    assert settings.get_password().value == "plain-pass"


# --------------------------------------------------------------- provenance


def test_provenance_origins(cfg):
    monkey_env = Resolved("x", Source.ENV, "MIREA_LOGIN")
    assert monkey_env.origin == "MIREA_LOGIN"
    settings.set_email("user@edu.mirea.ru")
    assert settings.get_email().origin == str(settings.CONFIG_FILE)
    settings.set_password("p")
    assert settings.get_password().origin == ""  # keychain
    assert settings.get_email().source == Source.FILE


def test_keyring_username_uses_resolved_email(cfg):
    settings.set_email("user@edu.mirea.ru")
    settings.set_password("p")
    assert "set:mirea-mcp:user@edu.mirea.ru" in cfg["calls"]


def test_keyring_username_fallback_without_email(cfg):
    settings.set_password("p")
    assert "set:mirea-mcp:mirea-mcp" in cfg["calls"]


# ------------------------------------------------------------ set / unset


def test_set_email_roundtrip_and_permissions(cfg):
    settings.set_email("user@edu.mirea.ru")
    assert settings.get_email().value == "user@edu.mirea.ru"
    mode = stat.S_IMODE(settings.CONFIG_FILE.stat().st_mode)
    assert mode == 0o600
    dir_mode = stat.S_IMODE(settings.CONFIG_DIR.stat().st_mode)
    assert dir_mode == 0o700


def test_unset_email_removes_only_email(cfg):
    settings.set_email("user@edu.mirea.ru")
    settings._set_credential("password", "p")
    settings.unset_email()
    assert settings.get_email() is None
    assert settings.get_password().value == "p"


def test_unset_password_clears_keychain_and_file(cfg):
    settings.set_email("user@edu.mirea.ru")
    settings.set_password("p")
    settings._set_credential("password", "plain")
    settings.unset_password()
    assert ("mirea-mcp", "user@edu.mirea.ru") not in cfg["store"]
    assert "delete:mirea-mcp:user@edu.mirea.ru" in cfg["calls"]
    assert settings.get_password() is None


def test_unset_password_without_keychain_backend(cfg, monkeypatch):
    monkeypatch.setattr(settings, "_keyring_usable", lambda: False)
    settings._set_credential("password", "plain")
    settings.unset_password()
    assert settings.get_password() is None


def test_unset_password_tolerates_missing_keyring_entry(cfg):
    settings.unset_password()  # ничего не задано — не должно падать
    assert settings.get_password() is None


# ------------------------------------------------------------ is_configured


def test_is_configured_matrix(cfg, monkeypatch):
    assert not settings.is_configured()
    settings.set_email("user@edu.mirea.ru")
    assert not settings.is_configured()
    settings.set_password("p")
    assert settings.is_configured()
    monkeypatch.delenv("MIREA_LOGIN", raising=False)
    settings.unset_email()
    assert not settings.is_configured()


def test_env_alone_is_configured(cfg, monkeypatch):
    monkeypatch.setenv("MIREA_LOGIN", "env@edu.mirea.ru")
    monkeypatch.setenv("MIREA_PASSWORD", "env-pass")
    assert settings.is_configured()
    assert os.environ["MIREA_PASSWORD"] == "env-pass"
