# Texture overlays (paper, print grain, cloth, dust, creases)

`scripts/texture.py` lays a texture file over finished artwork, so flat design looks printed on a real surface. It
runs locally on images and video and costs nothing. To turn the picture itself into a print look (halftone, riso,
woodcut), use [stylize-effects](stylize-effects.md) instead.

```bash
python scripts/texture.py ART -t TEXTURE -o workspace/<project>/sheet.png --sheet     # compare blend modes
python scripts/texture.py ART -t TEXTURE -o workspace/<project>/art-paper.png         # automatic settings
python scripts/texture.py ART -t TEXTURE -o workspace/<project>/poster.png --art-inches 18 --texture-inches 8 --coin
```

`make texture ARGS='...'` runs the same command.

## When to use it

Use it when the concept is a physical thing: a poster, a printed page, a label, tape, a map, a collage. Check the
brand first. A brand with a clean or monochrome digital system does not get paper grain because it looks nice, and
texture does not replace a picture that acts out the line.

## The four decisions

1. **Texture.** Use a flat, evenly lit scan, at least as wide in pixels as the size it will be shown at.
2. **Blend mode: choose by what should disappear.** `--blend auto` applies this table.

   | Texture | Mode | What disappears |
   |---|---|---|
   | Light paper, white creased sheet | `multiply` | its white |
   | Black paper, dust, scratches | `screen` | its black |
   | Mid-grey grain, cloth, print dots | `overlay`; `soft-light` is gentler, `linear-light` is harsher | its grey |

   Overlay and soft light hardly show on white, cream or black areas. For light artwork use `multiply`, for dark
   artwork use `screen`. `linear-light` shows on both.
3. **Normalise.** The tool does this. It removes the texture's colour, then moves its resting tone to the value the
   mode ignores: 50% grey for the contrast modes, white for `multiply`, black for `screen`. The 50% grey rule is
   only for the contrast modes: a mid-grey layer on `multiply` darkens everything. In GIMP, Photoshop or After
   Effects do the same with Desaturate, then Levels.
4. **Scale.** Grain that is too large looks fake at once. Give the real sizes with `--art-inches` and
   `--texture-inches`. `--coin` writes a second file with a US quarter at real size: compare the grain with it.
   That file is a check, never a deliverable.

## Tuning

- `--strength` (default 0.8) is the layer opacity. `--contrast` is automatic, because most scans are too gentle to
  show. Lower it when the surface looks embossed.
- `--mask` keeps the texture off logos, faces and small type (white = textured, black = untouched).
- `--seamless` is for textures sold as seamless. Without it, the tool evens out the
  scan's lighting and crossfades the edges before it repeats a tile.
- The command prints the change in overall brightness. A few percent darker is normal for `multiply`; a contrast
  mode should stay near 0%.
- Look at a 100% crop and at phone size. Small text must still be easy to read.
- Video: the texture holds still, and the audio is copied.

## Decks and layouts

Texture the background plate only, then set live text on top. The text stays sharp and stays editable in the PPTX.
For type that must look printed, texture the finished flat image instead.

## Where to get textures

Record the source and licence of each texture next to the work file. Do not commit textures to the repo.

- [ambientCG](https://ambientcg.com): CC0 scans, seamless, no credit needed. Start here for client work.
- Your own scans of paper, card, cloth or tape. Do not reuse printed pictures or text that you scan.
- [Texturelabs](https://texturelabs.org), Bracken Design: made for this look. Read their current licence first.
- Library of Congress: old prints and maps. Rights differ by item, so check the item's rights note.

Method source: an Instagram carousel, "How to Texture Like a Pro" (supplied 2026-12-24), tested here with two
ambientCG papers. The mode-specific normalising and the light and dark artwork limits come from that test.
