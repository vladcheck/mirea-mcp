"""Скачивание файлов из СДО: SdoClient.download_file — всё без сети (MockTransport).

Контракт тикета #27: абсолютный путь, детерминированная перезапись,
создание dest_dir, редирект на логин — SdoAuthError с подсказкой,
HTTP-ошибка — не auth, относительный/абсолютный fileurl, имя файла
Content-Disposition → basename URL → запасное.
"""

from __future__ import annotations

from urllib.parse import quote

import httpx
import pytest

from mirea_mcp.config import SDO_BASE
from mirea_mcp.models import MireaMcpError, SdoAuthError
from mirea_mcp.sdo_client import SdoClient

_PDF = b"%PDF-1.4 fake-bytes"


def _client(handler) -> SdoClient:
    """Клиент с выставленным режимом — _ensure_mode не лезет в сеть."""
    client = SdoClient()
    client._mode = "oidc"
    client._http = httpx.Client(
        base_url=SDO_BASE,
        timeout=5,
        follow_redirects=False,
        transport=httpx.MockTransport(handler),
        headers={"User-Agent": "mirea-mcp-test"},
    )
    return client


def test_download_saves_file_and_creates_dest_dir(tmp_path):
    dest = tmp_path / "dl"  # ещё не существует

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/pluginfile.php/1/mod_assign/assignfile/1/task.pdf"
        return httpx.Response(
            200,
            headers={"content-disposition": 'attachment; filename="task-01.pdf"'},
            content=_PDF,
        )

    path, size = _client(handler).download_file(
        "https://online-edu.mirea.ru/pluginfile.php/1/mod_assign/assignfile/1/task.pdf",
        dest
    )

    assert dest.is_dir()
    assert path.is_absolute()
    assert path == dest.resolve() / "task-01.pdf"
    assert path.read_bytes() == _PDF
    assert size == len(_PDF)


def test_same_name_lands_on_same_path(tmp_path):
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(
            200,
            headers={"content-disposition": 'attachment; filename="a.pdf"'},
            content=_PDF + bytes([calls["n"]]),
        )

    client = _client(handler)
    url = "https://online-edu.mirea.ru/pluginfile.php/1/mod_assign/assignfile/1/a.pdf"
    p1, size1 = client.download_file(url, tmp_path)
    p2, size2 = client.download_file(url, tmp_path)

    assert p1 == p2
    # содержимое перезаписано второй загрузкой, «(1)»-копий нет
    assert p2.read_bytes() == _PDF + b"\x02"
    assert size1 == len(_PDF) + 1
    assert size2 == len(_PDF) + 1
    assert list(tmp_path.iterdir()) == [p2]


def test_login_redirect_is_auth_error_with_hint(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/login/index.php":
            return httpx.Response(200, text="<html>login</html>")
        return httpx.Response(303, headers={"location": "/login/index.php"})

    with pytest.raises(SdoAuthError) as ei:
        _client(handler).download_file(
            "https://online-edu.mirea.ru/pluginfile.php/9/mod_resource/content/0/lect.pdf",
            tmp_path
        )

    assert "mirea_auth_start" in (ei.value.hint or "")
    assert list(tmp_path.iterdir()) == []  # ничего не сохранено


def test_http_404_is_plain_error_not_auth(tmp_path):
    client = _client(lambda request: httpx.Response(404, text="not found"))

    with pytest.raises(MireaMcpError) as ei:
        client.download_file(
        "https://online-edu.mirea.ru/pluginfile.php/404/missing.pdf", tmp_path
    )

    assert not isinstance(ei.value, SdoAuthError)
    assert "404" in str(ei.value)


def test_view_php_url_is_rejected_with_hint_and_no_file(tmp_path):
    dest = tmp_path / "dl"
    dest.mkdir()
    client = _client(lambda request: httpx.Response(200, text="<html/>"))

    with pytest.raises(MireaMcpError) as ei:
        client.download_file(f"{SDO_BASE}/mod/resource/view.php?id=42", dest)

    assert ei.value.hint
    assert "pluginfile.php" in ei.value.hint
    assert list(dest.iterdir()) == []  # на диск ничего не попало


def test_unencoded_path_is_percent_encoded(tmp_path):
    captured: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        return httpx.Response(200, content=_PDF)

    client = _client(handler)
    path, size = client.download_file(
        f"{SDO_BASE}/pluginfile.php/9/mod_resource/content/0/"
        "Лекция 1.pdf",
        tmp_path,
    )

    assert path.read_bytes() == _PDF
    assert (
        captured["url"]
        == f"{SDO_BASE}/pluginfile.php/9/mod_resource/content/0/"
        "%D0%9B%D0%B5%D0%BA%D1%86%D0%B8%D1%8F%201.pdf"
    )


def test_preencoded_path_leaves_url_byte_identical(tmp_path):
    captured: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        return httpx.Response(200, content=_PDF)

    client = _client(handler)
    url = (
        f"{SDO_BASE}/pluginfile.php/9/mod_resource/content/0/"
        "%D0%9B%D0%B5%D0%BA%D1%86%D0%B8%D1%8F%201.pdf?forcedownload=1"
    )
    path, size = client.download_file(url, tmp_path)

    assert path.read_bytes() == _PDF
    assert captured["url"] == url  # query не тронут, %XX не пережат


def test_relative_fileurl_and_redirect_chain(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/pluginfile.php/123/mod_resource":
            return httpx.Response(
                302,
                headers={
                    "location": "/pluginfile.php/123/mod_resource/content/0/lect.pdf"
                },
            )
        assert request.url.path == "/pluginfile.php/123/mod_resource/content/0/lect.pdf"
        return httpx.Response(200, content=_PDF)

    path, size = _client(handler).download_file(
        "/pluginfile.php/123/mod_resource/content/0/lect.pdf", tmp_path
    )

    assert path.name == "lect.pdf"
    assert path.read_bytes() == _PDF


def test_filename_falls_back_to_url_basename(tmp_path):
    client = _client(lambda request: httpx.Response(200, content=_PDF))

    path, size = client.download_file(
        "https://online-edu.mirea.ru/pluginfile.php/55/slides.pptx", tmp_path
    )

    assert path.name == "slides.pptx"
    assert path.read_bytes() == _PDF


def test_content_disposition_utf8_star(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={
                "content-disposition": f"attachment; filename*=UTF-8''{quote('ЛР1.pdf')}"
            },
            content=_PDF,
        )

    path, size = _client(handler).download_file(
        "https://online-edu.mirea.ru/pluginfile.php/5/a/download", tmp_path
    )

    assert path.name == "ЛР1.pdf"


def test_deterministic_fallback_name_for_basenameless_url(tmp_path):
    client = _client(lambda request: httpx.Response(200, content=b"x"))
    url = "https://online-edu.mirea.ru/pluginfile.php/77/mod_folder/content/0/"

    p1, size1 = client.download_file(url, tmp_path)
    p2, size2 = client.download_file(url, tmp_path)

    assert p1 == p2
    assert p1.suffix == ".bin"
    assert p1.name != ""


class _StreamSpy:
    """Обёртка http-клиента: помнит, с каким stream= уходил каждый send."""

    def __init__(self, inner: httpx.Client) -> None:
        self._inner = inner
        self.stream_flags: list[bool | None] = []

    def build_request(self, *args, **kwargs):
        return self._inner.build_request(*args, **kwargs)

    def send(self, request, **kwargs):
        self.stream_flags.append(kwargs.get("stream"))
        return self._inner.send(request, **kwargs)


def test_every_redirect_hop_is_streamed_not_buffered(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/pluginfile.php/123/mod_resource/lect.pdf":
            return httpx.Response(302, headers={"location": "/hop/one"})
        if request.url.path == "/hop/one":
            return httpx.Response(302, headers={"location": "/hop/lect.pdf"})
        assert request.url.path == "/hop/lect.pdf"

        def chunks():
            yield b"%PDF"
            yield b"-1.4 streamed"

        return httpx.Response(
            200,
            content=chunks(),
            headers={"content-disposition": 'attachment; filename="lect.pdf"'},
        )

    client = SdoClient()
    client._mode = "oidc"
    spy = _StreamSpy(httpx.Client(
        base_url=SDO_BASE,
        timeout=5,
        follow_redirects=False,
        transport=httpx.MockTransport(handler),
    ))
    client._http = spy  # type: ignore[assignment]

    path, size = client.download_file("/pluginfile.php/123/mod_resource/lect.pdf", tmp_path)

    assert path.name == "lect.pdf"
    assert path.read_bytes() == b"%PDF-1.4 streamed"
    # все три hop'а — поточные: ни одного буферизованного get по цепочке
    assert spy.stream_flags == [True, True, True]
