"""Баллы дисциплин: параллельный fan-out чтения страниц без порчи результата.

Все тесты без сети: транспорт httpx подменён MockTransport'ом с рукописным
fake HTML. Гарантии после распараллеливания (_fetch_pages, пул ≤ 8):
порядок результата совпадает с порядком страниц, работы обогащаются
одинаково независимо от порядка завершения запросов, кэш пишется в
основном потоке, каждая страница читается ровно один раз.
"""

import threading
import time

import httpx

from mirea_mcp.config import SDO_BASE
from mirea_mcp.models import DisciplineGrades, Work
from mirea_mcp.sdo_client import SdoClient

# ---------------------------------------------------------------- fixtures

PAGE = "страница {}"

# Отчёт БРС: две работы, категория «Текущий контроль» и официальная сумма.
def _grade_report(*rows: str) -> str:
    trs = "\n".join(
        f"<tr><th>{row[0]}</th>"
        f'<td class="column-grade">{row[1]}</td>'
        f'<td class="column-range">{row[2]}</td></tr>'
        for row in rows
    )
    return f'<html><body><table class="user-grade">{trs}</table></body></html>'


def _work_row(name: str, cmid: int, grade: str, rng: str) -> tuple[str, str, str]:
    th = f'<div class="gradeitemheader">{name}</div><a href="/mod/assign/view.php?id={cmid}">{name}</a>'
    return (th, grade, rng)


COURSE_HTML_42 = """<html><body>
<a href="/mod/assign/view.php?id=2201">ЛР1. Введение</a>
<a href="/mod/assign/view.php?id=2202">ЛР2. Отчёт</a>
</body></html>"""

COURSE_HTML_7 = """<html><body>
<a href="/mod/assign/view.php?id=3101">КР. Итог</a>
</body></html>"""

ASSIGN_DONE_HTML = """<html><body>
<div data-region="activity-dates">Открыто: понедельник, 1 сентября 2025, 00:00
Срок сдачи: четверг, 25 декабря 2025, 23:59</div>
<div data-region="submission-status">Отправлено на проверку</div>
</body></html>"""

ASSIGN_TODO_HTML = """<html><body>
<div data-region="activity-dates">Срок сдачи: пятница, 26 декабря 2025, 23:59</div>
<div data-region="submission-status">Отправить работу</div>
</body></html>"""


def _routes() -> dict:
    return {
        "/grade/report/user/index.php?id=42": _grade_report(
            _work_row("ЛР1. Введение", 2201, "5 / 7", "0–7"),
            _work_row("ЛР2. Отчёт", 2202, "- / 10", "0–10"),
            ("Текущий контроль", "5 / 7", "0–7"),
            ("Сумма баллов", "5 / 7", "0–7"),
        ),
        "/grade/report/user/index.php?id=7": _grade_report(
            _work_row("КР. Итог", 3101, "3 / 5", "0–5"),
        ),
        "/course/view.php?id=42": COURSE_HTML_42,
        "/course/view.php?id=7": COURSE_HTML_7,
        # Задержки переворачивают порядок завершения относительно страниц.
        "/mod/assign/view.php?id=2201": ("slow", ASSIGN_DONE_HTML, 0.08),
        "/mod/assign/view.php?id=2202": ("slow", ASSIGN_TODO_HTML, 0.01),
        "/mod/assign/view.php?id=3101": 500,
    }


def _key(request: httpx.Request) -> str:
    return request.url.path + ("?" + request.url.query.decode()
                               if request.url.query else "")


def _respond(spec) -> httpx.Response:
    if isinstance(spec, tuple) and spec[0] == "slow":
        time.sleep(spec[2])
        return httpx.Response(200, text=spec[1])
    if isinstance(spec, tuple):
        return httpx.Response(spec[0], headers={"Location": spec[1]})
    if isinstance(spec, int):
        return httpx.Response(spec, text="boom")
    return httpx.Response(200, text=spec)


def _make_client(handle) -> SdoClient:
    client = SdoClient()
    client._mode = "oidc"
    enrolled = [
        {"id": 42, "fullname": "Программная инженерия_Зачет"},
        {"id": 7, "fullname": "Информатика_Экзамен"},
    ]
    client._courses = lambda: enrolled  # type: ignore[method-assign]
    client._http = httpx.Client(
        base_url=SDO_BASE,
        transport=httpx.MockTransport(handle),
        follow_redirects=False,
    )
    return client


def _counting_handler(routes: dict, delays: dict[str, float] | None = None):
    """Считает чтения по пути; необязательные задержки на путь."""
    delays = delays or {}
    counts: dict[str, int] = {}

    def handle(request: httpx.Request) -> httpx.Response:
        counts[_key(request)] = counts.get(_key(request), 0) + 1
        delay = delays.get(_key(request))
        if delay:
            time.sleep(delay)
        return _respond(routes.get(_key(request)))

    handle.counts = counts
    return handle


# ------------------------------------------------------- _fetch_pages

def test_fetch_pages_order_and_concurrency():
    """Порядок результата = порядку paths, недоступная страница — None,
    чтение идёт параллельно (несколько запросов в полёте)."""
    routes = {
        "/p/1": PAGE.format(1),
        "/p/2": PAGE.format(2),
        "/p/3": PAGE.format(3),
        "/p/4": 500,
    }
    inflight = 0
    max_inflight = 0
    lock = threading.Lock()

    def handle(request: httpx.Request) -> httpx.Response:
        nonlocal inflight, max_inflight
        with lock:
            inflight += 1
            max_inflight = max(max_inflight, inflight)
        try:
            spec = routes[request.url.path]
            if request.url.path == "/p/1":
                time.sleep(0.08)  # долгий первый — короткие уходят вперёд
            if isinstance(spec, int):
                return httpx.Response(spec, text="boom")
            return httpx.Response(200, text=spec)
        finally:
            with lock:
                inflight -= 1

    client = _make_client(handle)
    paths = ["/p/1", "/p/2", "/p/3", "/p/4"]
    pages = client._fetch_pages(paths)
    assert pages == [
        PAGE.format(1),
        PAGE.format(2),
        PAGE.format(3),
        None,  # HTTP 500 → честный None, остальные не задеты
    ]
    # 1-я страница спит 80мс, остальные мгновенны: сериальное исполнение
    # держало бы в полёте не больше одного запроса.
    assert max_inflight >= 2


def test_assign_pages_fetched_once_each():
    """Assign-страницы читаются ровно один раз (кэш инстанса); входные
    страницы курса — по одной за вызов, как и до распараллеливания."""
    handle = _counting_handler(_routes())
    client = _make_client(handle)
    client.disciplines()
    assert all(count == 1 for count in handle.counts.values()), handle.counts
    client.disciplines()  # второй проход: assign-страницы из кэша
    for path in (
        "/mod/assign/view.php?id=2201",
        "/mod/assign/view.php?id=2202",
        "/mod/assign/view.php?id=3101",
    ):
        assert handle.counts.get(path) == 1, path
    for path in (  # входные страницы — заново за вызов (как и раньше)
        "/course/view.php?id=42",
        "/grade/report/user/index.php?id=42",
    ):
        assert handle.counts.get(path) == 2, path


# ------------------------------------------------- обогащение работ

def test_grades_result_independent_of_completion_order():
    """Обогащённые работы одинаковы и полны, порядок страниц курса сохранён —
    независимо от того, в каком порядке дошли ответы (2202 быстрее 2201)."""
    client = _make_client(_counting_handler(_routes()))

    assert client.disciplines() == [
        DisciplineGrades(
            name="Программная инженерия_Зачет",
            sdo_id="42",
            works=[
                Work(
                    name="ЛР1. Введение",
                    score=5.0,
                    max=7.0,
                    graded=True,
                    due="2025-12-25T23:59:00+03:00",
                    submitted=True,
                    url=f"{SDO_BASE}/mod/assign/view.php?id=2201",
                ),
                Work(
                    name="ЛР2. Отчёт",
                    score=None,
                    max=10.0,
                    graded=False,
                    due="2025-12-26T23:59:00+03:00",
                    submitted=False,
                    url=f"{SDO_BASE}/mod/assign/view.php?id=2202",
                ),
            ],
            sb=5.0,
            total_max=17.0,
            category_scores={"Текущий контроль": 5.0},
            control_from_name="zachet",
        ),
        DisciplineGrades(
            name="Информатика_Экзамен",
            sdo_id="7",
            works=[
                Work(
                    name="КР. Итог",
                    score=3.0,
                    max=5.0,
                    graded=True,
                    due=None,  # страница задания недоступна (HTTP 500)
                    submitted=None,
                    url=f"{SDO_BASE}/mod/assign/view.php?id=3101",
                ),
            ],
            sb=3.0,
            total_max=5.0,
            control_from_name="exam",
        ),
    ]
