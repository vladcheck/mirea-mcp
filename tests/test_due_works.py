"""Документы задания в выдаче работ: Work.assignment_attachments (тикет #35).

Без сети: транспорт httpx подменён MockTransport'ом с рукописным fake HTML.
introattachment — вложение преподавателя на странице задания; должен
приходить в due_works с fileurl, пригодным для mirea_download. Работы без
вложений задания выдают пустой список.
"""

from datetime import datetime, timedelta

import httpx
import pytest

from mirea_mcp.config import SDO_BASE
from mirea_mcp.sdo_client import SdoClient

_PDF = b"%PDF-1.4 intro-bytes"

# Дедлайн на 3 дня вперёд — внутри окна due_works(14) независимо от даты запуска.
_RU_MONTHS = {
    1: "января", 2: "февраля", 3: "марта", 4: "апреля", 5: "мая", 6: "июня",
    7: "июля", 8: "августа", 9: "сентября", 10: "октября", 11: "ноября",
    12: "декабря",
}
_due = datetime.now() + timedelta(days=3)
DUE_TEXT = f"{_due.day} {_RU_MONTHS[_due.month]} {_due.year}, 23:59"

COURSE_HTML = """<html><body>
<a href="/mod/assign/view.php?id=2201">ЛР1. Введение</a>
<a href="/mod/assign/view.php?id=2202">ЛР2. Отчёт</a>
</body></html>"""

# Страница задания с вложением преподавателя: mod_assign/introattachment.
ASSIGN_INTRO_HTML = f"""<html><body>
<div class="box generalbox modintrobox">
  <p>Задание: <a href="/pluginfile.php/77/mod_assign/introattachment/0/%D0%A2%D0%97.pdf?forcedownload=1">ТЗ.pdf</a></p>
</div>
<div data-region="activity-dates">Срок сдачи: {DUE_TEXT}</div>
<div data-region="submission-status">Отправить работу</div>
</body></html>"""

ASSIGN_PLAIN_HTML = f"""<html><body>
<div data-region="activity-dates">Срок сдачи: {DUE_TEXT}</div>
<div data-region="submission-status">Отправить работу</div>
</body></html>"""


def _grade_report(*rows: tuple[str, str, str, str]) -> str:
    trs = "\n".join(
        f"<tr><th class=\"itemname\"><div class=\"gradeitemheader\">{row[0]}"
        f"</div><a href=\"/mod/assign/view.php?id={row[1]}\">{row[0]}</a></th>"
        f"<td class=\"column-grade\">{row[2]}</td>"
        f"<td class=\"column-range\">{row[3]}</td></tr>"
        for row in rows
    )
    return f"<html><body><table class=\"user-grade\">{trs}</table></body></html>"


def _routes() -> dict:
    return {
        "/grade/report/user/index.php?id=42": _grade_report(
            ("ЛР1. Введение", "2201", "- / 10", "0–10"),
            ("ЛР2. Отчёт", "2202", "- / 10", "0–10"),
        ),
        "/course/view.php?id=42": COURSE_HTML,
        "/mod/assign/view.php?id=2201": ASSIGN_INTRO_HTML,
        "/mod/assign/view.php?id=2202": ASSIGN_PLAIN_HTML,
        "/pluginfile.php/77/mod_assign/introattachment/0/%D0%A2%D0%97.pdf": None,
    }


def _key(request: httpx.Request) -> str:
    return request.url.path + (
        "?" + request.url.query.decode() if request.url.query else ""
    )


def _make_client() -> SdoClient:
    def handle(request: httpx.Request) -> httpx.Response:
        key = _key(request)
        if key.startswith("/pluginfile.php/"):
            return httpx.Response(200, content=_PDF)
        spec = _routes().get(key)
        if isinstance(spec, str):
            return httpx.Response(200, text=spec)
        return httpx.Response(404, text="unexpected " + key)

    client = SdoClient()
    client._mode = "oidc"
    client._courses = lambda: [  # type: ignore[method-assign]
        {"id": 42, "fullname": "Программная инженерия_Зачет"}
    ]
    client._http = httpx.Client(
        base_url=SDO_BASE,
        transport=httpx.MockTransport(handle),
        follow_redirects=False,
    )
    return client


def _by_name(works: list[dict], name: str) -> dict:
    return next(w for w in works if w["name"] == name)


def test_due_works_carry_assignment_attachments():
    works = _make_client().due_works(14)

    assert len(works) == 2  # обе не сданы и внутри окна
    intro = _by_name(works, "ЛР1. Введение")
    assert [(a["filename"], a["fileurl"]) for a in intro["assignment_attachments"]] == [
        (
            "ТЗ.pdf",
            "/pluginfile.php/77/mod_assign/introattachment/0"
            "/%D0%A2%D0%97.pdf?forcedownload=1",
        )
    ]
    # работа без вложений задания — пустой список, поле не пропадает
    assert _by_name(works, "ЛР2. Отчёт")["assignment_attachments"] == []


def test_intro_fileurl_downloads(tmp_path):
    works = _make_client().due_works(14)
    fileurl = _by_name(works, "ЛР1. Введение")["assignment_attachments"][0][
        "fileurl"
    ]

    path, size = _make_client().download_file(fileurl, tmp_path)

    assert path.name == "ТЗ.pdf"
    assert path.read_bytes() == _PDF


@pytest.mark.parametrize(
    "html", [ASSIGN_INTRO_HTML, ASSIGN_PLAIN_HTML], ids=["intro", "plain"]
)
def test_submission_files_untouched_by_intro(html):
    """introattachment не смешивается с вложениями ответа студента."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    assert SdoClient._parse_attachments(soup) == []
