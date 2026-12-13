---
id: notebooklm
name: NotebookLM MCP
kind: mcp
cost: free
covers: ["mcp:notebooklm", "dep:notebooklm-mcp"]
deps: ["notebooklm-mcp"]
audited_pins: {"notebooklm-mcp": "4.4.0"}
audited: 2026-12-13
sources_read: ["mcp-smoke tool list (48 tools)", "notebooklm skill"]
inventory: mcp:notebooklm
entry: mcp__notebooklm__*
summary: Google NotebookLM from an agent - notebooks of sources (web, files, vault notes), grounded questions with citations, source guides and summaries, research source discovery, mind maps, study aids, audio overviews and other generated artifacts, notes and sharing.
---

# NotebookLM MCP

Needs a Google login (auth_setup). Answers are grounded in the notebook's sources.

## Parts

- Auth and server: auth_setup, auth_switch, auth_logout, server_health, server_cleanup, session_list, session_close, session_reset.
- Notebooks: notebook_create, notebook_list, notebook_delete, notebook_ask (grounded answers), get_notebook_summary, share_notebook, get_chat_history, delete_chat_history, manage_labels.
- Sources: source_add, source_list, source_read, source_delete, rename_source, get_source_guide, check_source_freshness, research_sources (find new sources), vault_batch (add vault notes).
- Generated content: content_generate (audio overview, video, report and more), content_list, content_download, content_delete, export_artifact, generate_mind_map, generate_study_aid, revise_slide.
- Notes: note_create, note_get, note_list, note_save_chat, note_to_source.
- Library: library_add, library_discover, library_get, library_list, library_remove, library_search, library_select, library_stats, library_update.

## Combines with

- agency-research (`--notebooklm`): research findings into a notebook for grounded synthesis.

## Proven

- Wired into agency-research.

## Cannot or untested

- Google account limits apply; generated audio and video depend on NotebookLM's own quotas.

## Log

- 2026-12-13: Card written from the live tool list.
