## Agent skills

### Issue tracker

Issues live as GitHub Issues in `vladcheck/mirea-mcp`, operated via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Defaults kept: label string equals the canonical role (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` at the repo root, decisions in `docs/adr/`. See `docs/agents/domain.md`.

## Skills

- **conventional-git** — how conventional commits work. Important, because this repo uses release-please: commit messages drive the changelog and version bumps.
- **humanize** — how to write human-readable artifacts.
