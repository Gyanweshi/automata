---
id: browser-act
name: browser-act (stealth browser CLI)
kind: cli
cost: mixed
covers: ["dep:browser-act"]
deps: ["browser-act"]
audited_pins: {"browser-act": "1.6.2"}
audited: 2026-12-13
sources_read: ["browser-act get-skills core (2.0.2)", "browser-act --help (1.6.2)", "memory: browser-act"]
inventory: help:browser-act --help
entry: browser-act
paid_commands: ["browser-act\\s+proxy\\s+buy", "--(dynamic|static)-proxy", "browser-act\\s+browser\\s+(create|renew)"]
summary: Browser automation CLI with anti-bot stealth - one-call rendered page extraction (markdown or HTML), full logged-in sessions on saved browsers (state, click, input, scroll, screenshots, network capture and HAR, cookies, tabs, media download), captcha help, and paid proxies.
---

# browser-act (stealth browser CLI)

Free for this usage; proxies and remote stealth browsers cost money. Read `browser-act get-skills core`
before use (a hook enforces it). Instagram runs in session mode on the saved browser instagram-research.

## Parts

- Extraction: stealth-extract (rendered markdown or HTML; anti-bot; parallel-safe).
- Sessions: browser (open, list, create, update, delete, renew, list-profiles, import-profile), session (list, close), switch-line, daemon.
- Navigation and input: navigate, back, forward, reload, click, input (`--mode` append or fill), keys, select, hover, upload, scroll, scrollintoview, wait (stable, selector, text), dialog, tab.
- Reading: state (indexed elements), screenshot, get (title, html, text, value, markdown, cdp-url), eval, eval-el, network (requests, request detail, HAR, offline), media (resources list and download), cookies (get, set, clear, export, import).
- Help and account: get-skills, auth, feedback, report-log, captcha-aid, solve-captcha, remote-assist, proxy (regions, list, buy: paid).
- Output flags: `--format` json or text.

## Combines with

- agency-research `--scraper browser-act`; instagram-mobile for mobile-only search.

## Proven

- Instagram research in session mode on the saved browser (memory: browser-act, check saved logins first).

## Cannot or untested

- Proxies and remote browsers cost money: ask first.

## Log

- 2026-12-13: Card written from the help and guide.
