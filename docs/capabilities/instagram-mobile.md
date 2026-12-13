---
id: instagram-mobile
name: Instagram mobile search and research logins
kind: script
cost: free
covers: ["script:scripts/bluestacks_instagram_search.py", "script:scripts/open-instagram-session.py", "dep:adb", "dep:ig-research-packages"]
deps: ["adb", "ig-research-packages"]
audited: 2026-12-13
sources_read: ["both scripts' help and docstrings", "memory: redroid Instagram mobile, check saved logins first"]
inventory: python:scripts/bluestacks_instagram_search.py+scripts/open-instagram-session.py
entry: python scripts/bluestacks_instagram_search.py --query WORDS
summary: Instagram's mobile-only keyword and aesthetic search driven through Android (adb on redroid or BlueStacks) - reels, top posts, accounts and tags with captions and screenshots - and one-time logins for Instagram, LinkedIn, Facebook, X and Reddit saved for research browsers.
---

# Instagram mobile search and research logins

## Parts

- bluestacks_instagram_search.py: `--query` (topic, format or aesthetic), `--tab` Reels, Top, Accounts or Tags, `--scrolls`, `--brand` (writes to workspace/<brand>/research and storyboards).
- open-instagram-session.py: `--mode` cdp, browser-act or playwright; `--site` instagram, linkedin, facebook, x or reddit; `--wait`; `--cdp-port`, `--profile`, `--browser-act-session-name`, `--browser-act-browser`.

## Combines with

- agency-research and swipe-graph for what accounts post; playwright-mcp and browser-act reuse the saved logins.

## Proven

- redroid mobile search with three known silent-failure traps (memory: redroid Instagram mobile).

## Cannot or untested

- Mobile search needs the Android container running and logged in.

## Log

- 2026-12-13: Card written.
