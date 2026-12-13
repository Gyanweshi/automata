---
id: figma
name: Figma MCP
kind: mcp
cost: free
covers: ["mcp:figma", "dep:figma-mcp"]
deps: ["figma-mcp"]
audited: 2026-12-13
sources_read: [".mcp.json entry", "dependencies.toml entry"]
inventory: none
inventory_note: Remote server; it failed to connect during the 2026-12-13 audit, so no tool list exists yet. When it connects, save the tool names and run inventory-set figma FILE, then change this to agent-listed.
entry: mcp__figma__*
summary: Read Figma files from an agent - frames, components, styles, variables and images of a design, for building code or decks that match it.
---

# Figma MCP

A remote server that needs the Figma desktop app or OAuth. On 2026-12-13 it failed to connect
(ECONNREFUSED), so its tool list is not recorded yet.

## Parts

- Not listed yet: when it connects, save its tool names to a file and run `python scripts/capabilities.py inventory-set figma FILE`, then describe each tool here.

## Combines with

- frontend-design and deck work: match layouts, tokens and type to a design.

## Proven

- Nothing recorded.

## Cannot or untested

- Untested: the server did not connect during the audit.

## Log

- 2026-12-13: Card stub; connection failed.
