# Capability cards

Each tool an agent can choose has a card here that says what the tool can really do, part by part. Agents use
the cards to split a request into parts and match each part to a tool before saying yes, no or "it can't".

## Use

```bash
python scripts/capabilities.py search "engraved steel ball in desert sand"   # parts that match a request
make capabilities Q="slow fog loop"                                          # the same through make
```

Hooks add the best matching parts to each prompt in Claude Code and Codex
(scripts/hooks/skill_routing_context.py). Repo agents have the tool `search_capabilities`.

Before a production render, a generation or a paid call, the routing gate asks for a parts map:

```bash
python scripts/hooks/routing_gate.py --session ID --parts "engraving -> shader-plates sculpt 23; hands -> footage (no free part)"
python scripts/hooks/routing_gate.py --session ID --parts "..." --paid-reason "free cards have no hands; the user approved the spend"
```

## Card format

Frontmatter (one `key: value` per line, values in JSON when they are lists or maps):

| Key | Meaning |
| --- | --- |
| id, name, kind, cost | file name; title; script, cli, node-tool, mcp, app or library; free, paid or mixed |
| covers | the tools the card is for: `script:PATH`, `cli:NAME`, `mcp:SERVER`, `dep:ID` |
| deps, audited_pins | dependency ids, and the pin of each when the card was audited |
| audited, sources_read | audit date; what was read in full |
| inventory | how the parts list is made: `python:`, `cli:`, `help:`, `flags:`, `mcp:`, `custom:`, `agent-listed`, or `none` with `inventory_note` |
| gate, paid_commands, paid_tools | shell regexes and MCP tool patterns that need a parts map; paid ones also need a paid reason |

Sections: Parts, Combines with, Proven, Cannot or untested, Log. Each needs at least one `- ` line.

## Rules the check enforces

`python scripts/capabilities.py check` runs in pre-commit and CI:

- every script, package CLI, MCP server and dependency has a card or a reason in scope.json;
- every part in the generated parts list (inventory/ID.txt) is named in its card, or covered by a family
  wildcard such as `scene3d_*` (four letters before the `*`);
- a card is stale when a pin moves, its parts list is older than the pin, or the audit is over a year old;
- index.json is rebuilt (`build`), and every request in eval.json still finds its parts (`eval`).

## Updating

- New tool: write its card, run `refresh ID` (or `inventory-set ID FILE` for a remote MCP server), then `build`.
- Pin moved: read what changed, update the card and audited_pins, `refresh ID`, `build`.
- A result, good or bad: add a line to Log, and to Proven or Cannot. A miss that a card should have caught
  becomes a case in eval.json.
