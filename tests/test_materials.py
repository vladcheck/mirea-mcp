"""Материалы курса: секции course/view.php и содержимое mod/folder.

Все тесты без сети: транспорт httpx подменён MockTransport'ом с рукописным
fake HTML в форме реальной разметки Moodle (li[id^=section-] — секции,
активности — ссылки /mod/<module>/view.php; resource/url добираются до
финального адреса по редиректу или ссылке на странице).
"""

import asyncio
import json

import httpx
import pytest
from fastmcp import Client

from mirea_mcp.config import SDO_BASE
from mirea_mcp.models import (
    Attachment,
    CourseFile,
    CourseSection,
    MaterialItem,
    MireaMcpError,
    SdoAuthError,
)
from mirea_mcp.sdo_client import SdoClient
from mirea_mcp.tools import sdo_tools

DISC = "Программная инженерия_Зачет"

# Рукописная страница курса: три секции — пустая БРС, материалы (файл через
# редирект, файл в summary, внешняя ссылка, папка) и задания (assign, quiz).
COURSE_HTML = f"""<html><body>
<div class="course-content">
<ul class="sections">
<li id="section-0" class="section main clearfix">
  <h3 class="sectionname">Балльно-рейтинговая система</h3>
  <ul class="section img-text"></ul>
</li>
<li id="section-1" class="section main clearfix">
  <h3 class="sectionname">Материалы по дисциплине</h3>
  <div class="summary">
    <p>План семестра: <a href="/pluginfile.php/99/course/section/section-1/plan.pdf">план.pdf</a></p>
  </div>
  <ul class="section img-text">
    <li class="activity resource modtype_resource" id="module-2101">
      <div class="activity-info">
        <a class="aalink" href="{SDO_BASE}/mod/resource/view.php?id=2101">
          <span class="instancename">Лекция 1. Введение<span class="accesshide "> Файл</span></span>
        </a>
      </div>
    </li>
    <li class="activity url modtype_url" id="module-2102">
      <a class="aalink" href="/mod/url/view.php?id=2102">
        <span class="instancename">Методичка онлайн<span class="accesshide "> Ссылка</span></span>
      </a>
    </li>
    <li class="activity folder modtype_folder" id="module-2103">
      <a class="aalink" href="/mod/folder/view.php?id=2103">
        <span class="instancename">Архив лабораторных<span class="accesshide "> Папка</span></span>
      </a>
    </li>
  </ul>
</li>
<li id="section-2" class="section main clearfix">
  <h3 class="sectionname">Задания текущего контроля</h3>
  <ul class="section img-text">
    <li class="activity assign modtype_assign" id="module-2201">
      <a class="aalink" href="/mod/assign/view.php?id=2201">
        <span class="instancename">КР №1<span class="accesshide "> Задание</span></span>
      </a>
    </li>
    <li class="activity quiz modtype_quiz" id="module-2202">
      <a class="aalink" href="/mod/quiz/view.php?id=2202">
        <span class="instancename">ТР №1 (тест)<span class="accesshide "> Тест</span></span>
      </a>
    </li>
  </ul>
</li>
</ul>
</div>
</body></html>"""

RESOURCE_HTML = """<html><body>
<div class="resourcecontent resourcepdf">
  <div class="resourceworkaround">
    <a href="/pluginfile.php/12345/mod_resource/content/1/lec1.pdf?forcedownload=1">Скачать lec1.pdf</a>
  </div>
</div>
</body></html>"""

URLPAGE_HTML = """<html><body>
<div class="urlworkaround">
  <a href="https://example.edu/methodichka" target="_blank">https://example.edu/methodichka</a>
</div>
</body></html>"""

# То же тело кусками: Response(content=<итератор>) — по-настоящему потоковый
# отклик, httpx отдаёт его непрочитанным (page.content без read() —
# ResponseNotRead).
URLPAGE_HTML_CHUNKS = [
    URLPAGE_HTML[:40].encode(),
    URLPAGE_HTML[40:120].encode(),
    URLPAGE_HTML[120:].encode(),
]

FOLDER_HTML = """<html><body>
<div class="box generalbox">
<ul>
  <li><a href="/pluginfile.php/555/mod_folder/content/0/lab1.pdf?forcedownload=1">lab1.pdf</a></li>
  <li><a href="/pluginfile.php/555/mod_folder/content/0/%D0%BF%D0%B0%D0%BF%D0%BA%D0%B0/lab2.pdf">lab2.pdf</a></li>
  <li><a href="/pluginfile.php/555/mod_folder/downloadall/abc/kurs-arhiv.zip">Скачать все файлы (zip)</a></li>
  <li><a href="/mod/folder/view.php?id=2103">Назад</a></li>
</ul>
</div>
</body></html>"""

# Страница задания: файлы со ссылками assignsubmission_file/submission_files —
# их _parse_attachments поднимает во вложения работы.
ASSIGN_HTML = """<html><body>
<div class="submissionstatustable">
  <a href="/pluginfile.php/88/assignsubmission_file/submission_files/2201/task.pdf">task.pdf</a>
  <a href="/pluginfile.php/88/assignsubmission_file/submission_files/2201/brief.docx">brief.docx</a>
</div>
</body></html>"""

# Страницы для course_files (#38): курс с двумя секциями — файл-модуль и
# папка «Практические занятия» в первой (в ней один файл лежит в подпапке),
# папка «Архив» во второй.
FILES_COURSE_HTML = f"""<html><body>
<div class="course-content">
<ul class="sections">
<li id="section-1" class="section main clearfix">
  <h3 class="sectionname">Материалы по дисциплине</h3>
  <ul class="section img-text">
    <li class="activity resource modtype_resource" id="module-2300">
      <a class="aalink" href="{SDO_BASE}/mod/resource/view.php?id=2300">
        <span class="instancename">Лекция 1. Введение<span class="accesshide "> Файл</span></span>
      </a>
    </li>
    <li class="activity folder modtype_folder" id="module-2301">
      <a class="aalink" href="/mod/folder/view.php?id=2301">
        <span class="instancename">Практические занятия<span class="accesshide "> Папка</span></span>
      </a>
    </li>
  </ul>
</li>
<li id="section-2" class="section main clearfix">
  <h3 class="sectionname">Дополнительные материалы</h3>
  <ul class="section img-text">
    <li class="activity folder modtype_folder" id="module-2401">
      <a class="aalink" href="/mod/folder/view.php?id=2401">
        <span class="instancename">Архив<span class="accesshide "> Папка</span></span>
      </a>
    </li>
  </ul>
</li>
</ul>
</div>
</body></html>"""

PRACTICE_FOLDER_HTML = """<html><body>
<div class="box generalbox">
<ul>
  <li><a href="/pluginfile.php/555/mod_folder/content/0/pr1.pdf?forcedownload=1">pr1.pdf</a></li>
  <li><a href="/pluginfile.php/555/mod_folder/content/0/%D1%80%D0%B5%D1%88%D0%B5%D0%BD%D0%B8%D1%8F/pr1-%D1%80%D0%B5%D1%88%D0%B5%D0%BD%D0%B8%D0%B5.pdf">pr1-решение.pdf</a></li>
</ul>
</div>
</body></html>"""

ARCHIVE_FOLDER_HTML = """<html><body>
<div class="box generalbox">
<ul>
  <li><a href="/pluginfile.php/556/mod_folder/content/0/lab1.pdf?forcedownload=1">lab1.pdf</a></li>
</ul>
</div>
</body></html>"""

# Одноимённые папки «Архив» в двух секциях: файлы различаются путём; в первой
# секции ещё и файл в summary (вне папок).
TWIN_ARCHIVE_HTML = """<html><body>
<div class="course-content">
<ul class="sections">
<li id="section-1" class="section main clearfix">
  <h3 class="sectionname">Материалы по дисциплине</h3>
  <div class="summary">
    <p>План семестра: <a href="/pluginfile.php/99/course/section/section-1/plan.pdf">план.pdf</a></p>
  </div>
  <ul class="section img-text">
    <li class="activity folder modtype_folder" id="module-2501">
      <a class="aalink" href="/mod/folder/view.php?id=2501">
        <span class="instancename">Архив<span class="accesshide "> Папка</span></span>
      </a>
    </li>
  </ul>
</li>
<li id="section-2" class="section main clearfix">
  <h3 class="sectionname">Дополнительные материалы</h3>
  <ul class="section img-text">
    <li class="activity folder modtype_folder" id="module-2502">
      <a class="aalink" href="/mod/folder/view.php?id=2502">
        <span class="instancename">Архив<span class="accesshide "> Папка</span></span>
      </a>
    </li>
  </ul>
</li>
</ul>
</div>
</body></html>"""

TWIN_A_HTML = """<html><body>
<ul>
  <li><a href="/pluginfile.php/777/mod_folder/content/0/lab1.pdf?forcedownload=1">lab1.pdf</a></li>
</ul>
</body></html>"""

TWIN_B_HTML = """<html><body>
<ul>
  <li><a href="/pluginfile.php/778/mod_folder/content/0/lab1.pdf?forcedownload=1">lab1.pdf</a></li>
</ul>
</body></html>"""

# Курс без файлов: одна секция, ни одного элемента.
EMPTY_COURSE_HTML = """<html><body>
<div class="course-content">
<ul class="sections">
<li id="section-1" class="section main clearfix">
  <h3 class="sectionname">Материалы по дисциплине</h3>
  <ul class="section img-text"></ul>
</li>
</ul>
</div>
</body></html>"""


def _handler(routes: dict):
    def handle(request: httpx.Request) -> httpx.Response:
        qs = request.url.query.decode()
        spec = (
            (routes.get(f"{request.url.path}?{qs}") if qs else None)
            or routes.get(request.url.path)
        )
        if isinstance(spec, int):  # голый код ошибки: статус без тела
            return httpx.Response(spec, text="boom")
        if isinstance(spec, tuple):
            return httpx.Response(spec[0], headers={"Location": spec[1]})
        if isinstance(spec, str):
            return httpx.Response(200, text=spec)
        return httpx.Response(404, text="unexpected " + request.url.path)

    return handle


def _routes(**extra) -> dict:
    routes = {
        "/course/view.php": COURSE_HTML,
        # resource: Moodle отдаёт 302 сразу на pluginfile
        "/mod/resource/view.php": (
            302,
            "/pluginfile.php/12345/mod_resource/content/1/lec1.pdf?forcedownload=1",
        ),
        # url: Moodle отдаёт 302 на внешний адрес
        "/mod/url/view.php": (302, "https://example.edu/methodichka"),
        "/mod/folder/view.php": FOLDER_HTML,
    }
    routes.update(extra)
    return routes


def _make_client(routes=None, courses=None, handle=None) -> SdoClient:
    client = SdoClient()
    client._mode = "oidc"
    enrolled = courses if courses is not None else [{"id": 42, "fullname": DISC}]

    def fake_courses() -> list[dict]:
        return enrolled

    client._courses = fake_courses  # type: ignore[method-assign]
    client._http = httpx.Client(
        base_url=SDO_BASE,
        transport=httpx.MockTransport(handle or _handler(routes or {})),
        follow_redirects=False,
    )
    return client


def _item(sections, section_idx: int, name: str) -> MaterialItem:
    by_name = {i.name: i for i in sections[section_idx].items}
    return by_name[name]


# ---------------------------------------------------------------- секции


def test_sections_structure():
    _, sections = _make_client(_routes()).course_sections(DISC)
    assert [s.name for s in sections] == [
        "Балльно-рейтинговая система",
        "Материалы по дисциплине",
        "Задания текущего контроля",
    ]
    assert sections[0].items == []

    plan = _item(sections, 1, "план.pdf")
    assert plan.kind == "file"
    assert plan.url == f"{SDO_BASE}/pluginfile.php/99/course/section/section-1/plan.pdf"
    assert plan.id is None  # прямая pluginfile-ссылка — без cmid

    lec = _item(sections, 1, "Лекция 1. Введение")
    assert lec.kind == "file"
    assert lec.url == (
        f"{SDO_BASE}/pluginfile.php/12345/mod_resource/content/1/lec1.pdf"
        "?forcedownload=1"
    )
    assert lec.id == 2101  # cmid из исходного view.php-href, не финального url

    link = _item(sections, 1, "Методичка онлайн")
    assert link.kind == "url"
    assert link.url == "https://example.edu/methodichka"

    folder = _item(sections, 1, "Архив лабораторных")
    assert folder.kind == "folder"
    assert folder.url == f"{SDO_BASE}/mod/folder/view.php?id=2103"
    assert folder.id == 2103

    kr = _item(sections, 2, "КР №1")
    assert kr.kind == "work"
    assert kr.url == f"{SDO_BASE}/mod/assign/view.php?id=2201"
    assert kr.id == 2201

    quiz = _item(sections, 2, "ТР №1 (тест)")
    assert quiz.kind == "work"
    assert quiz.url == f"{SDO_BASE}/mod/quiz/view.php?id=2202"


def test_resource_resolved_from_download_page():
    routes = {
        "/course/view.php": COURSE_HTML,
        "/mod/resource/view.php": RESOURCE_HTML,
    }
    _, sections = _make_client(routes).course_sections(DISC)
    lec = _item(sections, 1, "Лекция 1. Введение")
    assert lec.kind == "file"
    assert lec.url == (
        f"{SDO_BASE}/pluginfile.php/12345/mod_resource/content/1/lec1.pdf"
        "?forcedownload=1"
    )


def test_url_module_resolved_from_workaround_page():
    routes = {"/course/view.php": COURSE_HTML, "/mod/url/view.php": URLPAGE_HTML}
    _, sections = _make_client(routes).course_sections(DISC)
    link = _item(sections, 1, "Методичка онлайн")
    assert link.kind == "url"
    assert link.url == "https://example.edu/methodichka"


def test_url_page_render_after_redirects_resolved_from_body():
    """mod/url: редиректы кончаются 200-страницей view.php (page-render),
    а не редиректом на внешний адрес.

    Финальный отклик _follow_redirects отдаёт открытым и непрочитанным
    (stream=True): тело читается перед разбором, иначе разбор ловит
    httpx.ResponseNotRead. Реальный случай — mod/url id=983282/983283
    (курс ПЕПиС).
    """

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/mod/url/view.php":
            if "forceview" in request.url.params:
                # Потоковое тело, как отдаёт живой транспорт: контент
                # итератором остаётся непрочитанным до page.read().
                return httpx.Response(200, content=iter(URLPAGE_HTML_CHUNKS))
            return httpx.Response(
                302,
                headers={"Location": "/mod/url/view.php?forceview=1&id=2102"},
            )
        return _handler({"/course/view.php": COURSE_HTML})(request)

    _, sections = _make_client(handle=handle).course_sections(DISC)
    link = _item(sections, 1, "Методичка онлайн")
    assert link.kind == "url"
    assert link.url == "https://example.edu/methodichka"


def test_unresolvable_module_keeps_view_url():
    routes = {"/course/view.php": COURSE_HTML, "/mod/url/view.php": ""}
    _, sections = _make_client(routes).course_sections(DISC)
    link = _item(sections, 1, "Методичка онлайн")
    assert link.kind == "url"
    assert link.url == f"{SDO_BASE}/mod/url/view.php?id=2102"


def test_sections_fetched_once_per_client():
    routes = _routes()
    counts: dict[str, int] = {}

    def handle(request: httpx.Request) -> httpx.Response:
        counts[request.url.path] = counts.get(request.url.path, 0) + 1
        return _handler(routes)(request)

    client = _make_client(handle=handle)
    client.course_sections(DISC)
    client.course_sections(DISC)
    assert counts["/course/view.php"] == 1


def test_work_item_carries_assign_attachments():
    routes = _routes(**{"/mod/assign/view.php": ASSIGN_HTML})
    _, sections = _make_client(routes).course_sections(DISC)

    kr = _item(sections, 2, "КР №1")
    assert kr.kind == "work"
    assert kr.attachments == [
        Attachment(
            filename="task.pdf",
            fileurl=(
                "/pluginfile.php/88/assignsubmission_file/submission_files"
                "/2201/task.pdf"
            ),
        ),
        Attachment(
            filename="brief.docx",
            fileurl=(
                "/pluginfile.php/88/assignsubmission_file/submission_files"
                "/2201/brief.docx"
            ),
        ),
    ]
    # quiz — не assign-страница, вложений нет; не-работы — тоже пустой список
    assert _item(sections, 2, "ТР №1 (тест)").attachments == []
    assert _item(sections, 1, "план.pdf").attachments == []


def test_one_work_page_500_keeps_listing_intact():
    # вторая работа вместо quiz: страница 2201 отдаёт 500, 2203 — нормальную
    course_html = COURSE_HTML.replace("2202", "2203").replace("quiz", "assign")
    ok_html = ASSIGN_HTML.replace("2201", "2203").replace(
        "task.pdf", "ok.pdf"
    ).replace("brief.docx", "spec.pdf")

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/mod/assign/view.php":
            if "id=2201" in str(request.url):
                return httpx.Response(500, text="boom")
            return httpx.Response(200, text=ok_html)
        return _handler({"/course/view.php": course_html})(request)

    _, sections = _make_client(handle=handle).course_sections(DISC)

    kr = _item(sections, 2, "КР №1")
    assert kr.attachments == []  # страница упала — вложения пусты, листинг жив
    tr = _item(sections, 2, "ТР №1 (тест)")
    assert [a.filename for a in tr.attachments] == ["ok.pdf", "spec.pdf"]


def test_dead_session_raises_auth_error():
    routes = {
        "/course/view.php": (302, f"{SDO_BASE}/login/index.php"),
        "/login/index.php": "<html>login</html>",
    }
    with pytest.raises(SdoAuthError) as ei:
        _make_client(routes).course_sections(DISC)
    assert ei.value.hint and "mirea_auth_start" in ei.value.hint


def test_dead_session_on_module_resolve_raises_auth_with_hint():
    routes = {
        "/course/view.php": COURSE_HTML,
        "/mod/resource/view.php": (302, f"{SDO_BASE}/login/index.php"),
        "/login/index.php": "<html>login</html>",
    }
    with pytest.raises(SdoAuthError) as ei:
        _make_client(routes).course_sections(DISC)
    assert ei.value.hint and "mirea_auth_start" in ei.value.hint


def test_rest_mode_rejected():
    client = _make_client(_routes())
    client._mode = "rest"
    with pytest.raises(MireaMcpError) as ei:
        client.course_sections(DISC)
    assert ei.value.hint


# ------------------------------------------------- дисциплины и папки


def test_discipline_not_found():
    with pytest.raises(MireaMcpError):
        _make_client(_routes()).course_sections("Ничего такого")


def test_discipline_matches_ye_for_ye_variant():
    """«е» и «э» эквивалентны при матчинге дисциплины, в любом регистре (#39)."""
    assert _make_client(_routes()).course_sections("программная инженерия")[0] == DISC
    assert _make_client(_routes()).course_sections("ПРОГРАММНАЯ ИНЖЕНЕРИЯ")[0] == DISC


def test_discipline_pepis_fixture():
    """Фикстура ПЭПиС: запрос «пепис» резолвит курс с «э» (#39)."""
    pepis = "Программирование электронных приборов и систем (ПЭПиС)_Зачет"
    client = _make_client(_routes(), courses=[{"id": 7, "fullname": pepis}])
    assert client.course_sections("пепис")[0] == pepis


def test_discipline_ambiguous():
    courses = [
        {"id": 1, "fullname": "Программная инженерия (поток 1)"},
        {"id": 2, "fullname": "Программная инженерия (поток 2)"},
    ]
    with pytest.raises(MireaMcpError) as ei:
        _make_client(_routes(), courses=courses).course_sections("инженерия")
    assert "поток 1" in (ei.value.hint or "")
    assert "поток 2" in (ei.value.hint or "")


def test_folder_contents():
    course, fname, items = _make_client(_routes()).folder_contents(DISC, "Архив")
    assert course == DISC
    assert fname == "Архив лабораторных"
    assert [i.name for i in items] == ["lab1.pdf", "папка/lab2.pdf"]
    assert all(i.kind == "file" for i in items)
    assert items[0].url == (
        f"{SDO_BASE}/pluginfile.php/555/mod_folder/content/0/lab1.pdf"
        "?forcedownload=1"
    )
    assert items[1].url == (
        f"{SDO_BASE}/pluginfile.php/555/mod_folder/content/0/папка/lab2.pdf"
    )


def test_folder_contents_by_id():
    """folder=<id> находит папку независимо от имени (#34)."""
    course, fname, items = _make_client(_routes()).folder_contents(
        DISC, "2103")
    assert course == DISC
    assert fname == "Архив лабораторных"
    assert [i.name for i in items] == ["lab1.pdf", "папка/lab2.pdf"]


def test_folder_id_beats_name_match():
    """id проверяется первым: «2103» как подстрока имени указывает на другую
    папку («2103 (старый архив)»), но id=2103 выбирает «Архив лабораторных»."""
    course_html = COURSE_HTML + (
        '<li id="section-3" class="section main clearfix">'
        '<h3 class="sectionname">Старое</h3>'
        '<ul class="section img-text">'
        '<li class="activity folder modtype_folder" id="module-2401">'
        '<a class="aalink" href="/mod/folder/view.php?id=2401">'
        '<span class="instancename">2103 (старый архив)'
        "<span class=\"accesshide \"> Папка</span></span>"
        "</a></li></ul></li>"
    )
    routes = {"/course/view.php": course_html, "/mod/folder/view.php": FOLDER_HTML}
    _, fname, _ = _make_client(routes).folder_contents(DISC, "2103")
    assert fname == "Архив лабораторных"


def test_folder_not_found():
    with pytest.raises(MireaMcpError) as ei:
        _make_client(_routes()).folder_contents(DISC, "Лекции")
    assert "Архив лабораторных" in (ei.value.hint or "")
    assert "[2103]" in (ei.value.hint or "")  # id виден для повторного вызова


def test_folder_ambiguous():
    courses = [{"id": 7, "fullname": "Курс с двумя архивами"}]
    course_html = COURSE_HTML.replace("Материалы по дисциплине", "Архив") + (
        '<li id="section-3" class="section main clearfix">'
        '<h3 class="sectionname">Архив</h3>'
        '<ul class="section img-text">'
        '<li class="activity folder modtype_folder" id="module-2301">'
        '<a class="aalink" href="/mod/folder/view.php?id=2301">'
        '<span class="instancename">Архив<span class="accesshide "> Папка</span></span>'
        "</a></li></ul></li>"
    )
    routes = {
        "/course/view.php": course_html,
        "/mod/folder/view.php": FOLDER_HTML,
    }
    with pytest.raises(MireaMcpError) as ei:
        _make_client(routes, courses=courses).folder_contents("Курс", "Архив")
    assert "2 папок" in str(ei.value)
    # кандидаты перечислены парами «id + имя» (#34)
    hint = ei.value.hint or ""
    assert "[2103] Архив" in hint
    assert "[2301] Архив" in hint


# --------------------------------------- все файлы курса одним вызовом


def test_course_files_flat_listing():
    """Плоский листинг: две секции, две папки (одна с подпапкой) — точный
    набор path/name/url; файлы секции идут до содержимого папки (#38)."""
    routes = {
        "/course/view.php": FILES_COURSE_HTML,
        "/mod/resource/view.php": (
            302,
            "/pluginfile.php/12345/mod_resource/content/1/lec1.pdf?forcedownload=1",
        ),
        "/mod/folder/view.php?id=2301": PRACTICE_FOLDER_HTML,
        "/mod/folder/view.php?id=2401": ARCHIVE_FOLDER_HTML,
    }
    course, files = _make_client(routes).course_files(DISC)
    assert course == DISC
    assert [(f.name, f.path) for f in files] == [
        ("Лекция 1. Введение", "Материалы по дисциплине"),
        ("pr1.pdf", "Материалы по дисциплине / Практические занятия"),
        (
            "решения/pr1-решение.pdf",
            "Материалы по дисциплине / Практические занятия",
        ),
        ("lab1.pdf", "Дополнительные материалы / Архив"),
    ]
    assert [f.url for f in files] == [
        f"{SDO_BASE}/pluginfile.php/12345/mod_resource/content/1/lec1.pdf"
        "?forcedownload=1",
        f"{SDO_BASE}/pluginfile.php/555/mod_folder/content/0/pr1.pdf"
        "?forcedownload=1",
        f"{SDO_BASE}/pluginfile.php/555/mod_folder/content/0"
        "/решения/pr1-решение.pdf",
        f"{SDO_BASE}/pluginfile.php/556/mod_folder/content/0/lab1.pdf"
        "?forcedownload=1",
    ]


def test_course_files_same_name_distinguished_by_path():
    """Одноимённые папки и файлы в них различаются path (#38)."""
    routes = {
        "/course/view.php": TWIN_ARCHIVE_HTML,
        "/mod/folder/view.php?id=2501": TWIN_A_HTML,
        "/mod/folder/view.php?id=2502": TWIN_B_HTML,
    }
    _, files = _make_client(routes).course_files(DISC)
    assert [(f.name, f.path) for f in files] == [
        ("план.pdf", "Материалы по дисциплине"),
        ("lab1.pdf", "Материалы по дисциплине / Архив"),
        ("lab1.pdf", "Дополнительные материалы / Архив"),
    ]
    assert files[1].url != files[2].url


def test_course_files_empty_course():
    """Курс без файлов: files == [] (#38)."""
    _, files = _make_client(
        {"/course/view.php": EMPTY_COURSE_HTML}).course_files(DISC)
    assert files == []


def test_course_files_broken_folder_skipped():
    """Папка, отдающая ошибку, пропускается — остальные файлы на месте (#38)."""
    routes = {
        "/course/view.php": TWIN_ARCHIVE_HTML,
        "/mod/folder/view.php?id=2501": 500,
        "/mod/folder/view.php?id=2502": TWIN_B_HTML,
    }
    _, files = _make_client(routes).course_files(DISC)
    assert [(f.name, f.path) for f in files] == [
        ("план.pdf", "Материалы по дисциплине"),
        ("lab1.pdf", "Дополнительные материалы / Архив"),
    ]


# ----------------------------------------------------------- инструмент


class _FakeClient:
    source = "oidc"

    def __init__(self, sections=None, items=None, files=None, error=None):
        self._sections = sections or []
        self._items = items or []
        self._files = files or []
        self._error = error

    def course_sections(self, discipline: str):
        if self._error is not None:
            raise self._error
        return DISC, self._sections

    def folder_contents(self, discipline: str, folder: str):
        if self._error is not None:
            raise self._error
        return DISC, "Архив лабораторных", self._items

    def course_files(self, discipline: str):
        if self._error is not None:
            raise self._error
        return DISC, self._files


def _call(payload: dict, tool: str = "mirea_materials") -> dict:
    from mirea_mcp.server import mcp

    async def _run() -> dict:
        async with Client(mcp) as c:
            result = await c.call_tool(tool, payload)
        return json.loads(result.content[0].text)

    return asyncio.run(_run())


def test_tool_lists_sections(monkeypatch):
    sections = [
        CourseSection(
            "Материалы по дисциплине",
            [
                MaterialItem(
                    "Лекция 1",
                    "file",
                    f"{SDO_BASE}/pluginfile.php/1/mod_resource/content/1/lec.pdf",
                ),
                MaterialItem("Архив", "folder", f"{SDO_BASE}/mod/folder/view.php?id=2"),
                MaterialItem(
                    "КР №1",
                    "work",
                    f"{SDO_BASE}/mod/assign/view.php?id=3",
                    id=3,
                    attachments=[
                        Attachment(
                            "task.pdf",
                            f"{SDO_BASE}/pluginfile.php/9/assignsubmission_file"
                            "/submission_files/3/task.pdf",
                        ),
                    ],
                ),
            ],
        )
    ]
    monkeypatch.setattr(sdo_tools, "_client", _FakeClient(sections=sections))
    data = _call({"discipline": DISC})
    assert data["source"] == "oidc"
    assert data["course"] == DISC
    assert data["sections"][0]["name"] == "Материалы по дисциплине"
    assert data["sections"][0]["items"][0] == {
        "name": "Лекция 1",
        "kind": "file",
        "url": f"{SDO_BASE}/pluginfile.php/1/mod_resource/content/1/lec.pdf",
        "id": None,
        "attachments": [],
    }
    assert data["sections"][0]["items"][2] == {
        "name": "КР №1",
        "kind": "work",
        "url": f"{SDO_BASE}/mod/assign/view.php?id=3",
        "id": 3,
        "attachments": [
            {
                "filename": "task.pdf",
                "fileurl": (
                    f"{SDO_BASE}/pluginfile.php/9/assignsubmission_file"
                    "/submission_files/3/task.pdf"
                ),
            },
        ],
    }
    assert set(data) == {"source", "course", "sections"}


def test_tool_folder_payload(monkeypatch):
    items = [
        MaterialItem(
            "lab1.pdf",
            "file",
            f"{SDO_BASE}/pluginfile.php/5/mod_folder/content/0/lab1.pdf",
        )
    ]
    monkeypatch.setattr(sdo_tools, "_client", _FakeClient(items=items))
    data = _call({"discipline": DISC, "folder": "Архив"})
    assert data["folder"] == "Архив лабораторных"
    assert data["items"] == [
        {
            "name": "lab1.pdf",
            "kind": "file",
            "url": items[0].url,
            "id": None,
            "attachments": [],
        }
    ]
    assert set(data) == {"source", "course", "folder", "items"}


def test_tool_error_has_hint(monkeypatch):
    err = MireaMcpError("Дисциплина не найдена.", hint="проверьте mirea_disciplines")
    monkeypatch.setattr(sdo_tools, "_client", _FakeClient(error=err))
    data = _call({"discipline": DISC})
    assert data["error"] == "Дисциплина не найдена."
    assert data["hint"] == "проверьте mirea_disciplines"


def test_tool_course_files_payload(monkeypatch):
    """mirea_course_files: ключи source/course/files, у файла name/url/path."""
    files = [
        CourseFile(
            "lab1.pdf",
            f"{SDO_BASE}/pluginfile.php/5/mod_folder/content/0/lab1.pdf",
            "Материалы по дисциплине / Архив",
        ),
    ]
    monkeypatch.setattr(sdo_tools, "_client", _FakeClient(files=files))
    data = _call({"discipline": DISC}, tool="mirea_course_files")
    assert data["source"] == "oidc"
    assert data["course"] == DISC
    assert data["files"] == [
        {
            "name": "lab1.pdf",
            "url": f"{SDO_BASE}/pluginfile.php/5/mod_folder/content/0/lab1.pdf",
            "path": "Материалы по дисциплине / Архив",
        }
    ]
    assert set(data) == {"source", "course", "files"}


def test_tool_schema():
    from mirea_mcp.server import mcp

    async def _check():
        async with Client(mcp) as c:
            tools = await c.list_tools()
        tool = next(t for t in tools if t.name == "mirea_materials")
        schema = getattr(tool, "input_schema", None) or tool.inputSchema
        assert schema.get("required") == ["discipline"]
        assert set(schema.get("properties", {})) == {"discipline", "folder"}
        files_tool = next(t for t in tools if t.name == "mirea_course_files")
        files_schema = (
            getattr(files_tool, "input_schema", None) or files_tool.inputSchema
        )
        assert files_schema.get("required") == ["discipline"]
        assert set(files_schema.get("properties", {})) == {"discipline"}

    asyncio.run(_check())


def test_attachment_dict_has_no_filesize():
    """Тикет #37: Moodle размер вложения не отдаёт — поле filesize удалено."""
    from dataclasses import asdict

    a = Attachment(filename="task.pdf", fileurl=f"{SDO_BASE}/pluginfile.php/1/f")
    assert set(asdict(a)) == {"filename", "fileurl"}
    assert "filesize" not in asdict(a)
