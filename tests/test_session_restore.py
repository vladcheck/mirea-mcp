"""Восстановление сессии СДО и OIDC-проезд: всё без сети (MockTransport).

Главный регресс: мёртвая сохранённая сессия не должна оставлять свой
MoodleSession в cookie-jar — с ним сервер отказывает в OIDC-входе.
"""

import json

import httpx
import pytest

import mirea_mcp.sdo_client as sdo_module
from mirea_mcp import state
from mirea_mcp.config import SDO_BASE
from mirea_mcp.sdo_client import SdoClient

_MY_HTML = (
    "<html><body>"
    '<input type="hidden" name="sesskey" value="{sesskey}"/>'
    "</body></html>"
)


@pytest.fixture
def state_file(tmp_path, monkeypatch):
    """state.json в tmp; state.py разрешает пути в момент вызова."""
    path = tmp_path / "state.json"
    monkeypatch.setattr(state, "STATE_DIR", tmp_path)
    monkeypatch.setattr(state, "STATE_FILE", path)
    # чтобы _try_rest() не находил токен из .env на машине разработчика
    monkeypatch.setattr(sdo_module, "SDO_TOKEN_OVERRIDE", None)
    return path


def _write_state(*, sdo=None, pulse=None):
    st = {}
    if sdo is not None:
        st["sdo"] = sdo
    if pulse is not None:
        st["pulse"] = pulse
    state.save(st)


def _mock_client(handler) -> SdoClient:
    client = SdoClient()
    client._http = httpx.Client(
        base_url=SDO_BASE,
        timeout=5,
        follow_redirects=False,
        transport=httpx.MockTransport(handler),
        headers={"User-Agent": "mirea-mcp-test"},
    )
    return client


STALE_SDO_COOKIES = [
    {"name": "MoodleSession", "value": "DEAD",
     "domain": "online-edu.mirea.ru", "path": "/"},
]
PULSE_COOKIES = [
    {"name": "KEYCLOAK_IDENTITY", "value": "kc-identity"},
    {"name": "AUTH_SESSION_ID", "value": "kc-session"},
]


def test_stale_session_does_not_poison_oidc(state_file):
    """Мёртвый MoodleSession из state не едет в /auth/oidc/ — вход успешен."""
    _write_state(
        sdo={"mode": "oidc", "cookies": STALE_SDO_COOKIES, "saved_at": 1.0},
        pulse={"cookies": PULSE_COOKIES, "saved_at": 1.0},
    )
    oidc_cookies: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        cookie = request.headers.get("cookie", "")
        if path == "/my/":
            if "MoodleSession=DEAD" in cookie:
                # проверка живости: сервер уводит на страницу входа
                return httpx.Response(
                    302,
                    headers={"location": "/login/index.php",
                             "set-cookie": "MoodleSession=JUNK; Path=/"},
                )
            return httpx.Response(200, text=_MY_HTML.format(sesskey="skNew"))
        if path == "/auth/oidc/":
            oidc_cookies.append(cookie)
            if "MoodleSession=" in cookie:
                # отравленный jar: сервер «видит» существующую сессию и
                # отказывает в OIDC-входе
                return httpx.Response(
                    302, headers={"location": "/login/index.php"})
            return httpx.Response(
                302,
                headers={"location": "/my/",
                         "set-cookie": "MoodleSession=FRESH; Path=/"},
            )
        return httpx.Response(404)

    client = _mock_client(handler)
    assert client._ensure_mode() is None  # не кидает SdoAuthError
    assert client._mode == "oidc"
    assert client.source == "oidc"
    assert client._sesskey == "skNew"

    # в OIDC-проезд ушла только SSO-сессия Пульса, без мёртвого MoodleSession
    assert len(oidc_cookies) == 1
    assert "MoodleSession=" not in oidc_cookies[0]
    assert "KEYCLOAK_IDENTITY=kc-identity" in oidc_cookies[0]

    # новая сессия сохранена в state
    saved = json.loads(state_file.read_text(encoding="utf-8"))["sdo"]
    names = {c["name"]: c["value"] for c in saved["cookies"]}
    assert names.get("MoodleSession") == "FRESH"


def test_valid_session_is_reused_without_oidc(state_file):
    """Живая сохранённая сессия используется как есть — OIDC не вызывается."""
    _write_state(
        sdo={
            "mode": "oidc",
            "cookies": [{"name": "MoodleSession", "value": "GOOD",
                         "domain": "online-edu.mirea.ru", "path": "/"}],
            "saved_at": 1.0,
        },
    )
    oidc_hits: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/auth/oidc/":
            oidc_hits.append(path)
            raise AssertionError("OIDC-проезд не ожидался: сессия жива")
        if path == "/my/":
            return httpx.Response(200, text=_MY_HTML.format(sesskey="skOld"))
        return httpx.Response(404)

    client = _mock_client(handler)
    assert client._restore_session() is True
    assert client._mode == "oidc"
    assert client._sesskey == "skOld"
    assert oidc_hits == []


def test_legacy_mode_leaves_jar_clean(state_file):
    """Legacy-режим 'browser': куки не seeded, jar остаётся пустым."""
    _write_state(sdo={"mode": "browser", "cookies": STALE_SDO_COOKIES})

    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"HTTP-вызов не ожидался: {request.url.path}")

    client = _mock_client(handler)
    assert client._restore_session() is False
    assert list(client._http.cookies.jar) == []
