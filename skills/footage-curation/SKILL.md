---
name: footage-curation
description: Find and curate coherent footage, archival film, public-domain artwork and motion assets for video edits. Use for B-roll sourcing, visual packs, aesthetic footage searches, reference-to-footage matching and reusable asset libraries, with item-level licence evidence and editor handoffs. Does not render a finished edit or grant rights to redistribute source assets.
---

# Footage curation

Find assets that work together in the user's video, not merely clips sharing a noun.
This is an agent-led workflow using web/browser discovery and existing local media
tools. It has no installed provider aggregator or semantic-search service.

## Establish the pack

Load the existing brief, selected concept, references, supplied media and rejected
directions. For brand work run `make brand-context BRAND=<slug>` and read the brand
note and existing drafts. For other projects inspect their existing workspace and
notes. Do not invent a brand to save research.

Infer from context, or ask only for material gaps: subject, emotion, era/location,
real footage versus illustration/CG, duration, aspect ratio, caption space, intended
use (including ads), distribution territory, attribution tolerance and budget.
Use free sources first; do not silently narrow a worldwide brief to US copyright.

Read [curation.md](references/curation.md) to translate the brief into observable
visual constraints and search queries. Read [sources.md](references/sources.md)
for the relevant source families, and [rights-and-handoff.md](references/rights-and-handoff.md)
before describing any asset as usable. Read [search-systems.md](references/search-systems.md)
only when API automation or searching an owned local library is part of the request.

## Discover, inspect and select

1. Map capabilities with `python scripts/capabilities.py search "stock footage search video archive"`.
   Browser discovery, item/licence inspection, video review and local transforms are
   separate capabilities. Read browser-act before using it; use official APIs when
   available and authorized. Do not invent API access from a website search box.
2. Search the user's existing assets first, then two or three sources suited to the
   look. Start with a bounded shortlist, typically 12–24 candidates for a short pack;
   expand only to fill missing shot roles. Missing keys or a login wall should not
   block other public sources. Respect API terms, cache rules and download limits.
3. Find an anchor whose framing, colour, light and texture fit. Follow its creator,
   collection or shoot to find compatible coverage. Keep original page URLs and IDs;
   an expiring CDN URL alone is not provenance. De-duplicate syndicated stock.
4. Check the exact item and current licence. Keep unresolved or incompatible items
   out of the usable shortlist. Permission to watch, embed or download is not proof
   of permission to edit, advertise with, or redistribute an asset.
5. Inspect candidate images and play candidate video segments. Titles, tags,
   thumbnails and embeddings cannot establish motion, sequence, timing or quality.
   Use an available video-understanding tool for footage, and Earshot if judging
   audio; follow their skills. Record what was actually inspected. If playback is
   unavailable, deliver a clearly labelled provisional shortlist, not verified cuts.
6. Select for coherence and coverage: anchor, establishing view, detail, movement,
   transition and ending as the edit needs them. Reject near-duplicates and visual
   outliers even when attractive individually. State any gap rather than filling it
   with a mismatched or uncleared shot. Do not infer facts such as location or identity
   from appearance alone.
7. Download only the relevant, permitted assets/previews into
   `workspace/<project>/footage/<run>/`. Preserve originals. Inspect media with
   ffprobe; record usable ranges only after playback and metadata verification.
   A download request does not authorize paid credits, subscriptions or bulk mirroring.

## Deliver and connect to production

Return the pack's defining rule, a linked shortlist, fit notes, actual review status,
licence/credit requirements and missing shots. Include a review board/contact sheet
when useful, with asset IDs matching the manifest. Use existing review tools; no new
rendering dependency is necessary merely to list candidates.

Use the manifest contract in [rights-and-handoff.md](references/rights-and-handoff.md).
Keep JSON, downloads, licence evidence and review media in the run workspace. Save
the human-readable curation brief through `agency-note save --topic <topic>` or
`--brand <slug> --type Research`, with a concise Memory section and a canvas. Notes
remain drafts; selected assets are promoted only under the repo's vault policy.

Hand selected assets, ranges, crop notes, credits and unresolved issues to
[agency-video-editing](../agency-video-editing/SKILL.md). For other asset types:

- Licensed artwork that should move: [animate-still](../animate-still/SKILL.md).
- Existing imagery needing a common treatment: [image-compositing-repair](../image-compositing-repair/SKILL.md), including local `stylize.py`.
- Abstract loops, atmosphere and textures: [agency-motion-design](../agency-motion-design/SKILL.md), including local shader plates.
- A new scene plan: [agency-storyboard](../agency-storyboard/SKILL.md).

Read a downstream skill only when executing its part. A request to find footage
does not itself authorize generation, publishing or building a public stock service.
Preserve the user's selected pack during retries; replace only the deficient shots.

## Useful invocations

- “Find a cohesive 20-second vertical pack: warm coastal nostalgia, no identifiable
  people, free for client ads. Include details and transitions, not only wide views.”
- “Use this reference to find compatible footage. Match light, texture and motion;
  don't copy the reference's assets.”
- “Find public-domain botanical illustrations for a cut-out music video and record
  each original institution and rights statement.”
- “Search my existing clips for hands working at a desk; give verified time ranges.”
