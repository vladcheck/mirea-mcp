"""Общие доменные структуры — контракт между клиентами (СДО, Пульс) и
инструментами.

Канонические термины — в GLOSSARY.md репозитория. Здесь только машинные
структуры.
"""
from dataclasses import dataclass, field


class MireaMcpError(Exception):
    """Базовая ошибка MCP-сервера. Инструменты возвращают её текст агенту."""

    hint: str | None = None

    def __init__(self, message: str, hint: str | None = None):
        super().__init__(message)
        self.hint = hint


class CredentialsMissing(MireaMcpError):
    pass


class SdoAuthError(MireaMcpError):
    pass


class PulseLoginRequired(MireaMcpError):
    pass


@dataclass
class Attachment:
    """Вложение ответа на работу (файл из submission-плагина)."""

    filename: str
    # href как сейчас парсится из a[href*="assignsubmission_file/submission_files"]
    fileurl: str


@dataclass
class Work:
    """Работа по дисциплине (мероприятие текущего контроля)."""

    name: str
    kind: str | None = None  # КР / ПР / ЛР / ...
    score: float | None = None  # баллы; None — ещё не проверено
    max: float | None = None  # максимум за работу
    # проверено ли; 0 баллов при graded=True считается проверенным
    graded: bool = False
    due: str | None = None  # ISO-дедлайн
    submitted: bool | None = None  # сдано ли
    url: str | None = None
    # вложения задания со страницы assign (introattachment — файлы
    # преподавателя); пусто у работ без документов
    assignment_attachments: list[Attachment] = field(default_factory=list)


@dataclass
class AssignTarget:
    """Валидированная цель записи: assign с файловым типом ответа (ADR-0006)."""

    url: str  # нормализованный /mod/assign/view.php?id=... URL
    cmid: int
    name: str  # название работы (h1 страницы)
    course_name: str
    status: str  # "no_answer" | "draft" | "submitted" | "graded"
    editable: bool  # ответ сейчас принимает изменения
    due: str | None  # ISO 8601 Europe/Moscow или None
    attachments: list[Attachment] = field(default_factory=list)
    # вложения задания (introattachment — файлы преподавателя)
    assignment_attachments: list[Attachment] = field(default_factory=list)


@dataclass
class DisciplineGrades:
    """Баллы по дисциплине из СДО."""

    name: str
    sdo_id: str | None = None
    works: list[Work] = field(default_factory=list)
    sb: float | None = None  # сумма баллов; из строки «Сумма баллов», если она есть
    total_max: float | None = None
    # БРС-категории: Текущий контроль, Посещаемость, ...
    category_scores: dict[str, float] = field(default_factory=dict)
    # "exam" (_Экзамен) / "zachet" (_Зачет) из имени, иначе None
    control_from_name: str | None = None


@dataclass
class MaterialItem:
    """Элемент секции курса СДО: файл, папка, внешняя ссылка или работа."""

    name: str
    kind: str  # "file" / "folder" / "url" / "work"
    # file — pluginfile-адрес файла; url — внешняя ссылка как есть;
    # folder — страница mod/folder (раскрывается повторным вызовом
    # инструмента); work — страница mod/assign или mod/quiz работы.
    url: str
    # cmid модуля из href ?id= — единственный способ разрулить папки
    # с одинаковым именем; у прямых pluginfile-ссылок None
    id: int | None = None
    # вложения работы (со страницы задания); у file/folder/url пусто
    attachments: list[Attachment] = field(default_factory=list)


@dataclass
class CourseSection:
    """Секция страницы курса СДО («Материалы по дисциплине», ...)."""

    name: str
    items: list[MaterialItem] = field(default_factory=list)


@dataclass
class CourseFile:
    """Скачиваемый файл курса из плоского листинга (#38).

    path — секция и цепочка папок через « / » (например, «Материалы
    по дисциплине / Практические занятия»): различает одноимённые файлы
    и папки; вложенные подпапки остаются в имени файла.
    """

    name: str
    url: str  # pluginfile-адрес файла, годен для mirea_download
    path: str


@dataclass
class AttendanceMark:
    """Отметка посещаемости одного занятия."""

    discipline: str
    start: str  # ISO datetime
    kind: str | None = None  # лекция / практика
    status: str = "unknown"  # present / absent / late / unknown
    points: float | None = None  # начисленные баллы за посещение (БП)


@dataclass
class DisciplineAttendance:
    discipline: str
    marks: list[AttendanceMark] = field(default_factory=list)
    attended: int = 0
    total: int = 0
    # сумма баллов за посещение (БП), если Пульс даёт
    bp_points: float | None = None
    # честная пометка, если детализация по занятиям недоступна
    note: str | None = None
    # число занятий в будущем (counters attended/total считают только прошедшие)
    upcoming: int = 0


@dataclass
class Lesson:
    """Занятие из расписания Пульса."""

    start: str  # ISO datetime
    end: str  # ISO datetime
    discipline: str
    kind: str | None = None
    room: str | None = None
    teacher: str | None = None
