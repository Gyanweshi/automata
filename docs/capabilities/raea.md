---
id: raea
name: raea (Render Anything Engine)
kind: app
cost: mixed
covers: ["dep:raea"]
deps: ["raea"]
audited: 2026-12-20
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
- 2026-12-20, Godot bridge on Linux (GTX 1650 Ti): `raea setup godot` installed Godot 4.6.1 + GodotJS (155 MB; raea's own build URL failed and it fell back to GodotJS's build). A headless `godot run` script ran in under 1 s. `godot export` of skills/previz-3d/templates/greybox-shot.tsx wrote a 17-part project that Godot loads; moving one building 3 m in main.tscn came back from `godot back` as `greybox-shot.tsx:31:9 moved by [3, 0, 0]`. `--movie` recorded 90 frames in about 6 s (a window opens). Kenney's Starter-Kit-3D-Platformer (code MIT, assets CC0, read at the source) converted with the guide's scene-glb.ts: platform 144 tris, character 550 tris with idle/jump/static/walk clips and packed texture; both rendered walking in a raea scene in 4 s.

## Cannot or untested

- `make motion` text encoder needs about 18 GB RAM on CPU here (no 18 GB GPU); untested on this machine.
- `neural` and `voice` parakeet paths are Mac only.
- `words` transcribes on the machine only on a Mac (parakeet-mlx). On Windows and Linux it uses the farm's
  Whisper on a raea cloud box, so the audio leaves the machine: ask the user first (raea 0.1.17 help).
- Canary builds were deleted upstream; stay on the pin.
- `raea godot run` does not type-check in 0.1.17: a misspelled member (`box.positon`) ran and exited 0. Type-check first: `raea godot types DIR` (needs a project.godot), then `tsc` against DIR/typings with scripts that import from "godot" (tsc then reports TS2551). Scripts that import "raea/godot" are not resolved by a plain tsc.
- `raea godot back` on an untouched export reports a 0.1 degree camera turn (rounding): ignore changes that small.
- Godot shaders, particles, GDScript behaviour and physics do not come across to raea (guide); only geometry, PBR materials, skins and clips.
- The repo's paid-action gate stops `raea gen check` (it matches `gen`), although that check is local; check converted .glb files with headless Blender (bx_audit --deliverable --import) or ask before running it.

## Log

- 2026-12-13: Card written from the full 0.1.17 help.
