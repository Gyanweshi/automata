---
id: agency-research
name: agency-research (research agent CLI)
kind: cli
cost: free
covers: ["cli:agency-research"]
audited: 2026-12-13
sources_read: ["agency-research --help", "skills/agency-research/SKILL.md", "skills/agency-research/METHODOLOGY.md headings"]
inventory: cli:agency-research
entry: agency-research --brand SLUG
guide: skills/agency-research/SKILL.md
summary: Competitor and audience research for a brand - scrapes competitor social accounts (Instagram and other platforms), content audit, comments and sentiment listening, ad library audit, visual DNA of feeds, adjacent accounts, competitors' own hashtags (hashtag pages optional), optional NotebookLM synthesis; writes JSON for the other agents and a vault draft.
---

# agency-research (research agent CLI)

## Parts

- Scope: `--brand`, `--platforms`, `--post-count`, `--all-intel`, `--listen` or `--no-listen` (comments and sentiment), `--audit-ads` or `--no-audit-ads` (ad library), `--no-visual-dna`, `--no-comments`, `--adjacencies` or `--no-adjacencies` (related accounts), `--notebooklm`.
- Scrapers: `--scraper` playwright (default; works in the logged-in Chrome window on `--chrome-port`, default 9224, else its own browser) or browser-act; `--social-backend` playwright or browser-act; `--browser-act-mode` stealth or session; `--browser-act-session-name`, `--browser-act-browser`, `--browser-act-proxy-region` (paid proxy); `--instagram-login-mode` and `--social-login-mode` auto or manual; `--playwright-post-dwell-seconds`; `--evidence-screenshots` failures or all; `--hashtag-pages` (off by default); `--site`; `--mode`.
- Run control: `--parallel`, `--max-workers`, `--dry-run`, `--latest`, `--list`, `--format` json or summary, `--no-markdown`, `--workspace`, `--brands-dir`, `--commit-vault` with `--commit-reason` (vault writes stay draft otherwise).

## Combines with

- agency-storyboard and agency-content read its output; swipe-graph for format statistics; instagram-mobile for mobile-only search.

## Proven

- Used for client competitor and market research (see the brand notes in the vault).
- 2026-12-17: Maple, Instagram, @cashify and @buytetro, 20 posts each, in the logged-in Chrome: likes, comments and dates matched the post pages on 40 of 40; a second run returned the same 40 posts. About 2 minutes for the two competitors; the three hashtag pages added 3 more, so they are now off by default.

## Cannot or untested

- Interpretation, interviews and triangulation are human work (METHODOLOGY.md); the scrape gives structural facts.
- A collab post is counted as the competitor's own: 7 of 40 Maple-run posts were owned by another account (the owner is in the post link, e.g. instagram.com/asifhindustanii/reel/...).
- Hashtag pages (`--hashtag-pages`) mix old popular posts from any account; only 28 of 60 were the same on a second run minutes later.

## Log

- 2026-12-13: Card written from the CLI help.
- 2026-12-17: Hashtag pages off by default; speed and accuracy from the Maple run.
