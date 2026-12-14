# Search systems and an incremental implementation

Reviewed 2026-12-14. These are researched options, not installed integrations or
benchmarked retrieval models. The skill works now through an agent and existing
tools; adding a service is a separate implementation task.

## Stage 1: search and curate without a new service

Use source websites/available APIs, visual inspection, ffprobe and a JSON manifest.
Build packs on demand. Keep a small local index of successful source links, licences,
queries and accepted/rejected looks. This works without an embedding model or GPU.

Map the work to existing repo tools:

| Need | Existing capability | Limit |
|---|---|---|
| Public source discovery | Web search, browser-act extraction/session reading | Browser profile rules, login and provider terms still apply |
| Media inspection | ffprobe/FFmpeg; available video-understanding tools | A frame grid is not full temporal review; metadata is not content evidence |
| Sound inspection | Earshot through agency-video-editing | Read the audio workflow before use |
| Common visual treatment | `scripts/stylize.py` | Changes appearance, not subjects or rights |
| Original abstract/background shots | `scripts/shader_loop.py search WORDS` and motion skill | Invented scenes, not real locations/people; renders require the normal parts map |
| Artwork into motion | animate-still and render-upscale-crop | A new production step, with source licence retained |
| Durable research | `agency-note save` and vault search | Drafts versus approved assets remain distinct |

Cards: `docs/capabilities/browser-act.md`, `media-programs.md`, `earshot.md`,
`stylize.md`, `shader-plates.md`, `vault-tools.md`. Search capabilities before
calling an unavailable part; do not claim that a listed upstream project is installed.

## Stage 2: a bounded provider search adapter

Only build if repeated work justifies it. One portable Python entrypoint should
normalize query results into the manifest contract, preserve raw provider evidence,
cache requests according to terms, honor retry/rate headers, deduplicate by provider
ID and original source, and leave unknown rights explicitly unknown.

Read current official docs before implementing:

- [Pexels](https://www.pexels.com/api/documentation/): video search/get and collections;
  collections can be read but not created/modified via API. Do not confuse curated
  photos with curated videos. New-key availability is currently paused on the API
  landing page. Existing keys should be checked without exposing their values.
- [Pixabay](https://pixabay.com/api/docs/): `/api/videos/`, keyword/type/dimension
  filters, response variants, 24-hour cache and no systematic mass downloads.
- [LoC](https://www.loc.gov/apis/json-and-yaml/): public keyless JSON/YAML search and
  item records; rate limits and rights still apply.
- [Internet Archive](https://archive.org/developers/): official metadata/search
  interfaces and automated-access guidance. Query the relevant collection, inspect
  item rights and selected file derivatives; do not mirror the whole archive.
- [The Met](https://metmuseum.github.io/): paginated `/public/collection/v1.1/search`
  plus individual objects; old search tutorials may now fail. Check image presence
  and public-domain flags, not just returned object IDs.
- [Smithsonian](https://www.si.edu/openaccess/faq), [Europeana](https://api.europeana.eu/en)
  and [Rijksmuseum](https://data.rijksmuseum.nl/): institution-specific search/rights;
  keys and data models differ.
- [Openverse](https://docs.openverse.org/api/): images/audio only; follow original
  providers and their licences. Do not advertise a native Openverse video endpoint.
- [Coverr](https://coverr.co/api/docs/videos): plan-aware access, AI flag, attribution
  and selected-download tracking. Resolve conflicts with old docs using current terms.

Website-only sources remain browser tasks. Avoid unofficial scrapers whose licence
or provider authorization is unclear. Downloads should be explicit, bounded and
separate from search; expiry of a media URL should trigger refreshing its item record.

## Stage 3: semantic search over an authorized local collection

Suggested architecture:

`owned/licensed files -> probe -> shots -> several keyframes -> embeddings -> index`

`text/reference -> retrieval -> rights/technical filters -> temporal review -> pack`

Store provenance and temporal ranges in SQLite/JSON; store vectors separately. Use
frame-level matches for localization and group them into shots. A video should not
be represented only by its first frame. Static embeddings are weak evidence for
actions such as opening/closing, causality, or exact movement direction; review the
candidate segment or use an appropriate temporal model.

| Project | Useful part | Adoption decision |
|---|---|---|
| [PySceneDetect](https://github.com/Breakthrough/PySceneDetect) | Shot/transition detection | Useful component; cuts are not semantic scene labels. FFmpeg can provide a simple existing baseline before adding dependencies. |
| [OpenCLIP](https://github.com/mlfoundations/open_clip) | Text/image retrieval embeddings | Useful component; review the selected checkpoint/model licence separately from source-code licence. No curation or rights clearance is provided. |
| [FAISS](https://github.com/facebookresearch/faiss) | Similarity search and clustering | Useful optional vector index. Not an asset database; metadata/rights live elsewhere. Check supported builds on both operating systems before adoption. |
| [Backblaze CLIP Video Scene Search](https://github.com/backblaze-b2-samples/clip-video-scene-search) | MIT example integrating PySceneDetect, OpenCLIP, FAISS, timecodes and thumbnails | Closest verified reusable architecture. Designed around B2 credentials/storage, so not a zero-setup/offline application as shipped. Storage can cost money; no deployment was tested. |
| [Footage-Engine](https://github.com/ANNASBlackHat/Footage-Engine) | Describes provider ingestion, adaptive shots and multimodal localization | Interesting code-reading lead. No licence declaration was found in the reviewed rendered page; do not call it reusable open-source code until the actual licence is established. Not executed. |
| [Immich](https://github.com/immich-app/immich) | Self-hosted photo/video organization | AGPL-3.0 application; useful library-management option. Do not assume it provides editor-ready per-shot timecodes or a stock-source licence ledger. Not deployed. |
| [Marqo](https://github.com/marqo-ai/marqo) | Search service; release notes describe audio/video support | Heavier optional infrastructure. Verify current version, licence, models and supported video semantics before choosing it over a small local index. Not deployed. |

Start with a small representative owned/permitted collection. Retain keyword search
as a baseline. Evaluate known queries against labelled useful segments: retrieval
hit rate, timestamp accuracy, crop suitability, false matches, rejected rights,
duplicate rate, latency and storage. Do not infer production quality from a README.

Use local processing where it fits; never upload client footage to a cloud model
without applicable authorization. Register and pin any adopted dependency through
the repo's dependency workflow, add its capability card and cross-platform tests,
and run the actual service smoke test. Research alone does not install these systems.

## Stage 4: reusable packs and feedback

A saved pack is a recipe plus a provenance manifest and permitted project files,
not a licence to resell a ZIP of stock. Store anchor, visual constraints, sources,
shot roles, selected ranges, treatments and acceptance/rejection feedback. Revalidate
rights when usage changes. A public Viryl-like SaaS introduces provider/API licensing,
redistribution, storage and user-delivery issues beyond this private editing skill.
