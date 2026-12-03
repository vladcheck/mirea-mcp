# No `status` command in the CLI

The original CLI sketch included `mirea-mcp status` reporting a Configured ← Authenticated chain (log-fail-first). Offline checks can only inspect cached sessions; a truthful Authenticated verdict requires a live login probe. But authentication is only meaningful in the context of a running service — and the MCP `mirea_status` tool already reports it to the agent. Decided: the CLI has no status command. `serve` fails fast with a "run `mirea-mcp setup`" hint when credentials are missing, and `mirea-mcp config` prints per-value provenance instead.

## Considered Options
- Offline-only status — rejected: "authenticated" reduced to "a cached session exists" misleads more than it informs.
- Offline default + `--deep` live probe — rejected: extra flag surface for marginal value now that verdicts live in the service.

## Consequences
- Configured / Authenticated remain domain concepts (see GLOSSARY.md); the log-fail-first chain term is retired.
- The MCP `mirea_status` tool is untouched and remains the diagnostics surface.

Status: accepted (2026-12-03)
