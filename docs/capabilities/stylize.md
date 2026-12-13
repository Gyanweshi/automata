---
id: stylize
name: stylize (43 local looks for images and video)
kind: script
cost: free
covers: ["script:scripts/stylize.py"]
audited: 2026-12-13
sources_read: ["scripts/stylize.py --list", "scripts/stylize.py source", "memory: stylize tool"]
inventory: custom:stylize
entry: python scripts/stylize.py
summary: Free local treatments for any image or video - print (halftone, CMYK, riso, engraving, crosshatch, stipple, woodcut, screenprint), glyph (ASCII, symbols), paint (oil, watercolour, pointillism, brush, sketch), graphic (comic, toon, papercut, stained glass, low-poly, mosaic, LEGO, cross-stitch, blueprint, topo), retro (dither, pixel, LED, CRT, VHS, glitch, pixel sort), photo (duotone, film, infrared, thermal, neon, tilt-shift, kaleidoscope) and video-only (trails, slit-scan, datamosh, long exposure).
---

# stylize (43 local looks for images and video)

Use it before paid generation whenever the request is a treatment of an existing picture or clip.

## Parts

- Print: halftone (`--shape` dot, square, diamond, line, cross; `--angle`), cmyk, riso, engrave, crosshatch, stipple, woodcut, screenprint.
- Glyph: ascii (`--chars`, `--font`, `--color`), symbols.
- Paint: oil, watercolor, pointillism, brush, sketch.
- Graphic: comic, toon (`--levels` bands), papercut, stainedglass, lowpoly, mosaic, lego, crossstitch, blueprint, topo.
- Retro: dither (`--mode` bayer or error diffusion), pixel (`--palette`, `--colors`), led, crt, vhs, glitch, pixelsort.
- Photo: duotone, film, infrared, thermal, neon, tiltshift, kaleido.
- Video only: trails (`--decay`), slitscan, flowmosh, longexposure.
- Options: `--effect`, `--effects` with `--sheet` (contact sheet of many looks), `--list`, `--palette`, `--bg`, `--cell`, `--contrast`, `--grain`, `--width`, `--start`, `--duration`, `--crf`, `--force`, `--output`.

## Combines with

- Shader plates, animate-still and raea renders as inputs; GIMP for local fixes after.

## Proven

- 43 looks on stills and clips (memory: stylize tool).

## Cannot or untested

- It changes the look, not the content: no new objects, people or places.

## Log

- 2026-12-13: Card written from the effect list.
