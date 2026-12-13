---
id: pixel-motion
name: pixel-motion (Pixel Plays scene renderer)
kind: script
cost: free
covers: ["script:scripts/pixel-motion.py", "script:tools/pixel-motion/render.mjs", "dep:pixel-plays"]
deps: ["pixel-plays"]
audited_pins: {"pixel-plays": "0c2a70f6809478772ac0b3976496a5147e60a43e"}
audited: 2026-12-13
sources_read: ["scripts/pixel-motion.py --help", "tools/pixel-motion/render.mjs", "tools/pixel-motion/scenes/studio.js", "skills/agency-motion-design/SKILL.md"]
inventory: python:scripts/pixel-motion.py
entry: python scripts/pixel-motion.py
summary: Free local pixel-art motion - isometric pixel dioramas and arcade scenes written as JavaScript scene code, rendered by the MIT Pixel Plays rasteriser to PNG, looping GIF or MP4.
---

# pixel-motion (Pixel Plays scene renderer)

Trusted local scene code only; node:vm is not a sandbox.

## Parts

- `--scene` JS scene file (example: tools/pixel-motion/scenes/studio.js), `--output` .png, .gif or .mp4, `--duration`, `--fps`, `--scale` (integer nearest-neighbour), `--start` (scene time of the first frame), `--overwrite`.
- render.mjs: headless adapter around the unchanged Pixel Plays engine.

## Combines with

- agency-motion-design for pixel or arcade scenes; stylize pixel or dither for photo-to-pixel treatments.

## Proven

- Studio scene exports to PNG, GIF and MP4 (engine pin check in dependencies.toml).

## Cannot or untested

- Scenes are written by hand in code; there is no image-to-pixel-scene conversion here (use stylize pixel).

## Log

- 2026-12-13: Card written from the script.
