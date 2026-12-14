"""Инструменты СДО: дисциплины, баллы, предстоящие работы, материалы."""
from dataclasses import asdict
from pathlib import Path

from fastmcp import FastMCP

from .. import settings
from ..models import MireaMcpError
from ..sdo_client import SdoClient

_client: SdoClient | None = None


def _get_client() -> SdoClient:
    global _client
    if _client is None:
        _client = SdoClient()
    return _client


def register(mcp: FastMCP) -> None:
    @mcp.tool
    def mirea_disciplines() -> dict:
        """Дисциплины текущего семестра из СДО (online-edu.mirea.ru).

        Возвращает список дисциплин с баллами по работам текущего контроля,
        суммой набранных баллов и максимумом. Поле source показывает канал
        данных: "rest" (Moodle REST, только с MIREA_SDO_TOKEN) или "oidc"
        (SSO-сессия Пульса). Работы с заполненными submitted/due/url — это
        assign-страницы Moodle; у работ без страницы сдачи поля честно null.
        """
        client = _get_client()
        try:
            disciplines = client.disciplines()
            return {
                "source": client.source,
                "disciplines": [asdict(d) for d in disciplines],
            }
        except MireaMcpError as e:
            return {"error": str(e), "hint": e.hint}

    @mcp.tool
    def mirea_grades(discipline: str | None = None) -> dict:
        """Баллы по дисциплинам из СДО: работы, баллы, флаг проверено.

        Аргумент discipline — имя (или его часть) дисциплины; без него
        возвращаются баллы по всем дисциплинам. Работа считается проверенной,
        если балл за неё уже выставлен (graded=True, даже при 0 баллов).
        """
        client = _get_client()
        try:
            grades = client.grades(discipline)
            return {
                "source": client.source,
                "grades": [asdict(g) for g in grades],
            }
        except MireaMcpError as e:
            return {"error": str(e), "hint": e.hint}

    @mcp.tool
    def mirea_due_works(days: int = 14) -> dict:
        """Предстоящие работы с дедлайнами по всем дисциплинам из СДО.

        Аргумент days — горизонт в днях (по умолчанию 14). Возвращает работы,
        у которых дедлайн в пределах горизонта и которые ещё не сданы.
        """
        client = _get_client()
        try:
            works = client.due_works(days)
            return {"source": client.source, "due_works": works}
        except MireaMcpError as e:
            return {"error": str(e), "hint": e.hint}

    @mcp.tool
    def mirea_materials(discipline: str, folder: str | None = None) -> dict:
        """Материалы дисциплины из СДО: секции курса и их содержимое.

        Аргумент discipline — имя (или его часть) дисциплины; folder — id
        папки или имя (часть имени), необязательно, раскрывает содержимое
        папки; id берётся из выдачи секций и разруливает папки с одинаковым
        именем. Возвращает секции курса («Материалы по дисциплине»,
        «Задания текущего контроля», ...); у каждого элемента kind
        (file / folder / url / work), name, url и id (cmid из выдачи).
        Файлы — прямые pluginfile-адреса; url — внешние ссылки как есть
        (не скачиваются); работы ведут на страницы mod/assign или mod/quiz
        и несут attachments — файлы со страницы задания; элементы
        kind=folder — страницы mod/folder, их содержимое видно при
        повторном вызове с folder=<id или имя папки>.
        """
        client = _get_client()
        try:
            source = client.source
            if folder is None:
                course, sections = client.course_sections(discipline)
                return {
                    "source": source,
                    "course": course,
                    "sections": [
                        {"name": s.name, "items": [asdict(i) for i in s.items]}
                        for s in sections
                    ],
                }
            course, folder_name, items = client.folder_contents(discipline, folder)
            return {
                "source": source,
                "course": course,
                "folder": folder_name,
                "items": [asdict(i) for i in items],
            }
        except MireaMcpError as e:
            return {"error": str(e), "hint": e.hint}

    @mcp.tool
    def mirea_course_files(discipline: str) -> dict:
        """Все скачиваемые файлы дисциплины одним вызовом (#38).

        Аргумент discipline — имя (или его часть) дисциплины. Возвращает
        course и files: у каждого файла name, url (pluginfile-адрес,
        годен для mirea_download) и path — секция и цепочка папок через
        « / » (например, «Материалы по дисциплине / Практические
        занятия»). Файл вне папок получает путь из имени секции;
        вложенные подпапки видны в имени файла; одноимённые файлы и
        папки различаются путём. Недоступная папка пропускается —
        листинг в целом не падает.
        """
        client = _get_client()
        try:
            course, files = client.course_files(discipline)
            return {
                "source": client.source,
                "course": course,
                "files": [asdict(f) for f in files],
            }
        except MireaMcpError as e:
            return {"error": str(e), "hint": e.hint}

    @mcp.tool
    def mirea_download(fileurl: str, dest_dir: str | None = None) -> dict:
        """Скачать файл из СДО на диск и вернуть путь к нему.

        Аргумент fileurl — ссылка на файл: из вложения работы
        (Attachment.fileurl) или из списка материалов дисциплины.
        Необязательный dest_dir — папка назначения; по умолчанию корень
        загрузок из config.toml (downloads_dir). Файл сохраняется на диск,
        его содержимое в ответ не попадает: возвращаются абсолютный путь
        (path), имя файла (filename) и размер сохранённого файла в байтах
        (size). Повторная загрузка
        с тем же именем ложится по тому же пути. Без сессии — ошибка
        аутентификации с подсказкой запустить mirea_auth_start.
        """
        client = _get_client()
        dest = Path(dest_dir) if dest_dir else settings.downloads_dir()
        try:
            path, size = client.download_file(fileurl, dest)
        except MireaMcpError as e:
            return {"error": str(e), "hint": e.hint}
        return {"path": str(path), "filename": path.name, "size": size}
