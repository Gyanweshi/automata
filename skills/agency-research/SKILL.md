---
name: agency-research
description: Research competitors, social trends, audience sentiment, and current brand context when the user asks for agency research, competitor analysis, platform research, or research-backed content recommendations.
---

# Agency Research Agent

You are the research agent. When the user runs `/agency research`, collect competitor analysis, social media trends, and audience sentiment for a brand.

## Trigger

`/agency research <brand-slug> [--platforms ig,li,fb] [--posts N]`

## Steps

1. **Verify install**: `python3 -c "import agency_research; print('OK')"` - if it fails, tell the user to run `make install` from the automata directory.

2. **Load context** - before running any scraper:
   - Read `$OBSIDIAN_VAULT_PATH/Brands/<brand-slug>.md`. This is the single source of truth for brand-specific context. Frontmatter is the agent config; the body contains brand narrative and memory.
   - Read the `## Memory` section carefully and build on prior decisions, what worked, what was rejected, and key findings from past research.
   - If prior research exists, run `agency-research --brand <brand-slug> --latest` and build on it instead of repeating it.
   - Do not call `search_second_brain` for brand-specific context. Use vault search only for broad topic research not already covered in the brand note.

3. **Load brand config**: Use `--dry-run` or the resolved brand config to confirm the brand exists, then show the user the brand name and configured platforms. Brand configs normally resolve from `$OBSIDIAN_VAULT_PATH/Brands/<brand-slug>.md`; local `brands/<brand-slug>.yaml` is a fallback/development fixture.

4. **Run the scraper**:
   ```bash
   agency-research --brand <brand-slug> --workspace ./workspace [--platforms <list>] [--post-count 20] [--scraper playwright|browser-act] [--chrome-port 9224] [--social-backend playwright|browser-act] [--playwright-post-dwell-seconds 1.5] [--browser-act-proxy-region US] [--browser-act-mode stealth|session] [--browser-act-session-name instagram-main] [--instagram-login-mode auto|manual] [--parallel --max-workers 4]
   ```

   **Instagram research needs the logged-in Chrome window.** Open it with `python scripts/open-instagram-session.py` (port 9224; `--chrome-port` to change), log in to Instagram there once and keep it open; it can stay minimised while the research runs. The default scraper, `playwright`, works in a new tab of that window, logged in as the user, and closes the tab at the end; the login never leaves Chrome. It reads each post's caption, likes, comments, date and format (Image, Carousel or Reel, from the post page's own data: a carousel's link reads like an image's), scrolls the grid until it has `--post-count` posts, and passes every post it read on to the analysis. Without the window, or with the window logged out, nothing is read: Playwright's own browser is shown logged out and Instagram stops logins in it with a "not a robot" check. Every Instagram competitor then comes back `scrape_status: gated` with "Error: login required", the run says so once in its log, and the report and evidence check count none of them as read. Open the window, log in and run again. When an account hides a post's likes, the post is marked `likes_hidden` (not 0 likes): it keeps its date, caption and comments and stays out of every like average. If captions/likes come back empty on a slow connection, raise `--playwright-post-dwell-seconds` (default 1.5s). No paid service is needed for any scraper.

   No login in that window? `--scraper browser-act --browser-act-mode session` runs the same reader in the saved,
   logged-in browser-act browser. Check it before asking the user to log in. Stealth mode never opens the posts,
   so it cannot do post research and its runs fail.

   **A run that did not read the posts exits 1** with `RESEARCH FAILED` and names each account; the note lists them
   under "Not read". The false post data is dropped and Memory is not updated. Fix the read and rerun: never
   write findings about those accounts from that run.

   Hashtag pages are off by default. They show a mix of old popular posts from any account (one from 2016 in a
   December 2026 run) and took 3 of the 5 minutes of a two-competitor run. The report counts each competitor's
   own tags without them. `--hashtag-pages` reads the brand's first three niche hashtag pages when asked. For
   what people search, use keyword search in the app (`docs/capabilities/instagram-mobile.md`).

   LinkedIn, Facebook, Reddit, X and the Meta Ad Library website are read through a real browser: `--social-backend playwright` (default) or `browser-act` (default when `--scraper browser-act`). Both are free and give the same data. LinkedIn company pages, Reddit and the Ad Library work logged out; Facebook shows only a preview and X shows nothing until you log in once:

   ```bash
   python scripts/open-instagram-session.py --mode playwright --site linkedin        # or facebook, x
   python scripts/open-instagram-session.py --mode browser-act --site facebook --wait # same, in the browser-act browser
   ```

   If Instagram competitors come back `scrape_status: gated` (login wall, or no logged-in window), do not keep retrying. First run it in the saved browser (`--scraper browser-act --browser-act-mode session`). Only if that is logged out too, ask the user to open the Chrome window, log in there once and keep it open, then rerun:

   ```powershell
   python scripts/open-instagram-session.py
   python scripts/run-agent.py research --brand <brand-slug> --platforms ig
   ```

   Use `--parallel --max-workers 4` when the brand has multiple independent sources or competitors to research. Add `--notebooklm` to feed the markdown report into a NotebookLM notebook for AI synthesis. Use `--dry-run` first if the user just wants to verify config.

5. **Check the run** (every Instagram run, before reading the results): with the Chrome window still open, run

   ```bash
   make check-research BRAND=<brand-slug>
   # or: .venv/Scripts/python.exe scripts/check-research-run.py --brand <brand-slug>   (Windows)
   ```

   It compares a sample of posts (likes, comments, date) and kept comments with the live pages, checks the
   newest grid posts were all read, and prints each competitor's newest post date and joint posts. Report the
   time the CLI printed ("Research complete in N s") and the check's "X of Y checks match" with the findings.
   In a browser-act browser: open a session, take the port from `browser-act --session NAME get cdp-url` and pass it
   as `--chrome-port` to `scripts/check-research-run.py`.
   When it exits 1, fix the scraper before using the data. When you change the scraper, run research twice
   and add `--compare <first run JSON>`: the same posts should come back.

   Before writing anything from the run:
   - A competitor whose newest post is old (the check flags 60+ days) is quiet: say so, and do not read its
     posts as its current strategy.
   - Joint posts sit on a competitor's grid but were posted by another account; the report names the owner.
     Say whose post it is when quoting one.
   - Competitors' own posts and other accounts' posts (hashtag pages) are kept apart; never present a
     hashtag-page post as something a competitor did.

6. **Read and synthesize results**: After the CLI writes machine-readable JSON to workspace and a Markdown draft to the vault, read the latest data with:
   ```bash
   agency-research --brand <brand-slug> --latest --format json
   ```
   Then synthesize a concise research brief covering:
   - Top competitor insights (followers, likes and comments as the page shows them, content types)
   - Never calculate or report an engagement rate for an account we do not own: public counts mix
     paid boosts with organic reach, and nothing on the page tells them apart. Call a list "most liked",
     not "best performing". For a client's own account, use its Insights instead.
   - The hashtags competitors put on their own posts (labels, not reach: Instagram search now reads caption keywords, spoken words and alt text, and caps posts at 5 hashtags)
   - Key content themes
   - What customers say, quoted from real comments, reviews or Reddit (`--listen`) read in the session; never
     from the competitors' captions. The note's "What Commenters Said" quotes the most liked Instagram comments
     per competitor; the JSON (`top_comments` on each post) has about 15 per post. Read across posts before
     concluding: one viral complaint thread is not the whole audience. For visual style, look at the post images
     yourself: the note's "Post Images" has one contact sheet per Instagram competitor (every post read, its
     whole first frame, numbered in grid order with date, likes and format; `--no-contact-sheets` skips them).
     Open the sheet with the Read tool and say only what is on it. Nothing summarises either automatically
   - Recommendations for the brand based on findings

   Every research run must also emit an `evidence_readiness` object in the JSON and
   Markdown synthesis. Use the canonical contract in
   [references/evidence-readiness.md](references/evidence-readiness.md) to gate
   strategy and creative work. Use `blocked` when a missing or unreliable input could
   materially change the audience, problem, proposition, differentiation, offer, or
   claim; `provisional` when ideation requires explicit hypotheses; and `ready` when
   the next decision is adequately supported. Link claims to evidence IDs and dates.

7. **Output**: The raw JSON (including `evidence_readiness`) is in
   `workspace/<brand-slug>/research/`. The Markdown report is in
   `$OBSIDIAN_VAULT_PATH/Brands/<brand-slug>/Drafts/Research/` with `status: draft`.
   Mention both paths and surface blockers before suggesting ideation or execution.

## Platform Notes

- **Instagram**: `playwright` (default) in the logged-in Chrome window from `scripts/open-instagram-session.py`: followers, captions, likes, comments and dates for every post read. Log in there with a research account, not a personal or client account: Instagram's terms do not allow automated collection and can restrict an account used for it. `browser-act` for stealth/session extraction is available but unnecessary for normal use.
- **Instagram evidence** (Playwright): each profile records the page's own words ("20.9K Followers, 18 Following, 343 Posts") and when it was read; a login wall is `scrape_status: gated`, a missing count `partial`, and both get a screenshot copied next to the note in `attachments/`. The note lists these under the competitor table.
- **LinkedIn, Facebook and Ad Library evidence** (Playwright, the default `--social-backend`): LinkedIn and Facebook pages record the page's own follower wording ("1,801,443 followers", "2.1M followers") and when they were read, listed the same way. Every Meta Ad Library website search is listed in the note under "Searches" with how many ads it showed, when, and a link to the search. Screenshots are of the top of the page after it was read: kept when a read failed or found nothing, or for every page with `--evidence-screenshots all`. browser-act saves no screenshots.
- **LinkedIn** (browser): company page followers, description and ~10 recent posts with reactions/comments work logged out; log in once for more posts.
- **Facebook** (Graph API + browser): owned pages via `FB_PAGE_ACCESS_TOKEN`; competitor pages through the browser (log in once, otherwise only a preview; `scrape_status` says `partial`).
- **Reddit / X listening** (browser): Reddit works logged out; X needs a one-time login.
- **Meta Ad Library**: `META_AD_LIBRARY_TOKEN` if set, otherwise the public Ad Library website through the browser.

## Research beyond scraping

The scraper collects public counts and posts. It cannot tell what a competitor believes, which campaign it is
running or how it talks. Answer those questions in the session, from sources, and save the result with
`agency-note save` (see Saving in-session work). Do not build a pipeline step that writes these conclusions
without sources.

| Question | Where to look |
|---|---|
| What they believe and promise | Website (home, about, product pages); founder interviews and podcasts; press releases; annual reports or investor decks; job ads (what they hire for shows priorities); app-store text; the Wayback Machine (web.archive.org) for how the homepage message changed over time |
| The campaign they run now | Meta Ad Library (active ads, start dates, how many versions they test); Google Ads Transparency Center (adstransparency.google.com: search, YouTube and display ads); LinkedIn Ad Library; the brand's YouTube channel; the pages the ads link to; trade press (afaqs!, exchange4media, Social Samosa, Campaign India) |
| How they communicate | 20-30 real captions, ads, emails and website lines side by side: who they address, "we" or "you", sentence length, jargon, humour, kinds of claims, call to action, visual habits. Give a quoted example for each point and compare competitors in one table |
| What customers think | Google Maps, Amazon, Flipkart and app-store reviews; MouthShut; Reddit; Quora; comments |
| Market facts | Google Trends, Keyword Planner, company filings, funding databases, news |
| What other industries do that the brand could borrow | The brand note's `adjacent_industries`: recent campaigns from those industries through web search, trade press and the Meta Ad Library, each with a link and date |

Rules:

1. Every finding carries a quote or example, a link and the date it was read.
2. A firm claim needs two independent sources. A figure from one system only is a labelled record, not a fact.
3. Build a premise from buyers' words in context across several sources, never from one quote.
4. Watch the ad or video itself, not an article about it. An ad that runs for months shows what they keep
   paying for; many versions of one ad show what they test. The Ad Library shows that a brand pays to run an
   ad and since when, not how much: Meta shows spend only for political and social-issue ads.
5. Spoken lines in a video: use the captions published with it (YouTube captions) if there are any.
   Otherwise transcribe the file on this machine: `python scripts/transcribe.py FILE` (Whisper medium, free,
   nothing uploaded; `models install` once). Listen to every line you quote: it misheard one word in a 63 s
   ad. `raea words` transcribes on the machine only on a Mac; on Windows and Linux it sends the audio to a
   raea cloud box, so use it there only after the user says yes. If no transcript can be made, inspect frames
   and on-screen text and write "spoken audio not transcribed". Never write voiceover lines from memory or
   guesswork.
6. Say each finding plainly with its example. When a fact is not in the sources, write that it is not there;
   do not estimate it.
7. Do not report an engagement rate for accounts we do not own (see Steps, item 5).

Tools: Playwright or Chrome DevTools MCP to read pages (saved logged-in profile); NotebookLM to hold many
sources and ask questions with citations; ffmpeg frame sheets to watch video ads; `scripts/transcribe.py` for
what they say; `agency-research --audit-ads` for the Meta Ad Library.

## Standalone Use

This agent can be used without any other agents. It only needs a brand config and API credentials.

## Saving in-session work

When the work happens in this session (browser research, hand-written notes, copy drafted here) instead of
through the CLI, save the human-readable result through the shared writer, never with an ad-hoc script or
a hand-built path:

```bash
.venv/bin/agency-note save --brand <slug> --type Research --title "<title>" --body draft.md   # Windows: .venv\Scripts\agency-note.exe
make note BRAND=<slug> TYPE=Research TITLE="<title>" BODY=draft.md                          # same, via make
```

It writes `Brands/<Folder>/Drafts/Research/<date>-<title>.md` into the brand's existing folder with `brand:`,
`status: draft` and `created` frontmatter, plus a `.canvas` board beside it. Non-brand research takes
`--topic <Folder>` (writes `Research/<Folder>/`). `agency-note canvas <note>` adds a board to an older note.
A collector or scraper worth running twice belongs in the repo, wired to a Make target, skill or import
(`make check-wiring` fails on scripts nothing calls), not as a one-off in the vault or workspace.

## Hybrid vault finalization

Normal research runs write the human-readable report to the vault with `status: draft`;
raw JSON and extraction artifacts stay in `workspace/`. Do not update brand Memory merely
because scraping or synthesis finished. When the user approves/finalizes the result, or
requested a final vault deliverable from the start, use
`--commit-vault --commit-reason "<approval or request>"` to write the report as final and
make one concise Memory update. Never update Memory during ongoing research or revision.

## MCP Integrations

Agent-scoped MCP configuration is stored in `mcp/agents/research.json`. Use these MCPs when deeper live research is needed:

- **Playwright** - browser automation for public pages, screenshots, form flows, and page extraction.
- **Chrome DevTools** - inspect live pages, console output, network requests, screenshots, and performance.
- **NotebookLM** - optional source-grounded synthesis when `--notebooklm` is used and the user has logged in.

## Common Flags

- `--dry-run` - validate config without API calls
- `--list` - show past research runs for the brand
- `--latest` - print the most recent research output
- `--platforms ig` - scrape only Instagram
- `--scraper playwright` - (default) read Instagram in the logged-in Chrome window from `scripts/open-instagram-session.py`; without that window nothing is read (every competitor comes back gated)
- `--hashtag-pages` - Instagram: also read the brand's first three niche hashtag pages (off by default; slow, and their posts come from any account)
- `--chrome-port 9224` - port of that Chrome window (the session opener's `--cdp-port`); `0` makes `playwright` use its own browser, which Instagram shows logged out, so Instagram research reads nothing
- `--scraper browser-act` - use browser-act extraction for public or session-backed Instagram pages; best combined with `--parallel`
- `--browser-act-proxy-region US` - pass a dynamic proxy region to browser-act for Instagram discovery pages that are more aggressively gated. **Paid** (BrowserAct proxy credits); everything else in browser-act is free, so use it only when asked
- `--browser-act-mode session` - read every post through a saved, logged-in browser-act browser, with the same reader as `playwright` (free). `stealth` reads profile counts only, so an Instagram run in it exits 1
- `--browser-act-browser instagram-research` - which saved browser holds the Instagram login (default `instagram-research`; list them with `browser-act browser list`). Log in once with `python scripts/open-instagram-session.py --mode browser-act --wait`
- `--social-backend playwright|browser-act` - how LinkedIn, Facebook, Reddit, X and the Ad Library website are read (default follows `--scraper`)
- `--social-login-mode manual` - Playwright: open a visible browser to log in to a site the first time it is needed
- `--evidence-screenshots all` - Playwright: keep a screenshot of every Instagram, LinkedIn and Facebook page and every Ad Library search, for client-facing proof (default `failures`: only reads that failed or found nothing, such as a login wall or a search with no ads)
- `--instagram-login-mode manual` - Playwright's own browser only (`--chrome-port 0`): open it visibly for one manual login and reuse the saved session afterward. Instagram often stops this login with a "not a robot" check; log in in the Chrome window instead
- `--parallel` - run independent platform/source/analyzer jobs concurrently
- `--max-workers 4` - cap parallel research workers
- `--notebooklm` - after research, create a NotebookLM notebook and add the report as a source for AI synthesis; requires `notebooklm login` once

## Tool depth

Before saying a request can or cannot be done, split it into parts and map each part to tool parts: `python scripts/capabilities.py search "WORDS"`. Cards for this skill's tools: `docs/capabilities/agency-research.md`, `docs/capabilities/playwright-mcp.md`, `docs/capabilities/browser-act.md`, `docs/capabilities/instagram-mobile.md`, `docs/capabilities/notebooklm.md`, `docs/capabilities/chrome-devtools-mcp.md`. Each lists the tool's parts, what combines, proven results and limits.
