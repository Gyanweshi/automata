---
id: documents-and-decks
name: Documents and decks (PPTX export, DOCX, PDF images, client checks)
kind: node-tool
cost: free
covers: ["script:tools/pdf_utils/html_to_pptx.js", "script:tools/pdf_utils/deck-delete-mode.js", "script:tools/pdf_utils/extract-pdf-images.js", "script:scripts/extract-pdf-images.js", "script:tools/md2docx/md2docx.js", "script:scripts/check_client_copy.py", "script:scripts/check_deck.py"]
audited: 2026-12-13
sources_read: ["html_to_pptx.js header", "md2docx README", "extract-pdf-images.js", "check_client_copy.py and check_deck.py docstrings", "CLAUDE.md HTML to PPTX section"]
inventory: flags:tools/pdf_utils/html_to_pptx.js+tools/md2docx/md2docx.js
entry: node tools/pdf_utils/html_to_pptx.js --input deck.html --output deck.pptx
summary: Turn HTML slide decks into PowerPoint (image slides, or editable native text and shapes), Markdown into Word, and PDFs into page images or their embedded pictures; check client files for internal-note wording and decks for topic-only titles and slide furniture before export.
---

# Documents and decks

## Parts

- html_to_pptx.js: `--input`, `--output`, `--scale` (1.5), `--format` jpeg or png, `--quality`, `--width`, `--height`, `--selector`, `--editable` (native text boxes, shapes, lines; fonts by name), `--links` (clickable links on image slides), in-deck links (`href="#id"`) become jumps to that slide, `--line-spacing relative` and `--nowrap-pad` (with `--editable`, for decks going to Google Slides), `--allow-internal`, `--allow-furniture`; runs both checks first. Chromium flags inside: --allow-file-access-from-files, --disable-gpu, --font-render-hinting.
- check_client_copy.py: version trails, vault paths, approval status, process notes and third-person client names in html, xlsx, pptx, docx, md.
- check_deck.py (`--selector`): topic-only titles, labels above titles, footers, slide numbers, repeated logos.
- md2docx.js: `--input`, `--output` Markdown to Word.
- extract-pdf-images.js (tools/pdf_utils and scripts copies): embedded images at original quality, or page renders, through Poppler.
- deck-delete-mode.js: browser-side slide delete mode for HTML decks.

## Combines with

- frontend-design decks, html-preview screenshots, anthropic pptx and docx skills.

## Proven

- Client decks exported with both checks (see the brand notes in the vault).
- 2026-12-17: Maple marketing plan deck (34 slides), opened in PowerPoint: 26 in-deck links jump to the right slide (editable and image exports); marks like "✓" no longer sit on their text on one-line cells.

## Cannot or untested

- Editable export must be opened in PowerPoint itself to confirm it.
- Editable export: a mark like "✓" before text that wraps onto a second line still overlaps it.
- Checking an editable deck by exporting slide pictures from PowerPoint on a machine without the deck's fonts can show the last words of a wrapped line twice ("anchor the / anchor the forecast"). The text itself is right (PowerPoint's own line breaks are correct); install the fonts before judging the look.

## Log

- 2026-12-13: Card written.
- 2026-12-17: In-deck slide links, Google Slides spacing options, marks before one-line text.
