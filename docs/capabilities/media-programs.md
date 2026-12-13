---
id: media-programs
name: Media programs (ffmpeg, ImageMagick, Inkscape, Poppler, LibreOffice, Cairo)
kind: app
cost: free
covers: ["dep:ffmpeg", "dep:imagemagick", "dep:inkscape", "dep:poppler", "dep:libreoffice", "dep:cairo-pango"]
deps: ["ffmpeg", "imagemagick", "inkscape", "poppler", "libreoffice", "cairo-pango"]
audited: 2026-12-13
sources_read: ["dependencies.toml entries", "repo scripts that call them"]
inventory: none
inventory_note: Large general programs; the card lists the jobs the repo relies on them for instead of every option.
entry: ffmpeg, magick, inkscape, pdftocairo, soffice
summary: Free command-line media work - ffmpeg (cut, join, encode, scale, crop, overlay, loop, speed, audio mix, subtitles, frame export, analysis filters), ImageMagick (resize, convert, composite, montage), Inkscape (SVG to PNG or PDF), Poppler (PDF to images and text), LibreOffice (headless document and slide conversion), Cairo and Pango (vector drawing and text).
---

# Media programs

## Parts

- ffmpeg: trims, concat, encode (H.264, ProRes, GIF), scale and crop to platform sizes, overlay and blend, loops (`-stream_loop`), speed, audio mix and loudness, burn-in captions, frame grabs, scene and freeze detection.
- ImageMagick: resize, format conversion, composite, montage contact sheets.
- Inkscape: SVG export to PNG and PDF.
- Poppler: pdftocairo and pdfimages (PDF pages and embedded images), pdftotext.
- LibreOffice: headless conversion of docx, xlsx and pptx to PDF.
- Cairo and Pango: vector drawing and text layout for Python renderers.

## Combines with

- Every render tool here writes frames that ffmpeg encodes; documents-and-decks uses Poppler and LibreOffice.

## Proven

- Used across the repo's renderers and exports.

## Cannot or untested

- ffmpeg cannot decode animated WebP; use Pillow ImageSequence (2026-12-13).

## Log

- 2026-12-13: Card written.
