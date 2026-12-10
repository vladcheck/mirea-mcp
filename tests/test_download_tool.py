"""Инструмент mirea_download (тикет #29): скачивание одного файла из СДО.

Без сети: _get_client подменяется фиктивным (стиль tests/test_submit_find.py),
downloads_dir подменяется tmp_path; fastmcp Client проверяет схему регистрации.
Содержимое файла в MCP-ответ не попадает — только путь, имя и размер.
"""

import asyncio
from pathlib import Path

import pytest

import mirea_mcp.tools.sdo_tools as sdo_tools
from mirea_mcp.models import SdoAuthError

_HINT = "запустите mirea_auth_start"


class _FakeClient:
    def __init__(self, path=None, error=None, size=None):
        self._path = path
        self._error = error
        self._size = size if size is not None else 0
        self.calls: list[tuple[str, Path]] = []

    def download_file(self, fileurl, dest_dir):
        self.calls.append((fileurl, Path(dest_dir)))
        if self._error is not None:
            raise self._error
        return self._path, self._size


@pytest.fixture
def fake(monkeypatch, tmp_path):
    dest = tmp_path / "dl"

    def _install(client):
        monkeypatch.setattr(sdo_tools, "_get_client", lambda: client)
        monkeypatch.setattr(
            sdo_tools.settings, "downloads_dir", lambda: dest
        )
        return dest

    return _install


def _call(fileurl, dest_dir=None):
    from mirea_mcp.server import mcp

    async def _run():
        from fastmcp import Client

        async with Client(mcp) as c:
            return await c.call_tool(
                "mirea_download",
                {"fileurl": fileurl, **({"dest_dir": dest_dir} if dest_dir else {})},
            )

    return asyncio.run(_run())


def _payload(result):
    assert not result.is_error, result
    return result.data if result.data is not None else result.content[0].text


def test_download_returns_path_and_filename(fake):
    client = _FakeClient()
    dest = fake(client)
    saved = dest.resolve() / "task-01.pdf"
    saved.parent.mkdir(parents=True)
    saved.write_bytes(b"%PDF")
    client._path = saved
    client._size = 4

    out = _payload(_call("https://online-edu.mirea.ru/mod/assign/view.php?id=1"))

    assert out["path"] == str(saved)
    assert out["filename"] == "task-01.pdf"
    assert out["size"] == 4
    assert set(out) == {"path", "filename", "size"}
    # содержимое файла не возвращается
    assert b"%PDF" not in str(out).encode()


def test_default_dest_dir_from_settings(fake, tmp_path):
    client = _FakeClient(path=tmp_path / "a.pdf")
    dest = fake(client)

    _payload(_call("mod/resource/view.php?id=7"))

    (_, dest_dir) = client.calls[0]
    assert dest_dir == dest
    assert dest_dir.is_absolute()


def test_explicit_dest_dir_passthrough(fake):
    client = _FakeClient(path=Path("/tmp/kt/x.pdf"))
    fake(client)

    _payload(_call("https://online-edu.mirea.ru/pluginfile.php/1/x.pdf", "/tmp/kt"))

    assert client.calls[0][1] == Path("/tmp/kt")


def test_auth_error_hint_survives(fake):
    fake(_FakeClient(error=SdoAuthError("СДО перенаправил на страницу входа.", hint=_HINT)))

    out = _payload(_call("https://online-edu.mirea.ru/pluginfile.php/1/x.pdf"))

    assert "страницу входа" in out["error"]
    assert out["hint"] == _HINT


def test_tool_schema_params():
    from fastmcp import Client

    from mirea_mcp.server import mcp

    async def _check():
        async with Client(mcp) as c:
            tools = await c.list_tools()
        tool = next(t for t in tools if t.name == "mirea_download")
        schema = getattr(tool, "input_schema", None) or tool.inputSchema
        props = schema["properties"]
        assert set(props) == {"fileurl", "dest_dir"}
        assert props["fileurl"]["type"] == "string"
        assert schema["required"] == ["fileurl"]

    asyncio.run(_check())
