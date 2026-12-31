---
id: agency-research
name: agency-research (research agent CLI)
kind: cli
cost: free
covers: ["cli:agency-research", "script:scripts/check-research-run.py"]
audited: 2026-12-13
sources_read: ["agency-research --help", "skills/agency-research/SKILL.md", "skills/agency-research/METHODOLOGY.md headings"]
inventory: cli:agency-research
entry: agency-research --brand SLUG
guide: skills/agency-research/SKILL.md
summary: Competitor and audience research for a brand - scrapes competitor social accounts (Instagram and other platforms), content audit, community listening (Reddit and others), ad library audit, competitors' own hashtags (hashtag pages optional), optional NotebookLM synthesis; writes JSON for the other agents and a vault draft.
---

# agency-research (research agent CLI)

## Parts

- Scope: `--brand`, `--platforms`, `--post-count`, `--all-intel`, `--listen` or `--no-listen` (Reddit and community posts), `--audit-ads` or `--no-audit-ads` (ad library), `--notebooklm`.
- Scrapers: `--scraper` playwright (default; works in the logged-in Chrome window on `--chrome-port`, default 9224; without it Instagram reads nothing and every competitor comes back gated) or browser-act; `--social-backend` playwright or browser-act; `--browser-act-mode` session (every post, same reader, in the saved logged-in browser) or stealth (profile counts only, so the run fails); a run whose posts were not read exits 1 and names the accounts; `--browser-act-session-name`, `--browser-act-browser`, `--browser-act-proxy-region` (paid proxy); `--instagram-login-mode` and `--social-login-mode` auto or manual; `--playwright-post-dwell-seconds`; `--evidence-screenshots` failures or all; `--hashtag-pages` (off by default); `--no-contact-sheets`; `--site`; `--mode`.
- Run control: `--parallel`, `--max-workers`, `--dry-run`, `--latest`, `--list`, `--format` json or summary, `--no-markdown`, `--workspace`, `--brands-dir`, `--commit-vault` with `--commit-reason` (vault writes stay draft otherwise).
- Run check: `make check-research BRAND=x` (scripts/check-research-run.py `--brand` or `--json`, `--sample`, `--compare` an earlier run, `--chrome-port`): live-page accuracy, grid completeness, newest post date, joint posts.

## Combines with

- agency-storyboard and agency-content read its output; swipe-graph for format statistics; instagram-mobile for mobile-only search.

## Proven

- Used for client competitor and market research (see the brand notes in the vault).
- 2026-12-17: Maple, Instagram, @cashify and @buytetro, 20 posts each, in the logged-in Chrome: likes, comments and dates matched the post pages on 40 of 40; a second run returned the same 40 posts. About 2 minutes for the two competitors; the three hashtag pages added 3 more, so they are now off by default.
- 2026-12-17: Instagram comments: the post page carries about 15 comments; giveaway entries, bare tags and emoji-only ones are dropped. Maple run: 135 kept on @cashify (all 20 posts), 35 on @buytetro (9 of 20); 10 of 10 sampled matched the live page; no extra time (106 s).

## Cannot or untested

- Interpretation, interviews and triangulation are human work (METHODOLOGY.md); the scrape gives structural facts.
- Instagram comments: only the ~15 the post page carries (most liked first), not every comment; replies are counted, not read.
- Visual style, what customers think and other industries' campaigns: no automatic summary. The note quotes real Instagram comments; read them, reviews and Reddit (`--listen`), look at the post images (one contact sheet per Instagram competitor in the note, under "Post Images"), and search the web for the brand's `adjacent_industries` in the session. The LLM steps that guessed these (visual DNA, comment analysis, adjacency map) were removed on 2026-12-17.
- Hashtag pages (`--hashtag-pages`) mix old popular posts from any account; only 28 of 60 were the same on a second run minutes later.
- Instagram without the logged-in Chrome window: nothing is read; every competitor comes back gated ("Error: login required").

## Log

- 2026-12-13: Card written from the CLI help.
- 2026-12-17: Login check needs the logged-in navigation; the Chrome window can be minimised (5 @grest.in posts, same data and time either way); @grest.in added to Maple: 3 competitors, 60 posts, 203 s, 19 of 19 checks matched.
- 2026-12-17: `make check-research BRAND=x` (scripts/check-research-run.py) checks a run against the live pages; the CLI prints the run time. Maple: 18 of 18 checks matched, all 12 newest grid posts read, @buytetro flagged quiet (415 days).
- 2026-12-17: Instagram scrape keeps the real comments on each post; the note quotes the most liked per competitor.
- 2026-12-17: Hashtag pages off by default; speed and accuracy from the Maple run.
- 2026-12-17: Adjacency map removed: it got only industry names and named "current" trends from model memory; it never produced output for any brand.
- 2026-12-17: Visual DNA and comment analysis removed (no images or comments ever reached them), with their switches, report sections and the storyboard prompt steer.
- 2026-12-17: Joint (collab) posts named with their real owner, read from the post link: 6 of 40 in the Maple run.
- 2026-12-18: Formats and hidden likes: carousels were counted as images (their link reads like one); the format now comes from the post page's data. Posts whose account hid the likes lost their date and caption and counted as 0 likes; now `likes_hidden`, left out of like averages, date and comments kept, and the run check compares only the date. Live @grest.in, 10 posts: 2 carousels and 2 hidden-like posts found; average likes 166.9 over the 8 that show likes (was 133.5 over 10); run check 18 of 18.
- 2026-12-18: Instagram contact sheets: each post's whole first frame from the post page's data (og:image is a square crop that cut Grest's logo), downloaded in the same Chrome tab; one labelled sheet per competitor in the note and canvas; `--no-contact-sheets` skips them. Live @grest.in, 10 posts: 33 s without, 35 s with, same likes and dates, about 30 KB a post. A post whose page gave no likes or date is labelled "likes not read".
- 2026-12-18: Proof for LinkedIn, Facebook and the Meta Ad Library (Playwright): follower wording, time read, every Ad Library search listed, screenshots of the page top after reading (kept on failure, or all with `--evidence-screenshots all`). Live: HubSpot LinkedIn 1,801,443 followers (8 s), Facebook 2.1M followers (8 s, logged out), "refurbished iphone" India 10 ads (6 s); each screenshot shows the number it proves.
- 2026-12-18: Branch review fixes: a logged-out run marks every Instagram competitor gated (it had no status and counted as read evidence); comments in Hindi, Tamil, Bengali and other Indian scripts are kept (vowel signs split them into too-short pieces); the run check expects only the posts a run reads (--post-count under 12 showed false misses).
