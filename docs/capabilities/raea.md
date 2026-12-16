---
id: raea
name: raea (Render Anything Engine)
kind: app
cost: mixed
covers: ["dep:raea"]
deps: ["raea"]
audited: 2026-12-13
audited_pins: {"raea": "0.1.17"}
sources_read: ["raea help (0.1.17, every command line)", "skills/previz-3d/SKILL.md", "memory: raea engine"]
inventory: help:raea help
entry: raea
guide: skills/previz-3d/SKILL.md
gate: ["\\braea\\s+render\\b(?!.*--(frame|review|lite))", "\\braea\\s+make\\s+(motion|splat\\s+train|clothes)\\b"]
paid_commands: ["\\braea\\s+gen\\b(?!\\s+(models|balance|plan))", "\\braea\\s+make\\s+(refs|gen)\\b(?!.*--dry)"]
summary: Local GPU engine driven by React/TypeScript - video, motion graphics, 3D scenes (Bevy), games, previz, audio (local foley and instruments), body motion, clothes, Gaussian splats, Blender and Godot bridges, checks against a brief, and exports to CapCut, Premiere/Resolve XML and layers.
---

# raea (Render Anything Engine)

A TSX composition is rendered on the GPU (about 59 fps on the 1650 Ti). Always give absolute output paths;
the web-release bug is in the memory note. `raea gen` and `make refs`/`make gen` call paid models.

## Parts

- Render and play: `render` (mp4, png, wav, frame dir; `--alpha`, `--layers`, `--aov`, `--10bit`, `--review` six fixed cameras in colour and clay), `play` (a game live), `run` (a TypeScript program on the engine), `bundle`, `app` (TSX desktop apps), `playable` (a game as a playable ad), `export-game`.
- Exports: `export` capcut, layers and FCP7 xml (Premiere, DaVinci Resolve); `scene` export, lint, explain, faults, light, stage, lod.
- Media: `media` probe, still, sheet, audio, loudness, motion, cuts, freezes, proxy, share, trim, concat, ffmpeg; `mezz` (ProRes scrub copies); `cut` (cut takes by spoken line), `words` (transcript), `frame` (face or screen fit of a take), `track` (camera solve for Matchmove), `song` (beat and section map).
- Make (local unless noted): `make` sao (foley), tokensynth (instrument notes), sounds, motion (Kimodo body motion from a line), clothes (GarmentCode garments on SOMA bodies), solid (info, view, export .glb), physics, bake light, wear bake, splat train and setup (Gaussian splats from footage), place (text placement), blockout, framing, lenschart, component; refs and gen and pick and prep and kit (3D kit from references via Tripo and Meshy on fal: paid).
- `gen` image, video, music, sfx, speech, mesh, text, flows, comfy (paid model calls; `gen models` and `gen balance` read only).
- Bridges: `blender` run, shot, open, back (TypeScript against bpy, renders shots, round-trips edits); `godot` run, shot, export, back, types, open; `setup` blender, godot, motion; `setup-audio`.
- Packages: `add`, remove and install npm packages for a project (raea.lock).
- Projects and review: `workspace`, `project`, `init`, `spec`, `goal` (tasks, next), `check` (the brief's goals over frames or an export), `findings`, `notes`, `show` (post stills, video, choices to the raea app), `world` (a frame as data), `context`, `guide` (craft guides), `brand` (brand kit from a website), `fingerprint` (taste axes), `index` and `library` (search media by meaning), `light` (light checks), `bench` (denoisers), `neural` (DLSS-style upscale on a Mac), `traces`, `fix`, `bug`, `doctor`, `hook`, `skill`, `voice` (speech in and out).

## Combines with

- previz-3d skill: greybox keyframes and camera moves before paid video generation.
- Shader plates as textures or backdrops inside a composition (ImagePlane), earshot to judge its sound.
- Blender (MCP or `raea blender`) for modelling; Godot for games.

## Proven

- 2026: previz renders at about 59 fps on the GTX 1650 Ti (memory: raea engine); a real-place flythrough was rendered in real 3D after AI video failed.

## Cannot or untested

- `make motion` text encoder needs about 18 GB RAM on CPU here (no 18 GB GPU); untested on this machine.
- `neural` and `voice` parakeet paths are Mac only.
- `words` transcribes on the machine only on a Mac (parakeet-mlx). On Windows and Linux it uses the farm's
  Whisper on a raea cloud box, so the audio leaves the machine: ask the user first (raea 0.1.17 help).
- Canary builds were deleted upstream; stay on the pin.

## Log

- 2026-12-13: Card written from the full 0.1.17 help.
