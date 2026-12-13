---
id: playwright-mcp
name: Playwright MCP (logged-in browser for research)
kind: mcp
cost: free
covers: ["mcp:playwright", "dep:playwright-mcp", "dep:playwright-browsers", "dep:chrome"]
deps: ["playwright-mcp", "playwright-browsers", "chrome"]
audited_pins: {"playwright-mcp": "0.0.84"}
audited: 2026-12-13
sources_read: ["mcp-smoke tool list (25 tools)", ".mcp.json entry", "memory: social scraping routes, Instagram metric extraction"]
inventory: mcp:playwright
entry: mcp__playwright__*
summary: A real browser an agent drives - open pages, read the accessibility snapshot, click, type, fill forms, upload files, read network requests and console, run page JavaScript and take screenshots, on the saved logged-in profile used for social research.
---

# Playwright MCP

Configured with the persistent profile ~/.agency/chrome-instagram-cdp, so a login made with
`scripts/open-instagram-session.py` is reused. Playwright browsers also power shader_loop, check_deck and
html_to_pptx.

## Parts

- Navigation: browser_navigate, browser_navigate_back, browser_tabs, browser_close, browser_resize, browser_wait_for.
- Reading: browser_snapshot (accessibility tree), browser_find, browser_take_screenshot, browser_console_messages, browser_network_requests, browser_network_request.
- Input: browser_click, browser_type, browser_press_key, browser_hover, browser_drag, browser_drop, browser_select_option, browser_fill_form, browser_file_upload, browser_handle_dialog.
- Scripting: browser_evaluate (page JavaScript), browser_run_code_unsafe (Playwright code), browser_emulate_media.

## Combines with

- agency-research: competitor pages, LinkedIn, Facebook, Reddit, X and Ad Library (memory: social scraping routes).
- browser-act for stealth extraction; chrome-devtools for performance and Lighthouse.

## Proven

- Instagram metrics: pair each counter with its own icon; og:description is a stale snapshot (memory).

## Cannot or untested

- Sites that need a login need the saved session first; Instagram search is mobile-only (see instagram-mobile).

## Log

- 2026-12-13: Card written from the live tool list.
