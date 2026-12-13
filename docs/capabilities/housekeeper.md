---
id: housekeeper
name: Housekeeper and session watchdog
kind: cli
cost: free
covers: ["cli:agency-housekeeper", "cli:agency-housekeeper-install", "cli:agency-session-watchdog", "script:scripts/install-housekeeper-watchdog.py"]
audited: 2026-12-13
sources_read: ["agency-housekeeper help and subcommand help", "agency-housekeeper-install help", "skills/agency-housekeeper/SKILL.md"]
inventory: cli:agency-housekeeper+agency-housekeeper audit+agency-housekeeper apply+agency-housekeeper clear-workspace+agency-housekeeper triage+agency-housekeeper purge+agency-housekeeper-install
entry: agency-housekeeper audit
guide: skills/agency-housekeeper/SKILL.md
summary: Tidy the repo and vault safely - a read-only audit that sorts files into keep, review and safe-delete, applies only fingerprint-verified deletes into a quarantine, triages review findings, purges old quarantine, and runs on a daily schedule; the session watchdog indexes new session notes.
---

# Housekeeper and session watchdog

## Parts

- audit (`--repo`, `--vault`, `--report`, `--plan`, `--min-age-days`, `--commit-vault`, `--commit-reason`): read-only plan.
- apply (`--plan`, `--confirm`): fingerprint-verified safe deletes into quarantine.
- clear-workspace (`--repo`, `--retention-days`, `--confirm`): quarantine untracked workspace content.
- triage (`--plan`, `--report`, `--json`, `--advise`, `--advise-limit`): rules-based grouping of review findings.
- purge (`--older-than-days`, `--confirm`): delete expired quarantine.
- agency-housekeeper-install and install-housekeeper-watchdog.py (`--daily-at`, `--retention-days`, `--dry-run`): native scheduler.
- agency-session-watchdog: watches session notes and indexes them (no options).

## Combines with

- agency-housekeeper skill; vault-tools.

## Proven

- Daily schedule on this machine.

## Cannot or untested

- It does not organise unrelated repositories.

## Log

- 2026-12-13: Card written.
