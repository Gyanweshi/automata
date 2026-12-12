# Stylize effects (images and video)

Stylize changes how pixels look. To make a still image move (cut-out subject,
depth parallax, rigged limbs, camera moves, an exit out of frame), use
[animate-still](../../animate-still/SKILL.md) instead, or after a stylize pass.

`scripts/stylize.py` applies 43 looks to any image or video: print, glyph, paint,
graphic, retro, photo and video-only time effects. It is
deterministic and local: Pillow, OpenCV, NumPy and SciPy from the repo `.venv`, and
FFmpeg for video. It costs no credits.

```bash
python scripts/stylize.py --list                                    # effects + palettes
python scripts/stylize.py IN -o workspace/<project>/sheet.png --sheet   # every effect on one sheet
python scripts/stylize.py IN -o OUT --effect ascii --palette blue
python scripts/stylize.py clip.mp4 -o OUT.mp4 --effect halftone --start 3 --duration 5
```

`make stylize ARGS='...'` runs the same command. On Windows, use
`.venv\Scripts\python.exe scripts\stylize.py`.

## Workflow

1. Write outputs to `workspace/<project>/`. The tool refuses to overwrite an
   existing output without `--force`.
2. Run `--sheet` first to compare all the effects on the real source. Each sheet
   tile is rendered at 1920 px wide, so the tile shows the look at 1080p.
3. Render the selected effect at the delivery size (`--width`). Then inspect a
   100% crop: glyphs, dots and lines must read at the delivery scale.
4. For video, render 3 to 5 seconds first (`--start/--duration`). Check one frame
   and the playback before you render the full clip.

## Effects

There are 43 effects in seven groups. `--sheet --effects <group>` renders one group;
`--sheet` alone renders every effect that works on a still image.

### print

| Effect | What it does |
|---|---|
| `halftone` | AM dot screen via Hard Mix (the Photoshop pattern method). --shape dot/square/diamond/line/cross, --angle |
| `cmyk` | Four-colour process print: C/M/Y/K screens at 15/75/0/45 degrees on paper |
| `riso` | Two-ink risograph: shadows in ink A, mids/colour in ink B, misregistration and mottle |
| `engrave` | Banknote engraving: line screen whose lines bend and thicken with tone |
| `crosshatch` | Pen crosshatching: line layers switch on as tone darkens |
| `stipple` | Blue-noise stippling: random-looking dots with even spacing |
| `woodcut` | Woodcut / linocut: black block with white gouges that follow the forms |
| `screenprint` | Warhol-style 2x2 screenprint panels in four bold colourways |

### glyph

| Effect | What it does |
|---|---|
| `ascii` | Shape-matched ASCII: characters chosen by shape and tone, shaded. --color for source colours |
| `symbols` | Shape-matched geometric symbols (dots, squares, diamonds, bars, slashes) |

### paint

| Effect | What it does |
|---|---|
| `oil` | Oil painting: Kuwahara brush patches with paint relief and canvas weave |
| `watercolor` | Watercolour: transparent washes, bleeding, edge pooling, granulation, paper |
| `pointillism` | Seurat-style pointillism: jittered dots of saturated colour on canvas |
| `brush` | Impressionist strokes that follow the image's edge directions |
| `sketch` | Pencil sketch via colour-dodge of the blurred negative |

### graphic

| Effect | What it does |
|---|---|
| `comic` | Pop-art comic: flat colours, Ben-Day dots in mid-tones, black ink outlines |
| `toon` | Cel shading: banded light, punchy colour, outlines. --levels = bands |
| `papercut` | Layered cut paper with cast shadows. --levels = layers, --colors = sheets |
| `stainedglass` | Stained glass: detail-adaptive cells, glowing glass, lead lines |
| `lowpoly` | Low-poly facets: Delaunay triangles on the image's corners |
| `mosaic` | Tile mosaic with bevelled tesserae and grout |
| `lego` | LEGO bricks in the classic colour palette, with studs |
| `crossstitch` | Cross-stitch embroidery on aida cloth. --levels = thread colours |
| `blueprint` | Blueprint: white line drawing on blue drafting grid |
| `topo` | Topographic map: contour lines of brightness with tinted elevations |

### retro

| Effect | What it does |
|---|---|
| `dither` | 1-bit / palette dither. --mode bayer2/bayer4/bayer8/floyd/atkinson |
| `pixel` | Pixel art: block downsample + palette (adaptive, --palette gameboy/pico8 or --colors) |
| `led` | LED / dot-matrix board: glowing round cells in the source colours |
| `crt` | CRT monitor: scanlines, RGB aperture mask, bloom, vignette |
| `vhs` | VHS tape: smeared chroma, ringing, noise, tracking band, head-switching |
| `glitch` | Digital glitch: RGB split and torn slices (changes every video frame) |
| `pixelsort` | Pixel sorting: mid-tone runs sorted by brightness. --angle 90 for vertical |

### photo

| Effect | What it does |
|---|---|
| `duotone` | Gradient map through the palette stops, with grain |
| `film` | Film emulation: faded S-curve, teal/orange split, halation, moving grain |
| `infrared` | Infrared (Aerochrome-like): foliage turns red/pink |
| `thermal` | Thermal camera false colour (ironbow), brightness as heat |
| `neon` | Neon: glowing edges in the image's own hues on black |
| `tiltshift` | Tilt-shift miniature: focus band, graded blur, toy saturation |
| `kaleido` | Kaleidoscope mirror. --levels = segments; rotates over video |

### video

| Effect | What it does |
|---|---|
| `trails` | VIDEO: motion echo trails. --decay 0..1, --mode light for light painting |
| `slitscan` | VIDEO: slit-scan time warp, each row from a different moment. --levels = frames |
| `flowmosh` | VIDEO: datamosh look, old pixels dragged by optical flow. --levels = keyframe gap |
| `longexposure` | VIDEO: long exposure, running average of all frames |

`--levels` sets the bands, layers, thread colours, segments or frames, depending on the effect.
`--cell` sets the size of the dot, character, tile, cell or stroke. `--decay` sets how long trails last.

## Palettes and colour

`--palette` gives the colours from dark to light, and it also gives the background
end. Run `--list` to see all the palettes. Ink effects (`ascii`, `symbols`,
`engrave`, `crosshatch`, `stipple`, `halftone`) use these rules:

- With a light background, the ink is dark where the image is dark.
- With a dark background, for example `blue`, `terminal` or `amber`, the ink is
  light where the image is light. The result is a positive, not a negative.

`--colors '#hex,#hex'` sets a custom palette. `--bg light|dark` swaps the background end.

## Tuning

- `--cell` is the dot, character or line size in output pixels. The default scales
  with the frame area, relative to 1920x1080.
- `--contrast` (default 0.6) is local contrast before the effect. Increase it when
  a busy image turns to mush. Set it to 0 for flat graphics.
- `--grain` (default 0.03) is paper grain and specks. Set it to 0 for clean digital output.

## Video behaviour

- Tone levels are measured on the first frame and then used for all frames.
- The adaptive palette for `pixel` is measured on the first frame and then used for all frames.
- The grain is a fixed pattern. Because of these three rules, the image does not flicker.
- `glitch`, `vhs`, `film` grain and `kaleido` rotation change from frame to frame on purpose.
- The video-only group (`trails`, `slitscan`, `flowmosh`, `longexposure`) uses earlier frames and refuses still images.
- Stained glass cells and low-poly points are fixed on the first frame, so the pattern stays still while the colours follow the video.
- The audio is copied.
- A `.gif` output gets a 128-colour palette.
- Approximate speed at 720x1280: 0.2 to 0.3 s per frame for halftone and ASCII.
- `dither --mode floyd|atkinson` processes pixels in a loop. Use it for stills or
  short clips. For long video, use the Bayer modes.

## Not covered

These need a node-based texture or material tool, not a filter on a photo:
procedural textures, seamless material maps (PBR: albedo, normal, roughness) and
noise-based patterns. One tool of this kind is TextureLab
(github.com/njbrown/texturelab, open source, a node graph similar to Substance
Designer). It is not installed in this repo.
