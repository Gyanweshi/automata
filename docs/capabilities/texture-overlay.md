---
id: texture-overlay
name: Texture overlay (paper, grain, cloth over artwork)
kind: script
cost: free
covers: ["script:scripts/texture.py"]
audited: 2026-12-24
sources_read: ["scripts/texture.py source", "trial run on a flat poster with ambientCG Paper001 and Paper005"]
inventory: python:scripts/texture.py
entry: python scripts/texture.py
guide: skills/image-compositing-repair/references/texture-overlay.md
summary: Free local overlay of a supplied texture (paper, print grain, cloth, dust, creases) on an image or video, so flat design looks printed on a real surface - picks the blend mode, neutralises the texture and scales it to real-world size.
---

# Texture overlay (paper, grain, cloth over artwork)

Use it when finished flat artwork should look like a physical printed thing. The texture file is supplied.

## Parts

- `--texture` the scan, `--output`, `--blend` auto, multiply, screen, overlay, soft-light, hard-light, linear-light.
- `--strength` (layer opacity), `--contrast` (automatic by default, lifts gentle scans).
- Scale: `--tile` in pixels, or `--art-inches` with `--texture-inches`; `--coin` writes a scale check with a real-size quarter.
- `--seamless` for textures that already repeat; other textures get their lighting evened out and an edge crossfade when tiled.
- `--mask` protects logos, faces and small type. `--sheet` compares the blend modes on the real artwork.
- Images keep transparency, colour profile and dpi. Video keeps its audio (`--crf`). `--force` replaces an output.

## Combines with

- stylize for the print look first (halftone, riso), then paper on top.
- Deck backgrounds: texture the plate, keep live text above it. GIMP for layered hand finishing.

## Proven

- 2026-12-24: flat 1080x1350 poster with two ambientCG CC0 papers: about 1 s per still; overlay changed overall brightness by 0.0%, multiply by -4.2%.
- 2026-12-24: 2 s, 48-frame 1080x1350 clip in 6 s.

## Cannot or untested

- It has no textures of its own and does not download any; check the licence of each one.
- Overlay and soft-light hardly show on white, cream or black areas; use multiply, screen or linear-light there.
- Flat surface only: no perspective, folds that bend the artwork, or lighting. The texture holds still in video.
- Output is 8-bit RGB; CMYK artwork is converted, so do print separations afterwards.

## Log

- 2026-12-24: First trial at contrast 1 barely showed (0.7% average change) because paper scans are gentle; contrast is now automatic.
- 2026-12-24: An unevenly lit scan repeated as light and dark bands; the tool now levels the light before tiling.
