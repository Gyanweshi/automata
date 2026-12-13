---
id: earshot
name: earshot (listening tools)
kind: mcp
cost: free
covers: ["mcp:earshot", "dep:earshot", "script:scripts/earshot.py"]
deps: ["earshot"]
audited_pins: {"earshot": "4ac3d2ac2b151e1c23376f9ce7f3047a17050013"}
audited: 2026-12-13
sources_read: ["earshot --help", "mcp-smoke tool list (16 tools)", "server instructions"]
inventory: mcp:earshot
entry: mcp__earshot__* or python scripts/earshot.py
paid_tools: ["mcp__earshot__llm_critique"]
summary: Ears for agents - describe, match, rank and find sounds by words, compare and A/B mixes, judge real versus synthetic, time-align a soundtrack to cuts, critique a launch film's sound, exact loudness meters, and a free bank of code-made sound effects rendered to cue points.
---

# earshot (listening tools)

Local CLAP and AudioSet models; first call loads them in 20-60 s. `llm_critique` uploads audio to Gemini:
only with the user's explicit consent.

## Parts

- Judge: describe, match (calibrated z and verdict), rank (many files against words), find (best moment in a long file), compare (nearest references), ab (before and after), realness (recorded or code-made).
- Film sound: timeline (events, sections, loudness, beats, sync to cuts), sheet (annotated picture), critique (scorecard against professional launch films).
- Meters: measure (LUFS, true peak, noise floor, spectrum; no models), doctor (install check).
- Make sounds: sfx_list and sfx_render (shipped bank, one take aimed at a cue), kit_render (a film's kit.json to takes with measured onset and peak).
- Uploads: llm_critique (Gemini; consent).
- CLI only (`python scripts/earshot.py`): profile (reference profile from your films), forge (make sounds in code and improve them by listening), fit (resynthesise a recording as code), gallery (HTML page of results), sfx, kit, llm, mcp.

## Combines with

- raea and motion renders: time sound to picture with timeline, then ab after each change.
- audio-apps (Audacity, LMMS) for hand edits.

## Proven

- Used to judge sound for motion work in this repo (agency-motion-design skill routing).

## Cannot or untested

- It cannot hear music taste or brand fit; numbers support, not replace, a person's ear.

## Log

- 2026-12-13: Card written from the live tool list and CLI help.
