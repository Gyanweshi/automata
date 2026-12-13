---
id: agency-storyboard
name: agency-storyboard (storyboard agent CLI)
kind: cli
cost: free
covers: ["cli:agency-storyboard"]
audited: 2026-12-13
sources_read: ["agency-storyboard --help", "skills/agency-storyboard/SKILL.md"]
inventory: cli:agency-storyboard
entry: agency-storyboard --brand SLUG --type TYPE
guide: skills/agency-storyboard/SKILL.md
summary: Brand storyboards and generation prompts - carousels, reels, posts, mood boards and single images, scene by scene with visual direction, copy placement and prompts formatted for a chosen tool (Magnific, Nano Banana, GPT Image 2, Seedance, Kling, Veo, Blender or generic).
---

# agency-storyboard (storyboard agent CLI)

It writes plans and prompts; it does not generate pictures (that is a paid step after the plan).

## Parts

- `--type` carousel, reel, post, mood_board or image; `--topic`, `--slides`, `--duration`, `--aspect-ratio`, `--use-case`, `--setting`, `--action`, `--composition`, `--copy`, `--copy-position`.
- `--tool` magnific_image, magnific_video, blender, generic, nano_banana_2, nano_banana_pro, gpt_image_2, seedance, kling_3 or veo; `--detail-mode` concise, standard, verbose or cinematic_verbose.
- Output: `--format` json, markdown, summary or prompts; `--latest`, `--list`, `--no-markdown`, `--workspace`, `--brands-dir`, `--commit-vault`, `--commit-reason`.

## Combines with

- Free routes before paid generation: shader plates, stylize, animate-still, raea previz.

## Proven

- Brand storyboards and canvas boards in the vault (Drafts folders).

## Cannot or untested

- No image output of its own.

## Log

- 2026-12-13: Card written from the CLI help.
