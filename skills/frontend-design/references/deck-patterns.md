# Deck patterns from real reference decks

Layout patterns observed in well-made decks on deck.gallery and the Chronicle gallery
(Linear sales deck 2023, McKinsey State of AI 2025, Browserbase AI Native Summit 2025,
Lovable case study), checked 2026-11-11. Use them while choosing slide layouts in
Direction and subtraction. They are options, not a template: pick the ones the argument
needs. Never copy a reference deck's content, imagery or brand into client work.

Full reference list with client-matched picks: vault `Research/Deck_References/`.

## Headlines

- **Headline = the claim, in one short sentence.** "AI use is broad but still mostly in
  pilots", not "AI adoption". Pairs with the house rule that every claim needs a proof
  point on the same slide. The full rules are in SKILL.md, Titles and slide furniture.
- **Claim + one line.** The title states the point; one line under it, in a muted token,
  gives the reason or the proof. Use it on openers and section starts.
- **No kicker, footer or page number.** The reference decks carry a label above the
  headline and a footer with date and deck title; the user has rejected both for our
  decks. Do not copy them (SKILL.md, Titles and slide furniture).

## Evidence slides

- **Stat row.** 3–4 large numbers, one-line label each, separated by hairlines. No icons.
- **Number left, chart right.** Claim and headline figure in a narrow column; the chart
  that proves it fills the rest.
- **Real evidence over icons.** Product screenshots, customer logo walls, real photos.
  An icon is a placeholder for evidence the deck does not have yet.
- **Findings summary.** Six findings in a two-column grid before the close, so a reader
  who skips to the end still gets the argument. Each finding is a claim, like a title.

## Rhythm

- **Breath slide.** One sentence on a full-bleed colour or gradient between dense
  sections. Use 1–3 per deck, never back to back.
- **Series slides.** When the same structure repeats (four roles, five pillars), keep the
  layout identical so the series reads as one idea. No `1/4 … 4/4` counter.
- **Three-column problem slide, once.** Icon + title + 2–3 bullets per column works for
  the problem statement; do not let it become the default layout for every slide.
- **One motif throughout.** A single recurring visual (a gradient, the product UI, an
  isometric object) carries identity better than varied decoration.

## Covers

- Display type or one full-bleed image, almost nothing else. Title, subtitle, date, and
  the client's and Verve's marks (the only slide with logos, with the closing slide).

## Implementing within this skill

All of the above fit the skill contract: stat rows and splits are flex/grid inside
`.slide-content`; the breath slide is a slide-type class with a background token; the
line under a claim uses `--text-base` and a muted colour token. Mark each stat, chart
column and logo wall `editable`. Run `python scripts/check_deck.py <deck>.html` before
delivery (it switches to the repo venv Python itself; see SKILL.md).
