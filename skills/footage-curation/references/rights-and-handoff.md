# Rights review and editor handoff

## Classify the actual permission

Do not call all free assets “copyright-free.” Use the exact designation:

| Class | Working decision |
|---|---|
| Public domain / CC0 | Verify the original item, territory when relevant and any third-party rights. Record the basis, not just the label. |
| CC BY | Preserve author, title/source, exact licence/version/link and a change notice. Check placement of credits against the deliverable. |
| CC BY-SA | Attribution plus share-alike obligations may affect adaptations. Resolve compatibility with the intended edit/delivery; do not silently call it unrestricted or noncommercial. |
| CC BY-NC | Exclude from commercial/client advertising unless separate permission covers it. |
| CC BY-ND | Do not assume an edited or synchronized adaptation can be distributed under ND. Resolve permission or choose another asset. |
| Custom free stock | Read the current provider and item terms: commercial use, credit, redistribution, sensitive use, releases and API conditions. |
| Editorial only / unknown | Do not put into an ad-ready pack. Keep as reference or pending clarification, with the reason. |

Primary references: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/),
[Commons reuse](https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia),
and each provider's terms in [sources.md](sources.md). Recheck current licence text
for the exact asset and use; this workflow records evidence, not a legal guarantee.

A museum's open metadata does not make every associated image free. An archive
upload's title saying “public domain” is weaker evidence than the originating
institution's item rights record. US public-domain status is not automatically
worldwide clearance. If evidence is missing, mark pending and use an alternative.

Check visible trademarks/artworks, people, property and endorsement implications
where relevant. Record model/property-release evidence as known, unknown or not
applicable; do not infer a release from “commercial” search filters. Muting source
audio can remove that audio from the edit, but does not clear visual rights.

Separate these permissions:

- Using a clip inside a finished video.
- Storing a permitted local project copy.
- Sharing raw clips with a client or another editor.
- Publishing a downloadable pack or competing stock catalogue.
- Using the provider API, displaying previews, and creating a searchable index.
- Training/evaluating a model versus ordinary retrieval/inference.

One does not imply all the others. Coverr, for example, has explicit AI and
competing-service restrictions. Do not bulk embed provider collections merely
because the embedding model is open source. Index owned/authorized material under
applicable provider terms, and distinguish model training from inference.

## Evidence before selection

For each selected asset retain the item page, creator, original institution/source,
licence name/version/URL, access date, relevant short evidence excerpt or snapshot,
required credit and constraints. Do not copy entire provider descriptions into a
commercial catalogue. Keep a local checksum for downloaded files so later changes
can be detected. Re-downloads or materially different uses trigger rechecking.

Use separate status fields:

- `rights_status`: `pending`, `compatible_for_stated_use`, `incompatible`.
- `review_status`: `metadata_only`, `thumbnail_reviewed`, `segment_reviewed`, `full_reviewed`.
- `selection_status`: `candidate`, `shortlisted`, `selected`, `rejected`.

“Compatible” means the recorded evidence supports the stated use, not guaranteed
clearance for every future use. Selection does not promote vault assets to final.

## Manifest contract

Write `manifest.json` into the run workspace. No provider keys, cookies or signed
credentials belong in it. Keep `source_in`/`source_out` null until measured; distinguish
source time from output timeline time. Do not fill illustrative entries as real finds.

```json
{
  "schema_version": 1,
  "pack_id": "coastal-memory",
  "status": "draft",
  "brief": {
    "use": "client social advertisement",
    "territories": ["worldwide"],
    "aspect_ratio": "9:16",
    "duration_seconds": 20,
    "visual_rule": "warm coastal light, restrained motion, no recognizable people",
    "attribution_allowed": true,
    "budget": "free sources"
  },
  "assets": [],
  "missing_shots": [],
  "queries_tried": []
}
```

Each real entry in `assets` carries:

| Group | Fields |
|---|---|
| Identity | `asset_id`, `provider`, `provider_id`, `title`, `creator`, `source_page`, `original_source_page` |
| Licence | `license_name`, `license_url`, `checked_at`, `evidence_path`, `credit_text`, `constraints`, `rights_status`, `rights_basis`, `release_status` |
| Files | `media_type`, `local_path`, `preview_path`, `sha256`; use null for files not downloaded |
| Technical | `width`, `height`, `fps`, `duration_seconds`, `has_audio`; null until verified |
| Inspection | `review_status`, `reviewed_ranges`, `observed_content`, `source_in`, `source_out` |
| Editorial | `shot_role`, `fit_notes`, `crop_notes`, `treatment_needed`, `selection_status`, `rejection_reason` |

For illustrations, set motion/time fields to null and explicitly request a separate
animation step. Record known AI provenance, source claims and uncertainty in
`observed_content`; appearance alone does not prove AI generation.

## Editor package

Provide a concise pack brief with links, selected asset IDs, usable time ranges,
thumbnail/contact-sheet references, proposed shot roles, crop/treatment notes and
credits. Keep uncleared candidates separate. The editor owns the output timeline,
music sync and final render. Deliver raw files only where their terms allow that
handoff; otherwise give source links and the finished rendered use.

Human-readable pack notes go through `agency-note save`, with a Memory of at most
10 bullets. JSON, licence evidence, previews and media stay in `workspace/` until
approved promotion under AGENTS.md. Do not overwrite existing notes or canonical
brand Memory as a side effect of sourcing.
