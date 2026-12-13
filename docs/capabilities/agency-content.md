---
id: agency-content
name: agency-content (content agent CLI)
kind: cli
cost: free
covers: ["cli:agency-content"]
audited: 2026-12-13
sources_read: ["agency-content --help", "skills/agency-content/SKILL.md"]
inventory: cli:agency-content
entry: agency-content --brand SLUG --type TYPE
guide: skills/agency-content/SKILL.md
summary: Brand-voice copy for Instagram and LinkedIn - captions, carousels, reels (timeline or retention script structures), posts, articles, document carousels, variations and a full week of briefs, plus the brand voice brief.
---

# agency-content (content agent CLI)

## Parts

- `--platform` instagram or linkedin; `--type` caption, carousel, reel, post, article or document_carousel; `--topic`, `--variations`, `--week`.
- `--script-framework` timeline (timestamped table) or retention (hook, lock-in, body, rehooks, CTA).
- `--voice-brief` prints the brand voice; `--dry-run`, `--format` json, markdown or summary, `--latest`, `--list`, `--no-markdown`, `--workspace`, `--brands-dir`, `--commit-vault`, `--commit-reason`.

## Combines with

- Reads research and storyboard output; check_client_copy before anything reaches the client.

## Proven

- Weekly calendars and carousels for brand clients (brand notes).

## Cannot or untested

- Platforms other than Instagram and LinkedIn are not options.

## Log

- 2026-12-13: Card written from the CLI help.
