"""CLI shell for mirea-mcp (ADR-0002: bare command prints help; `serve` starts the server)."""
from __future__ import annotations

import importlib.metadata
from typing import Annotated

import typer

from mirea_mcp import server, settings


def _tools_help() -> str:
    """Name + first docstring line for every MCP tool the server exposes."""
    import asyncio

    tools = asyncio.run(server.mcp.list_tools())
    bullets = []
    for tool in tools:
        summary = (tool.description or "").strip().splitlines()
        bullets.append(f"- {tool.name} — {summary[0] if summary else ''}")
    return "MCP tools (exposed via `mirea-mcp serve`):\n\n" + "\n".join(bullets)


app = typer.Typer(
    help=(
        "MCP server for RTU MIREA student data (SDO + Pulse).\n\n"
        + _tools_help()
    ),
)


def _parse_http_target(target: str) -> tuple[str, int]:
    """Parse "[host:]port"; default host is loopback (ADR-0002)."""
    host, sep, port = target.rpartition(":")
    if not sep:
        host, port = "127.0.0.1", target
    if not port.isdigit():
        raise ValueError(f"invalid port: {port!r}")
    return (host or "127.0.0.1", int(port))


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"mirea-mcp {importlib.metadata.version('mirea-mcp')}")
        raise typer.Exit(code=0)


@app.callback(invoke_without_command=True)
def _root(
    ctx: typer.Context,
    version: Annotated[
        bool | None,
        typer.Option(
            "--version",
            callback=_version_callback,
            is_flag=True,
            help="Print version and exit.",
        ),
    ] = None,
) -> None:
    if ctx.invoked_subcommand is None:
        typer.echo(ctx.get_help())
        raise typer.Exit(code=0)


@app.command()
def serve(
    http: Annotated[
        str | None,
        typer.Option(
            "--http",
            metavar="[HOST:]PORT",
            help="Serve over streamable HTTP instead of stdio.",
        ),
    ] = None,
) -> None:
    if not settings.is_configured():
        typer.secho("Not configured — run: mirea-mcp setup", fg="red", err=True)
        raise typer.Exit(code=1)
    if http is None:
        server.main()  # stdio
        return
    host, port = _parse_http_target(http)
    server.mcp.run(transport=_fastmcp_transport_name(), host=host, port=port)


def _fastmcp_transport_name() -> str:
    """Return the streamable-HTTP transport name accepted by the installed fastmcp."""
    import inspect

    import fastmcp

    sig = inspect.signature(fastmcp.FastMCP.run)
    param = sig.parameters.get("transport")
    default = param.default if param else None
    # fastmcp >= 2.x renamed "streamable-http" to "http".
    if isinstance(default, str) and default in {"http", "streamable-http"}:
        return default
    return "http"


@app.command()
def setup() -> None:
    email_default = None
    resolved = settings.get_email()
    if resolved is not None:
        email_default = resolved.value
    email = typer.prompt("Email", default=email_default or "", show_default=bool(email_default))
    password = typer.prompt("Password", hide_input=True)
    settings.set_email(email)
    settings.set_password(password)
    typer.echo("Credentials stored.")


config_app = typer.Typer()
app.add_typer(config_app, name="config")


@config_app.command("set")
def config_set(
    email: Annotated[str | None, typer.Option("--email", help="Email address.")] = None,
    password: Annotated[
        bool, typer.Option("--password", help="Prompt for the password (hidden).")
    ] = False,
    downloads_dir: Annotated[
        str | None, typer.Option("--downloads-dir", help="Downloads root directory.")
    ] = None,
) -> None:
    downloads_dir_given = downloads_dir is not None
    if downloads_dir_given:
        settings.set_downloads_dir(downloads_dir)
    email_given = email is not None
    if downloads_dir_given and not email_given and not password:
        typer.echo("Downloads dir stored.")
        return
    if password and not email_given:
        # --password alone: hidden prompt only, email untouched.
        pwd = typer.prompt("Password", hide_input=True)
        settings.set_password(pwd)
        typer.echo("Password stored.")
        return
    if email is None:
        email = typer.prompt("Email")
    settings.set_email(email)
    if password or not email_given:
        # --password given, or bare `config set` (setup-like): hidden password round.
        pwd = typer.prompt("Password", hide_input=True)
        settings.set_password(pwd)
        typer.echo("Email and password stored.")
    else:
        typer.echo("Email stored.")


@config_app.command("unset")
def config_unset(
    email: Annotated[bool, typer.Option("--email", help="Unset the email.")] = False,
    password: Annotated[bool, typer.Option("--password", help="Unset the password.")] = False,
) -> None:
    if not email and not password:
        typer.secho(
            "Nothing to unset — pass --email and/or --password.",
            fg="red",
            err=True,
        )
        raise typer.Exit(code=1)
    if email:
        settings.unset_email()
        typer.echo("Email unset.")
    if password:
        settings.unset_password()
        typer.echo("Password unset.")


@config_app.callback(invoke_without_command=True)
def config_show(ctx: typer.Context) -> None:
    if ctx.invoked_subcommand is not None:
        return
    email = settings.get_email()
    if email is None:
        typer.echo("email: (not set)")
    elif email.source is settings.Source.ENV:
        typer.echo(f"email: {email.value}, comes from {email.origin} (env)")
    else:  # FILE, PLAINTEXT, KEYCHAIN
        typer.echo(f"email: {email.value}, comes from {email.origin}")
    password = settings.get_password()
    if password is None:
        typer.echo("password: (not set)")
    elif password.source is settings.Source.ENV:
        typer.echo(f"password: comes from {password.origin} (env)")
    elif password.source is settings.Source.KEYCHAIN:
        typer.echo("password: comes from keychain")
    else:  # PLAINTEXT (fallback when no keychain)
        typer.echo(f"password: comes from {password.origin} (plaintext)")
    d = settings.get_downloads_dir()
    if d.source is settings.Source.DEFAULT:
        typer.echo(f"downloads_dir: {d.value} (default)")
    elif d.source is settings.Source.ENV:
        typer.echo(f"downloads_dir: {d.value}, comes from {d.origin} (env)")
    else:  # FILE (config.toml)
        typer.echo(f"downloads_dir: {d.value}, comes from {d.origin} (file)")


def main() -> None:
    app()


if __name__ == "__main__":
    main()
