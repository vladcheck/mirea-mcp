# mirea-mcp

A tool for RTU MIREA student data (SDO/Moodle and Pulse) shipped as an MCP server with a CLI shell around it.

## Language

**Configured**:
The user's credentials (login email and password) are stored where the tool can read them. The precondition for **Authenticated**.
_Avoid_: set up, installed, enabled

**Authenticated**:
The stored credentials are accepted by the university systems — a usable session exists. Meaningful only in the context of the running service; the CLI itself never probes it.
_Avoid_: logged in, authorized

**Session**:
A cached, reusable login for one subsystem (**Pulse** or **SDO**), persisted locally. Existence and freshness are what the MCP status tool inspects.
_Avoid_: token, cookie jar

**Pulse**:
The university's student-lifecycle system (attendance, schedule, BRS points). Login is email + password through Keycloak, sometimes with an email-OTP step.
_Avoid_: Пульс, pulse.mirea.ru

**SDO**:
The Moodle-based learning system (courses, grades, due works, submission drafts). Reached by reusing the **Pulse** single-sign-on cookie — the password is never sent to it.
_Avoid_: Moodle, СДО

**Work**:
A graded task in the SDO course (контрольная, практическая работа, тест) — the unit the agent retrieves materials for and submits a solution to.
_Avoid_: задание, assignment

**Attachment**:
A file attached to a **Work** in the SDO by the teacher — the task statement or its supporting files.
_Avoid_: файл задания, вложение

**Material**:
A file or external link placed in a course section of the SDO outside any **Work** — lecture notes, slides, practice files.
_Avoid_: ресурс, учебный файл, лекция

**Download**:
Saving an **Attachment** or **Material** from the SDO to a local file on disk; the result is a file path, never inline content.
_Avoid_: выгрузка (ambiguous with upload), export

**RIRA**:
The full agent work cycle on a **Work**: Retrieve (find and download the statement and materials), Implement, Report, Attach (submit the solution back to the SDO).
_Avoid_: полный цикл

**Практическая работа (ПР)**:
Практическое занятие-пара: работа №N покрывает занятия 2N−1 и 2N; «ПР14» в речи пользователя — это занятие 14, то есть работа №7.
_Avoid_: искать файлы по имени «ПР14»; отождествлять номер работы с номером занятия

**Сборник методичек**:
Один общий PDF курса, содержащий методички серии практических работ; отдельных файлов на каждую работу не существует.
_Avoid_: ожидать индивидуальный файл «ПР<N>.pdf» на странице работы

**Аббревиатура дисциплины**:
Слово из кириллических первых букв полного названия («пепис» ← «Программирование электронных приборов и систем»). В документах сосуществуют варианты «пепис» и «ПЭПиС» — это одно и то же слово; латинское написание («pepis») совпадений не даёт.
_Avoid_: искать по латинской аббревиатуре; считать «пепис» и «ПЭПиС» разными словами
