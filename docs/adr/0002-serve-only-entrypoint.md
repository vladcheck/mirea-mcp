# Serve-only entrypoint: bare `mirea-mcp` prints help

MCP clients conventionally launch the server as a bare command, but this package also carries management subcommands (`setup`, `config`). Decided: bare `mirea-mcp` prints help; the MCP server starts only via `mirea-mcp serve` (stdio) or `mirea-mcp serve --http [host:]port` (streamable HTTP, loopback default). Client configurations therefore read `{"command": "mirea-mcp", "args": ["serve"]}`.

## Considered Options
- Bare command starts the server (the common convention) — rejected: management subcommands become second-class and unconfigured first runs yield protocol silence instead of guidance.
- Bare launches the setup wizard when unconfigured, server otherwise — rejected: command behavior that depends on stored state hides the help path and surprises scripts.

## Consequences
- Every client config must include the explicit `"serve"` argument; the README documents the snippet per client.
- Writing client configs automatically (`mirea-mcp register`) stays out of scope for v1 — app-owned JSON files are fragile to edit.

Status: accepted (2026-12-03)
