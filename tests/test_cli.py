"""Offline tests for the mirea-mcp CLI shell."""
from __future__ import annotations

from typing import Any

import pytest
from typer.testing import CliRunner

import mirea_mcp.cli as cli
from mirea_mcp.settings import Resolved, Source

runner = CliRunner()


@pytest.fixture(autouse=True)
def no_server(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []

    def fake_run(**kwargs: Any) -> None:
        calls.append(kwargs)

    monkeypatch.setattr(cli.server, "main", lambda: calls.append({"stdio": True}))
    monkeypatch.setattr(cli.server.mcp, "run", fake_run)
    return calls


# --- parser -------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("8080", ("127.0.0.1", 8080)),
        ("0.0.0.0:9000", ("0.0.0.0", 9000)),
        ("localhost:1", ("localhost", 1)),
    ],
)
def test_parse_http_target(raw: str, expected: tuple[str, int]) -> None:
    assert cli._parse_http_target(raw) == expected


@pytest.mark.parametrize("raw", ["", "host:", "host:port"])
def test_parse_http_target_rejects_bad(raw: str) -> None:
    with pytest.raises(ValueError):
        cli._parse_http_target(raw)


# --- basics -------------------------------------------------------------


def test_bare_help_shows_usage() -> None:
    result = runner.invoke(cli.app, [])
    assert result.exit_code == 0
    assert "Usage:" in result.output
    assert "serve" in result.output


def test_version() -> None:
    result = runner.invoke(cli.app, ["--version"])
    assert result.exit_code == 0
    assert result.output.startswith("mirea-mcp ")

def test_help_lists_mcp_tools() -> None:
    result = runner.invoke(cli.app, ["--help"])
    assert result.exit_code == 0
    assert "MCP tools (exposed via" in result.output
    assert "mirea_status" in result.output
    assert "Проверить состояние подключения" in result.output
    assert "mirea_submit_find" in result.output


def test_bare_help_lists_mcp_tools() -> None:
    result = runner.invoke(cli.app, [])
    assert result.exit_code == 0
    assert "mirea_status" in result.output


# --- config show ---------------------------------------------------------


def test_config_empty_state(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> None:
    monkeypatch.setattr(cli.settings, "get_email", lambda: None)
    monkeypatch.setattr(cli.settings, "get_password", lambda: None)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    result = runner.invoke(cli.app, ["config"])
    assert result.exit_code == 0
    assert "email: (not set)" in result.output
    assert "password: (not set)" in result.output


def test_config_shows_env_provenance(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        cli.settings, "get_email", lambda: Resolved("a@b.c", Source.ENV, "MIREA_LOGIN")
    )
    monkeypatch.setattr(cli.settings, "get_password", lambda: None)
    result = runner.invoke(cli.app, ["config"])
    assert result.exit_code == 0
    assert "email: a@b.c, comes from MIREA_LOGIN (env)" in result.output
    assert "password: (not set)" in result.output


def test_config_password_keychain_never_shows_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(cli.settings, "get_email", lambda: None)
    monkeypatch.setattr(
        cli.settings, "get_password", lambda: Resolved("hunter2", Source.KEYCHAIN, "")
    )
    result = runner.invoke(cli.app, ["config"])
    assert result.exit_code == 0
    assert "password: comes from keychain" in result.output
    assert "hunter2" not in result.output


def test_config_password_env_provenance(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli.settings, "get_email", lambda: None)
    monkeypatch.setattr(
        cli.settings, "get_password", lambda: Resolved("hunter2", Source.ENV, "MIREA_PASSWORD")
    )
    result = runner.invoke(cli.app, ["config"])
    assert "password: comes from MIREA_PASSWORD (env)" in result.output
    assert "hunter2" not in result.output


def test_config_password_plaintext_provenance(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli.settings, "get_email", lambda: None)
    monkeypatch.setattr(
        cli.settings,
        "get_password",
        lambda: Resolved("hunter2", Source.PLAINTEXT, "/home/u/.config/mirea/config.toml"),
    )
    result = runner.invoke(cli.app, ["config"])
    assert "password: comes from /home/u/.config/mirea/config.toml (plaintext)" in result.output
    assert "hunter2" not in result.output


# --- config: downloads_dir -----------------------------------------------


def test_config_shows_downloads_dir_default(monkeypatch: pytest.MonkeyPatch) -> None:
    from pathlib import Path

    monkeypatch.setattr(cli.settings, "get_email", lambda: None)
    monkeypatch.setattr(cli.settings, "get_password", lambda: None)
    monkeypatch.setattr(
        cli.settings,
        "get_downloads_dir",
        lambda: Resolved(str(Path.home() / "Downloads" / "mirea"), Source.DEFAULT, ""),
    )
    result = runner.invoke(cli.app, ["config"])
    assert result.exit_code == 0
    assert "downloads_dir:" in result.output
    assert "(default)" in result.output


def test_config_shows_downloads_dir_env_provenance(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli.settings, "get_email", lambda: None)
    monkeypatch.setattr(cli.settings, "get_password", lambda: None)
    monkeypatch.setattr(
        cli.settings,
        "get_downloads_dir",
        lambda: Resolved("/tmp/dl", Source.ENV, "MIREA_DOWNLOADS_DIR"),
    )
    result = runner.invoke(cli.app, ["config"])
    assert result.exit_code == 0
    assert "downloads_dir: /tmp/dl, comes from MIREA_DOWNLOADS_DIR (env)" in result.output


def test_config_shows_downloads_dir_file_provenance(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli.settings, "get_email", lambda: None)
    monkeypatch.setattr(cli.settings, "get_password", lambda: None)
    monkeypatch.setattr(
        cli.settings,
        "get_downloads_dir",
        lambda: Resolved("/tmp/dl", Source.FILE, "/home/u/.config/mirea/config.toml"),
    )
    result = runner.invoke(cli.app, ["config"])
    assert result.exit_code == 0
    assert "downloads_dir: /tmp/dl, comes from /home/u/.config/mirea/config.toml (file)" in (
        result.output
    )


def test_config_set_downloads_dir(monkeypatch: pytest.MonkeyPatch) -> None:
    stored: dict[str, str] = {}
    monkeypatch.setattr(cli.settings, "set_downloads_dir", lambda v: stored.update(dir=v))
    result = runner.invoke(cli.app, ["config", "set", "--downloads-dir", "/tmp/dl"])
    assert result.exit_code == 0
    assert stored == {"dir": "/tmp/dl"}
    assert "Downloads dir stored." in result.output


def test_config_set_downloads_dir_alone_never_prompts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli.settings, "set_downloads_dir", lambda v: None)
    result = runner.invoke(cli.app, ["config", "set", "--downloads-dir", "/tmp/dl"], input="")
    assert result.exit_code == 0


# --- config set ----------------------------------------------------------

def test_config_set_email_inline_then_shown(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    stored: dict[str, str] = {}
    monkeypatch.setattr(cli.settings, "set_email", lambda v: stored.setdefault("email", v))
    monkeypatch.setattr(
        cli.settings,
        "get_email",
        lambda: Resolved(stored["email"], Source.FILE, "config.toml") if "email" in stored else None,
    )
    monkeypatch.setattr(cli.settings, "get_password", lambda: None)

    result = runner.invoke(cli.app, ["config", "set", "--email", "smoke-test@example.com"])
    assert result.exit_code == 0
    assert stored["email"] == "smoke-test@example.com"

    result = runner.invoke(cli.app, ["config"])
    assert "email: smoke-test@example.com, comes from config.toml" in result.output


def test_config_set_password_hidden_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    stored: dict[str, str] = {}
    monkeypatch.setattr(cli.settings, "set_email", lambda v: None)
    monkeypatch.setattr(cli.settings, "set_password", lambda v: stored.setdefault("pw", v))
    result = runner.invoke(
        cli.app, ["config", "set", "--email", "a@b.c", "--password"], input="secret\n"
    )
    assert result.exit_code == 0
    assert stored["pw"] == "secret"
    assert "secret" not in result.output


def test_config_set_password_alone_never_touches_email(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, str]] = []
    monkeypatch.setattr(
        cli.settings, "set_email", lambda v: calls.append(("email", v))
    )
    monkeypatch.setattr(
        cli.settings, "set_password", lambda v: calls.append(("password", v))
    )
    monkeypatch.setattr(cli.settings, "get_email", lambda: None)
    result = runner.invoke(cli.app, ["config", "set", "--password"], input="pw1\n")
    assert result.exit_code == 0
    assert calls == [("password", "pw1")]
    assert "pw1" not in result.output
    assert cli.settings.get_email() is None


def test_config_set_email_alone_never_touches_password(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, str]] = []
    monkeypatch.setattr(
        cli.settings, "set_email", lambda v: calls.append(("email", v))
    )
    monkeypatch.setattr(
        cli.settings, "set_password", lambda v: calls.append(("password", v))
    )
    result = runner.invoke(cli.app, ["config", "set", "--email", "x@y.z"])
    assert result.exit_code == 0
    assert calls == [("email", "x@y.z")]


def test_config_set_bare_prompts_both_in_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, str]] = []
    monkeypatch.setattr(
        cli.settings, "set_email", lambda v: calls.append(("email", v))
    )
    monkeypatch.setattr(
        cli.settings, "set_password", lambda v: calls.append(("password", v))
    )
    monkeypatch.setattr(cli.settings, "get_email", lambda: None)
    result = runner.invoke(cli.app, ["config", "set"], input="x@y.z\npw2\n")
    assert result.exit_code == 0
    assert calls == [("email", "x@y.z"), ("password", "pw2")]


# --- config unset ---------------------------------------------------------


def test_config_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    unset: list[str] = []
    monkeypatch.setattr(cli.settings, "unset_email", lambda: unset.append("email"))
    monkeypatch.setattr(cli.settings, "unset_password", lambda: unset.append("password"))
    result = runner.invoke(cli.app, ["config", "unset", "--email", "--password"])
    assert result.exit_code == 0
    assert unset == ["email", "password"]


def test_config_unset_requires_flag() -> None:
    result = runner.invoke(cli.app, ["config", "unset"])
    assert result.exit_code == 1


# --- serve ----------------------------------------------------------------


def test_serve_unconfigured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli.settings, "is_configured", lambda: False)
    result = runner.invoke(cli.app, ["serve"])
    assert result.exit_code == 1
    assert "Not configured — run: mirea-mcp setup" in result.output


def test_serve_configured_runs_stdio(
    monkeypatch: pytest.MonkeyPatch, no_server: list[dict[str, Any]]
) -> None:
    monkeypatch.setattr(cli.settings, "is_configured", lambda: True)
    result = runner.invoke(cli.app, ["serve"])
    assert result.exit_code == 0
    assert {"stdio": True} in no_server


def test_serve_http_runs_http(
    monkeypatch: pytest.MonkeyPatch, no_server: list[dict[str, Any]]
) -> None:
    monkeypatch.setattr(cli.settings, "is_configured", lambda: True)
    monkeypatch.setattr(cli, "_fastmcp_transport_name", lambda: "http")
    result = runner.invoke(cli.app, ["serve", "--http", "127.0.0.1:8080"])
    assert result.exit_code == 0
    assert no_server and no_server[-1].get("host") == "127.0.0.1"
    assert no_server[-1].get("port") == 8080


def test_setup_stores_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    stored: dict[str, str] = {}
    monkeypatch.setattr(cli.settings, "get_email", lambda: None)
    monkeypatch.setattr(cli.settings, "set_email", lambda v: stored.setdefault("email", v))
    monkeypatch.setattr(cli.settings, "set_password", lambda v: stored.setdefault("pw", v))
    result = runner.invoke(cli.app, ["setup"], input="a@b.c\npw123\n")
    assert result.exit_code == 0
    assert stored == {"email": "a@b.c", "pw": "pw123"}
    assert "pw123" not in result.output
