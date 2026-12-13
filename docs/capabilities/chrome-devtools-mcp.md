---
id: chrome-devtools-mcp
name: Chrome DevTools MCP
kind: mcp
cost: free
covers: ["mcp:chrome-devtools", "dep:chrome-devtools-mcp"]
deps: ["chrome-devtools-mcp"]
audited_pins: {"chrome-devtools-mcp": "1.12.0"}
audited: 2026-12-13
sources_read: ["mcp-smoke tool list (32 tools)", "mcp/agents/research.json"]
inventory: mcp:chrome-devtools
entry: mcp__chrome-devtools__*
summary: Chrome driven through DevTools - pages, clicks, forms, uploads, network and console logs, CSS styles, device emulation, performance traces with insights, Lighthouse audits, heap snapshots and screencasts.
---

# Chrome DevTools MCP

## Parts

- Pages: new_page, list_pages, select_page, close_page, navigate_page, resize_page, emulate (device, network, CPU).
- Input: click, hover, drag, fill, fill_form, type_text, press_key, upload_file, handle_dialog, wait_for.
- Reading: take_snapshot, take_screenshot, get_css_styles, evaluate_script, list_console_messages, get_console_message, list_network_requests, get_network_request.
- Performance: performance_start_trace, performance_stop_trace, performance_analyze_insight, lighthouse_audit, take_heapsnapshot.
- Recording: screencast_start, screencast_stop.

## Combines with

- Site audits for research and landing-page work (market-landing, market-seo); html-preview for decks.

## Proven

- Configured for the research agent (mcp/agents/research.json).

## Cannot or untested

- No saved social logins of its own; use playwright-mcp or browser-act for logged-in research.

## Log

- 2026-12-13: Card written from the live tool list.
