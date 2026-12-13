---
id: agency-handoff
name: agency-handoff (session handoff between agents)
kind: script
cost: free
covers: ["script:scripts/agency-handoff.py"]
audited: 2026-12-13
sources_read: ["agency-handoff.py docstring and help", "skills/agency-handoff/SKILL.md"]
inventory: python:scripts/agency-handoff.py
entry: python scripts/agency-handoff.py
summary: Package a Claude Code or Codex session into a continuation brief for another agent (Claude, Codex or Antigravity), with steering and notes.
---

# agency-handoff

## Parts

- `--list` recent sessions; `--source` codex, claude or auto; `--target` claude, codex or antigravity; `--session`, `--brand`, `--output`, `--steering`, `--notes`.

## Combines with

- agency-handoff skill; vault-tools session logs.

## Proven

- Cross-agent handoffs between Codex and Claude Code.

## Cannot or untested

- It summarises a transcript; it does not move live tool state such as browser sessions.

## Log

- 2026-12-13: Card written.
