---
id: animate-still
name: animate-still (cut-out parallax from one still)
kind: script
cost: free
covers: ["script:scripts/animate_still.py", "dep:animate-still-models"]
deps: ["animate-still-models"]
audited: 2026-12-13
sources_read: ["scripts/animate_still.py docstring and options", "skills/animate-still/SKILL.md"]
inventory: python:scripts/animate_still.py
entry: python scripts/animate_still.py
guide: skills/animate-still/SKILL.md
gate: ["animate_still\\.py\\s+render(?!.*--(preview|quick))"]
summary: Free local poster-come-alive animation from one still - subject cut-out (ISNet), background rebuilt behind it, depth slices (Depth Anything V2) for parallax, limbs or parts rigged at pivots, and camera moves (wide, close-ups, pull back, exit) rendered as vertical and horizontal video.
---

# animate-still (cut-out parallax from one still)

## Parts

- `models` install or check the ONNX models (about 280 MB once).
- `setup` IMAGE: cut out the subject (`--subject-box`, `--exclude-box`, `--mask`, `--plate` for your own clean background), rebuild the background, estimate depth, write scene.json and guide.png (`--max-side`, `--force`).
- `render` RUN: vertical and/or horizontal (`--orient`), `--preview` and `--quick` checks, `--start`, `--end`, `--stills`, `--guide`, `--workers`, `--out`.
- scene.json: depth slices, rigged parts with pivots (limbs, polygon parts), camera targets and moves, optional subject exit.

## Combines with

- Shader plates as a new background (`--plate`), stylize for a treatment, earshot for sound.

## Proven

- Built and merged 2026 (feat/animate-still) with tests.

## Cannot or untested

- One still in: no new views of the subject beyond 2.5D parallax; big turns or walking need video generation.

## Log

- 2026-12-13: Card written from the script.
