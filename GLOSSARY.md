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
