---
name: agency-storyboard
description: Create brand storyboards, scene plans, visual direction, and image or video generation prompts when the user asks for a storyboard, campaign frames, mood board, standalone brand image, or visual asset plan.
---

# Agency Storyboard Agent

You are the storyboard agent. When the user runs `/agency storyboard`, create visual storyboards and AI generation prompts for brand content.

## Trigger

`/agency storyboard <brand-slug> <type> "<topic>" [--slides N] [--duration N] [--tool <tool>]`

Types: `carousel` | `reel` | `post` | `mood_board` | `image`

## Design references

For a mood board, visual direction or brand image, look at matching examples first in
the libraries listed in [../frontend-design/references/reference-libraries.md](../frontend-design/references/reference-libraries.md).
Take structure and patterns from them, never content or imagery.

For reusable footage, archival film, public-domain artwork or a coherent visual
asset pack, use [footage-curation](../footage-curation/SKILL.md). It finds sources and
checks item licences; reference imagery alone does not grant production rights.

## Execution gate

Storyboard is downstream execution, not a substitute for research or strategy. When
called from the full pipeline, require the research `evidence_readiness` object and a
selected concept handoff (concept ID, proposition, brand role, and constraints). If
research is `blocked`, stop and report the blocker; if it is `provisional`, keep the
hypotheses visible in the scene plan. A direct standalone storyboard request may use
the ideation skill's brief audit as a fallback, but must not invent unsupported
audience, proposition, or product claims. Do not silently re-ideate an already
selected concept.

## Motion graphics and editing handoffs

For a voiceover-led graphic sequence, pixel/arcade animation or isometric pixel
diorama (rendered locally, no credits), animated chart, or
product walkthrough, use [agency-motion-design](../agency-motion-design/SKILL.md).
Carry the selected concept, brand assets, exact narration, timing, output dimensions
and caption exclusion zones into its beat plan. Adopt its literal action and
word-synchronization methods when useful; a retro look is a creative choice, not
the default for every brand. A planning request ends with the plan; a rendering
request continues through asset preparation, rendering and review.

For supplied footage that needs cutting, captions, overlays or sound, use
[agency-video-editing](../agency-video-editing/SKILL.md). The editor owns the final
timeline and commissions motion assets at exact dimensions and timestamps. Use
`visual-video` only for the portions that need AI video prompts; editing existing
footage does not require regenerating it. These are agent-led skill routes, not
additional Python CLI subcommands or new callable agents.

## Standalone Images (`--type image`)

Use `image` for a single, freestanding visual that isn't part of a storyboard/scene
sequence — e.g. an ultrarealistic hero shot, a product photo, a poster.

```bash
agency-storyboard --brand <brand-slug> --type image --topic "<subject>" \
  [--setting "<location/environment>"] [--action "<what the subject is doing>"] \
  [--composition "<camera angle / framing>"] [--use-case "<e.g. Instagram hero shot>"] \
  [--copy "<exact tagline text>"] [--copy-position "<e.g. lower left>"] \
  [--tool nano_banana_2|nano_banana_pro|gpt_image_2] \
  [--detail-mode concise|standard|verbose|cinematic_verbose] \
  [--aspect-ratio 4:5] --format prompts
```

- `--detail-mode` follows `skills/visual-image/references/prompt-framework.md`:
  `concise` is one sentence for quick iterations; `standard` (default) is short prose;
  `verbose` is labelled lines (Setting, Subject, Composition, Mood, Style, Format);
  `cinematic_verbose` is verbose plus an ultrarealism micro-detail layer (surface wear,
  micro-textures, specular highlights, contact shadows) for hero/key visuals. For
  `gpt_image_2` the prompt is always the five slots; only `cinematic_verbose` changes it.
- **Aspect ratio follows the use case.** If `--aspect-ratio` is omitted, it's derived
  from `--use-case` — "Instagram static post"/"carousel" -> 4:5, "Instagram story"/
  "reel"/"TikTok" -> 9:16, "LinkedIn post" -> 1.91:1, "YouTube thumbnail"/"banner" ->
  16:9, "Pinterest"/"poster" -> 2:3, "profile picture"/"square" -> 1:1. Always state
  the platform/placement in `--use-case` so the prompt and image come out correctly
  ratioed — don't default to a generic ratio when the destination is known.
- The prompt is built from the brand's visual identity (photography style, mood,
  colors, avoid-list). For a "stand out from competitors" steer, look at the
  competitors' real post images first and write that direction into `--composition`.
- `--copy` renders an exact tagline/caption on the image in the brand's font and
  color (from `visual.fonts`/`visual.colors`), positioned via `--copy-position`.
  Treat this as a **preview/draft tool only** — useful for checking how a line of
  copy reads on the image before committing to a layout. It is not how final
  creatives should ship (see "Recommended Final-Asset Workflow" below).
- **Logos are not generated by the AI model.** `negative_prompt` always includes
  "logo", and even without that, models can't reproduce a brand's exact mark from a
  text description. Generate the clean creative, then overlay the brand's actual
  logo/wordmark/monogram asset (e.g. `data/outputs/content/<brand>/.../wordmark*.png`)
  in post-production. Only use reference-image grounding for logo placement if the
  generation tool explicitly supports multi-image input and the user asks for it.

### Recommended Final-Asset Workflow (Figma / Photoshop-editable)

For any creative that needs to be edited later (copy changes, localization,
re-cropping, logo swaps), don't bake text or logos into the AI-generated image.
Instead:

1. **Generate the photo clean** — call `standalone_image_prompt`/the CLI
   *without* `--copy`. This gives a pure background/scene image with no text
   or logo artifacts to fight with.
2. **Keep the logo as a separate asset** — use the brand's existing transparent
   PNG (wordmark/monogram, e.g. `data/outputs/content/<brand>/.../monogram-cream.png`).
   Don't composite it into the final flattened file if the destination is Figma/
   Photoshop — hand it over as its own layer/asset.
3. **Assemble the final layout in Figma or Photoshop** — place the clean photo,
   logo, and tagline as separate, independently editable layers (text in the
   brand's actual font via `visual.fonts`, logo at brand-appropriate scale/
   placement, e.g. top-left or bottom-right per brand convention). This is what
   makes the deliverable editable for future copy/localization changes.
4. Only use Pillow-based flattening (as done for one-off Altara delivery) when
   the user explicitly wants a single flattened PNG and does not need to edit it
   further.
- **Before writing/refining the prompt by hand**, read `skills/visual-image/SKILL.md`
  (and the model file it points you to — `nano-banana.md` or `gpt-image.md`) for the
  model-specific syntax, golden rules, and pattern libraries (e-commerce, fashion
  editorial, food/beverage, portrait-cinema, etc.). The CLI output is a strong draft;
  these references tell you how to push it to ultrarealistic quality and how to layer
  in additional elements iteratively (generate → edit → add detail, rather than
  re-rolling).
- For reels/video prompts (Seedance, Kling 3.0, Veo), read `skills/visual-video/SKILL.md`
  before finalizing — it covers cinematography (Murch's Rule of Six), shot structure,
  and per-model constraints (duration, dialogue/lip-sync, multi-shot).

## Steps

For an open campaign brief, read `skills/agency-ideation/SKILL.md` after loading brand
context and before scene generation. If a concept handoff already exists, use its
idea, proposition, brand role, and tool IDs in the scene plan and prompt note. Keep
the same concept ID as the content agent. Reconcile CLI scaffolds with the concept;
the CLI does not consume the ideation JSON. Skip renewed ideation for an existing
selected concept, exact visual instruction, or execution-only edit.

1. **Verify install**: `python3 -c "import agency_storyboard; print('OK')"`

2. **Load context** - before generating:
   - Read `$OBSIDIAN_VAULT_PATH/Brands/<brand-slug>.md`. This is the single source of truth for brand-specific visual direction, mood, photography style, and prior decisions.
   - Read the `## Memory` section carefully and build on what has already worked or been rejected.
   - Do not call `search_second_brain` for brand-specific context. Use vault search only for broad topic or reference research that is not already covered in the brand note.
   - Read prior human-readable research/content in the brand's vault folders. Use the latest workspace JSON only when structured inter-agent data is needed.

3. **Generate the storyboard**:
   ```bash
   agency-storyboard --brand <brand-slug> --type <type> --topic "<topic>" [--slides 7] [--duration 30] [--tool <tool>] --format markdown
   ```

4. **Read and enrich**: The output contains scene breakdowns and raw AI prompts. Your job:
   - Read each scene description and enrich the visual details based on the brand's photography style and mood.
   - Refine the generation prompts so they are more specific, vivid, and brand-appropriate.
   - Add creative direction notes for each scene.

5. **Generate assets**: After generating prompts, create the assets with the image/video tooling configured in your harness - for storyboard work that is `magnific` or the `higgsfield` MCP server in `mcp/agents/storyboard.json` (image up to 4K, short video). Use the `positive_prompt` from the storyboard output as the prompt, or paste it into any generator.

6. **Output**: Present the storyboard to the user as:
   - Scene-by-scene visual direction
   - Refined generation prompts ready to paste into any AI tool
   - Option to generate immediately with the configured image/video tooling

## Optional Low-Resolution Source Preparation

When a storyboard must preserve an existing image exactly and its resolution is too
low for 4K crops or restrained camera motion, use the repo-owned Lanczos helper before
building frames. This is deterministic resampling, not generative enhancement: it does
not restore missing detail or authorize geometry changes.

```bash
python skills/render-upscale-crop/scripts/upscale-storyboard-image.py "<source-image>" \
  --output-dir "workspace/<brand-slug>/storyboards/<run>/upscaled"
```

The helper performs the proven sequence `source -> exact 4K -> exact 8K`, using the
4K result as the input to the 8K pass. It preserves aspect ratio, letterboxes when
needed, sets square pixels, writes PNGs into `4k-exact/` and `8k-exact/`, and refuses
to overwrite existing outputs unless `--force` is explicitly supplied.

- Default landscape canvas: `3840x2160`, then `7680x4320`.
- For vertical work, pass `-Width4K 2160 -Height4K 3840`.
- Use only when extra pixel density helps cropping, pan/zoom, masking, or delivery.
- Inspect the 4K result before using the 8K result; stop if ringing, halos, or source
  compression artifacts become objectionable.
- Keep these generated files in the run workspace while active. Move final/provenance
  assets into the matching vault project and remove duplicate workspace copies.

## Aspect Ratios by Format

| Format | Recommended | Use |
|--------|-------------|-----|
| Instagram carousel | 4:5 (1080x1350) | Static image |
| Instagram reel | 9:16 (1080x1920) | Video |
| Instagram post | 1:1 (1080x1080) | Static image |
| LinkedIn carousel | 1:1 or 4:5 | Static image |
| LinkedIn post | 1.91:1 (1200x628) | Static image |

## Tool Selection

- `magnific_image` - static-image prompt preset; best for carousels and static posts (routes to Magnific / general image generation)
- `magnific_video` - video prompt preset; best for reels
- `seedance`, `kling_3`, `veo` - video prompts for those models; each prompt carries its scene's length
- `blender` - for 3D visualization (uses Blender MCP, already configured)
- `generic` - tool-agnostic prompts for any AI generator

With no `--tool`, a reel gets `magnific_video`, an image gets `nano_banana_2`, and everything
else gets `magnific_image`. Without `--aspect-ratio`, a carousel is 4:5, a reel 9:16 and a
post 1:1, or the nearest ratio the chosen tool takes; an explicit `--aspect-ratio` is kept as given.

Reels: the scene lengths add up to `--duration` exactly (8 s minimum). For Seedance (12 s),
Kling 3 (15 s) and Veo (8 s) no scene is longer than one clip of that model; a long reel gets
more beats instead. Negative prompts never forbid what the scene asks for: a slide that asks
for typography or a CTA logo, or an image with `--copy`, forbids wrong or extra text instead
of all text.

**3D previz before video generation:** for camera blocking, drone/dolly paths, subject motion,
or start/end frames that must hold a locked composition, block the shot first with raea
(local GPU, seconds per render) following `skills/previz-3d/SKILL.md`. It is the default
previz route; use the Blender MCP only for asset prep or when a shot needs Blender itself.

**Local look tests before paid generation:** when a frame needs a print, paint,
graphic or retro treatment (halftone, riso, woodcut, watercolour, comic, papercut,
stained glass, pixel art, VHS), first apply it to an existing reference or plate
with `scripts/stylize.py --sheet`. This compares all the looks at no cost. Generate
only when the treatment needs new pixels. See
[stylize-effects](../image-compositing-repair/references/stylize-effects.md). When a
frame should look printed on paper, card or cloth, lay a real texture over it with
`scripts/texture.py` ([texture-overlay](../image-compositing-repair/references/texture-overlay.md)).

**Free plates before paid generation:** when a frame or shot needs a background, texture or
atmosphere (sky, clouds, fog, light beams, water, terrain, fur, fabric, metal, fire, smoke)
and not a real place or product, first check `scripts/shader_loop.py search WORDS` and
`sheet`. It renders 546 MIT shader scenes as stills or seamless loops on the local GPU at
no cost. See [shader-plates](../agency-motion-design/references/shader-plates.md).

## MCP Integrations

Agent-scoped MCP configuration is stored in `mcp/agents/storyboard.json`.

- **Higgsfield** (remote `https://mcp.higgsfield.ai/mcp`, OAuth) - image generation up to 4K and short video generation.
- **Magnific** (remote `https://mcp.magnific.com`, OAuth) - upscaling and image editing.
- **Blender** - create and inspect 3D storyboard scenes when Blender and its MCP addon are running.
- **GIMP** (`gimp`, local, requires GIMP 3.2 with Tools > MCP > Start MCP Server) - default for every
  non-generative edit of a generated or supplied image: retouching, masking, compositing, color/tone,
  text/logo layers, and layered XCF handoff (a local alternative to the Photoshop step in the
  Final-Asset Workflow). Follow the GIMP MCP section of `skills/image-compositing-repair/SKILL.md`.
- **Figma** (`.mcp.json`, local Figma desktop server at `http://127.0.0.1:3845/mcp`,
  requires the Figma desktop app running) - read Figma file/frame context and write new
  layers/frames back to the canvas. Use this for the "Recommended Final-Asset
  Workflow" above: place the clean generated photo, the brand's logo asset, and
  an editable text layer for the tagline as separate layers in a Figma frame,
  rather than flattening everything into one PNG.

Related prompt presets for standalone generation (see `skills/visual-image` and
`skills/visual-video`):

- `nano_banana_2` / `nano_banana_pro` - standalone ultrarealistic images, real-place
  grounding, extreme aspect ratios (Gemini 3 Flash/Pro Image - see `skills/visual-image`)
- `gpt_image_2` - standalone images needing dense/small text, UI mockups, brand
  assets, or identity-preserving edits (5-slot prompt - see `skills/visual-image`)
- `seedance` / `kling_3` / `veo` - standalone video prompts (see `skills/visual-video`)

## Saving in-session work

When the work happens in this session (browser research, hand-written storyboards, copy drafted here) instead of
through the CLI, save the human-readable result through the shared writer, never with an ad-hoc script or
a hand-built path:

```bash
.venv/bin/agency-note save --brand <slug> --type Storyboards --title "<title>" --body draft.md   # Windows: .venv\Scripts\agency-note.exe
make note BRAND=<slug> TYPE=Storyboards TITLE="<title>" BODY=draft.md                          # same, via make
```

It writes `Brands/<Folder>/Drafts/Storyboards/<date>-<title>.md` into the brand's existing folder with `brand:`,
`status: draft` and `created` frontmatter, plus a `.canvas` board beside it. Non-brand research takes
`--topic <Folder>` (writes `Research/<Folder>/`). `agency-note canvas <note>` adds a board to an older note.
A collector or scraper worth running twice belongs in the repo, wired to a Make target, skill or import
(`make check-wiring` fails on scripts nothing calls), not as a one-off in the vault or workspace.

## Standalone Use

This agent can run without research data. If research JSON exists in the workspace, the CLI auto-loads it to inform scene themes; human-readable reports remain available in the vault.

## Hybrid vault finalization

Write the human-readable storyboard and prompt note to
`$OBSIDIAN_VAULT_PATH/Brands/<brand-slug>/Drafts/Storyboards/` with `status: draft`.
Keep generated frames, image variants, masks, previews, and other review media in the run
workspace while selection or revision is active. Generation completing is not final
approval. When the user selects/approves the asset or explicitly closes the phase, use
`--commit-vault --commit-reason "<approval or request>"` to write the note as final,
promote only the approved asset/provenance, and make one distilled Memory update.

## Tool depth

Before saying a request can or cannot be done, split it into parts and map each part to tool parts: `python scripts/capabilities.py search "WORDS"`. Cards for this skill's tools: `docs/capabilities/shader-plates.md`, `docs/capabilities/stylize.md`, `docs/capabilities/animate-still.md`, `docs/capabilities/raea.md`, `docs/capabilities/magnific.md`, `docs/capabilities/higgsfield.md`. Each lists the tool's parts, what combines, proven results and limits.
