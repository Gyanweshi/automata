---
id: audio-apps
name: Audacity and LMMS (local audio apps)
kind: app
cost: free
covers: ["script:scripts/audio_apps.py", "dep:audacity", "dep:lmms"]
deps: ["audacity", "lmms"]
audited_pins: {"audacity": "4.0.2", "lmms": "1.2.2"}
audited: 2026-12-13
sources_read: ["scripts/audio_apps.py", "dependencies.toml entries"]
inventory: none
inventory_note: An installer for two desktop apps (positional app name audacity or lmms); the apps are used by hand or by their own scripting, not through repo commands.
entry: python scripts/audio_apps.py audacity|lmms
summary: Free desktop audio apps installed by the repo - Audacity for recording, cutting, cleaning and mastering sound, LMMS for composing music with synths, samples and a piano roll.
---

# Audacity and LMMS (local audio apps)

## Parts

- audio_apps.py installs or checks audacity and lmms (AppImage on Linux; AUDIO_APPS_DIR sets storage).
- Audacity: record, cut, noise reduction, EQ, compression, loudness normalisation, export.
- LMMS: music composition with synths, samples, beat editor, piano roll, export to WAV.

## Combines with

- earshot to measure and judge the result; raea make sao or tokensynth for local sound making.

## Proven

- Installed through deps.py on Linux.

## Cannot or untested

- No agent control surface; edits are manual or scripted outside the repo.

## Log

- 2026-12-13: Card written.
