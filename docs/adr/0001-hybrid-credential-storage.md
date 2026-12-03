# Hybrid credential storage: OS keychain with plaintext fallback

The tool ships as an installable CLI (PyPI), so credentials can no longer live only in a repo-local `.env`. Decided: the login email and settings go to `config.toml` in the OS-appropriate config directory (platformdirs), chmod 0600; the password goes to the OS keychain via `keyring` (macOS Keychain / Windows Credential Manager / Secret Service); where no keychain service exists (headless Linux), the password falls back to the same 0600 file and `mirea-mcp config` labels it `plaintext`. `MIREA_LOGIN` / `MIREA_PASSWORD` environment variables override stored values (compatibility with the old `.env` workflow; precedence: env > keychain > file).

## Considered Options
- Pure keyring everywhere — rejected: `config set --password` would hard-fail on headless Linux without a secret-service daemon.
- Paths-only plaintext 0600 — rejected: weakest storage for a password on desktop systems where a keychain exists.
- Env vars only — rejected: the CLI's `config set` could not persist anything.

## Consequences
- The on-disk/keychain layout becomes a user-visible contract once published; changing it later requires migration code.
- The config-resolution layer must track each value's provenance (env / keychain / file path) — displayed by `mirea-mcp config`, never the password itself.
- One extra runtime dependency (`keyring`); the state directory relocates to a platform-appropriate path (today it anchors at a package-relative path that only works in a repo checkout).

Status: accepted (2026-12-03)
