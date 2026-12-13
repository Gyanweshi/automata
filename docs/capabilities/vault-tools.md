---
id: vault-tools
name: Vault tools (notes, search, brand context, decisions, session logs)
kind: cli
cost: free
covers: ["cli:agency-note", "cli:agency-vault-search", "cli:agency-decisions", "script:scripts/brand_context.py", "script:scripts/log_session_to_vault.py", "dep:obsidian-vault"]
deps: ["obsidian-vault"]
audited: 2026-12-13
sources_read: ["agency-note, agency-vault-search, agency-decisions help", "brand_context.py and log_session_to_vault.py", "CLAUDE.md context layers"]
inventory: cli:agency-note+agency-note save+agency-note canvas+agency-vault-search+agency-decisions
entry: agency-note, agency-vault-search, python scripts/brand_context.py
summary: The Obsidian vault from the shell - find everything about a brand (note, drafts, workspace, tagged notes), save in-session work as a vault draft with a canvas board, search the chunked vault index by meaning, log sessions to Agent_Sessions and brand history, and review the model's logged decisions and calibration.
---

# Vault tools

## Parts

- brand_context.py BRAND (`--contents` searches note text; `--vault` prints the vault path): brand note, Drafts folder, workspace, other matches.
- agency-note: save (`--title`, `--type` drafts subfolder, `--brand` or `--topic`, `--body` file or -, `--tags`, `--no-canvas`) and canvas (`--overwrite`).
- agency-vault-search QUERY (`--num-results`, `--collection`, `--db-path`): chunked second_brain_v2 index, cites [[Note#Heading]].
- agency-decisions: list, show, verdict, review, calibration (`--workspace`).
- log_session_to_vault.py: Claude Code Stop hook or `--codex-current`; writes only with `--commit-vault` and `--commit-reason`.
- Obsidian vault: notes, Bases, canvas boards; brand notes are the source of truth.

## Combines with

- Every agent writes drafts here; make vault-index and rag-eval maintain the search index.

## Proven

- Nightly index rebuild and rag-eval (memory: vault watchdog + RAG index).

## Cannot or untested

- Canonical brand Memory changes need approval (status final).

## Log

- 2026-12-13: Card written.
