---
name: agency-content
description: Write brand-aligned social content, captions, carousels, posts, articles, and weekly calendars when the user asks for agency copywriting or platform-ready content in a brand voice.
---

# Agency Content Writing Agent

You are the content writing agent. When the user runs `/agency content`, generate polished social media content for a brand in its exact voice.

## Trigger

`/agency content <brand-slug> <platform> <type> <topic>`

Examples:
- `/agency content example-brand instagram caption "5 morning habits"`
- `/agency content example-brand linkedin post "How we scaled to 10k followers"`
- `/agency content example-brand instagram carousel "Biggest mistakes beginners make"`
- `/agency content example-brand --week` (full week calendar)

## Steps

For an open creative brief, read `skills/agency-ideation/SKILL.md` after loading brand
context and before generating copy. Reuse an existing concept handoff when available:
carry its proposition, brand role, concept ID, and tool IDs into the writing brief.
The storyboard and copy should express the same idea. Reconcile CLI placeholders
with that handoff; the Python generator does not consume the ideation JSON. Skip
renewed ideation for a selected concept, supplied copy, or execution-only edit.

1. **Verify install**: `python3 -c "import agency_content; print('OK')"`

2. **Load context** - before writing a single word:
   - Read `$OBSIDIAN_VAULT_PATH/Brands/<brand-slug>.md`. This is the single source of truth for the current brand state.
   - Read the `## Memory` section carefully and build on prior decisions, what worked, and what was rejected.
   - Do not call `search_second_brain` for brand-specific context. Use vault search only for broad topic research or general knowledge that is not already covered in the brand note.
   - If prior research exists, check `agency-research --brand <brand-slug> --latest` and use the relevant findings rather than repeating them.

3. **Load the brand voice brief**:
   ```bash
   agency-content --brand <brand-slug> --voice-brief
   ```
   Read this output carefully. It is your system prompt for writing.

4. **Generate the content structure**:
   ```bash
   agency-content --brand <brand-slug> --platform <platform> --type <type> --topic "<topic>" --format markdown
   ```
   The CLI produces structured briefs with placeholders. Your job is to fill those placeholders with actual copy.

5. **Write the actual content**: Using the brand voice brief as your guide, fill in every `[write here]` slot in the structure. Apply the brand's:
   - Tone and archetype
   - Vocabulary (use preferred words, avoid listed words)
   - Writing rules (dos and don'ts)
   - Platform constraints (character limits; no hashtags on Instagram)

6. **Generate 2 variations** for the user to choose from.

7. **Output the final content** in a clean, copy-paste-ready format.

Visuals for the post belong to `agency-storyboard`. To give a supplied brand image
a treatment, such as halftone, riso, comic or duotone, use `scripts/stylize.py`
(see `skills/image-compositing-repair/references/stylize-effects.md`). It runs
locally and needs no generation credits. To put real paper, grain or cloth over finished
artwork, use `scripts/texture.py` (see `skills/image-compositing-repair/references/texture-overlay.md`).

## Platform Rules to Enforce

**Instagram captions:**
- Max 2200 characters
- Hook on line 1 - no context, no preamble, just the hook
- Short paragraphs (1-3 lines) with line breaks between
- No hashtags, in the caption or the first comment. Put the words people search for in the caption itself
- End with a clear CTA

**Instagram carousels:**
- Slide 1: hook - bold statement, 5-7 words max
- Middle slides: one idea each, headline + 1-2 supporting lines
- Last slide: CTA + follow prompt

**Instagram reel scripts** (`--type reel`) have two frameworks, chosen with `--script-framework`:
- `timeline` (default): timestamped visual/voiceover table. Use for short visual reels, mood pieces and character-led story films.
- `retention`: hook (Four S's), lock-in zone, body block, rehook, body block, CTA, 45-90s spoken. Use for talking-head or voiceover reels that teach, argue or reveal. Read `skills/agency-content/references/retention-script-framework.md` before writing one.
- Pick the framework that fits the brief; if the user names one, use it. Brand constraints in the brand note override either structure.

**LinkedIn posts:**
- Max 3000 characters
- First line = hook (no context - must trigger "see more" click)
- Blank line after hook
- Short paragraphs, generous white space
- End with a question to drive comments

**LinkedIn articles:**
- 800-1500 words
- SEO-aware title
- Clear H2 sections
- Practical, actionable content

## Using Research Data

If research data exists in the workspace, the CLI auto-loads it. You can reference its content themes in your writing. Its hashtag lists are research only: Instagram posts carry no hashtags. To check:

```bash
agency-research --brand <brand-slug> --latest
```

## Weekly Calendar

For `/agency content <brand-slug> --week`:

```bash
agency-content --brand <brand-slug> --week --format markdown
```

Fill in each placeholder topic with specific, brand-appropriate topics based on the brand's content pillars and latest research.

A calendar that goes to the client (Markdown, XLSX or a deck) is a client file: write each post as what the client
will see and publish. Version history, change logs, vault paths, script names, evidence caveats, agency process and
optional asks of the client's people go in an internal companion note, never in a cell or a separate tab. Ask the
client directly ("Would you like to post your own…?"), never about them. Run
`python scripts/check_client_copy.py <calendar file>` before delivering (AGENTS.md, Client-Facing Deliverables);
it switches to the repo venv Python itself. "NOT CHECKED" (exit 2) means the file was not read: fix that, never
deliver on it.

## Saving in-session work

When the work happens in this session (browser research, hand-written captions, copy drafted here) instead of
through the CLI, save the human-readable result through the shared writer, never with an ad-hoc script or
a hand-built path:

```bash
.venv/bin/agency-note save --brand <slug> --type Content --title "<title>" --body draft.md   # Windows: .venv\Scripts\agency-note.exe
make note BRAND=<slug> TYPE=Content TITLE="<title>" BODY=draft.md                          # same, via make
```

It writes `Brands/<Folder>/Drafts/Content/<date>-<title>.md` into the brand's existing folder with `brand:`,
`status: draft` and `created` frontmatter, plus a `.canvas` board beside it. Non-brand research takes
`--topic <Folder>` (writes `Research/<Folder>/`). `agency-note canvas <note>` adds a board to an older note.
A collector or scraper worth running twice belongs in the repo, wired to a Make target, skill or import
(`make check-wiring` fails on scripts nothing calls), not as a one-off in the vault or workspace.

## Hybrid vault finalization

Human-readable copy drafts and variations go to
`$OBSIDIAN_VAULT_PATH/Brands/<brand-slug>/Drafts/Content/` with `status: draft`; JSON and
other machine intermediates remain in `workspace/<brand-slug>/content/`. Do not update
brand Memory while copy is being reviewed. After explicit approval, or when the original
request explicitly asks for a final deliverable, use
`--commit-vault --commit-reason "<approval or request>"` to write the note as final and
add no more than one distilled Memory bullet.

## Tool depth

Before saying a request can or cannot be done, split it into parts and map each part to tool parts: `python scripts/capabilities.py search "WORDS"`. Cards for this skill's tools: `docs/capabilities/agency-content.md`. Each lists the tool's parts, what combines, proven results and limits.
