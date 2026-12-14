# Source routing register

Reviewed 2026-12-14 from the linked primary pages. Recheck exact items and current
terms when sourcing. This is a selective working register, not an exhaustive index
or blanket rights clearance. “Free stock” and “public domain” are different classes.

## Modern footage

| Source | Useful for | Access and rights decision |
|---|---|---|
| [Pexels](https://www.pexels.com/videos/) | Live-action people, lifestyle, city/nature; follow a contributor for matching coverage | [Custom licence](https://www.pexels.com/license/), not CC0. Edits allowed, no required output attribution; stock redistribution and implied endorsement prohibited. [API page](https://www.pexels.com/api/) currently says new keys are paused; website fallback is essential. API presentation rules are separate. |
| [Pixabay](https://pixabay.com/videos/) | Footage, animation, abstract loops | [Content licence](https://pixabay.com/service/license-summary/), not CC0. Keep item evidence, check brands and other rights. [Video API](https://pixabay.com/api/docs/) uses a key, requires 24-hour caching, disallows systematic mass downloads. |
| [Mixkit](https://mixkit.co/free-stock-video/) | Browsable finished footage and stylistic collections | [Two video licences](https://mixkit.co/license/): Free and Restricted. Restricted is personal-use only; reject for client/social advertising. Check the actual download variant. No public API verified in this research. |
| [Coverr](https://coverr.co/) | Lifestyle and designed stock collections; AI/stock distinction | [Current licence](https://coverr.co/license) separates stock, AI, premium, sponsored and API content. API access has tier/attribution/download-tracking rules; do not assume zero-cost production API. The older api.coverr.co guide conflicts with newer terms; use current [docs](https://coverr.co/api/docs/videos). Exclude sponsored results unless separately licensed. |
| [Dareful](https://dareful.com/) | Aerials, nature, landscapes; smaller focused catalogue | Homepage License link points to [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Retain author/source, licence and change notice. Website discovery; no public API verified. |
| [Videezy](https://www.videezy.com/) | Additional footage and motion backgrounds | [Standard licence](https://support.videezy.com/en_us/videezy-standard-license-and-usage-HylDtxsDK) requires attribution for free use. Item licences can differ; exclude Pro, NC or editorial-only assets when incompatible. |
| [Magnific stock](https://www.magnific.com/videos) | Secondary source, especially with an existing subscription | Free and premium are mixed. Mazwai currently redirects here: do not reuse old Mazwai licence assumptions. Check item entitlement and current stock terms. Repo `docs/capabilities/magnific.md` describes stock search/get/download parts; do not spend credits automatically. |

Browser search is a valid first version. Do not fabricate an API for Mixkit, Dareful
or Videezy, or treat a private endpoint as a documented integration.

## Archival film and discovery

| Source | Useful for | Access and rights decision |
|---|---|---|
| [Internet Archive / Prelinger](https://archive.org/details/prelinger) | Industrial/educational films, travelogues, amateur footage, vintage city life | [Reuse guidance](https://archivesupport.zendesk.com/hc/en-us/articles/360004715031-Prelinger-Archive): inspect each item's licence and original provenance. Never assume every Internet Archive or Prelinger item is public domain. Metadata descriptions can have separate rights. [Developer portal](https://archive.org/developers/) covers item metadata and automated access. |
| [Library of Congress National Screening Room](https://www.loc.gov/collections/national-screening-room/) | Historical motion pictures, early cinema, documentary scenes | [Collection rights](https://www.loc.gov/collections/national-screening-room/about-this-collection/rights-and-access/) have exceptions and territorial caveats. Read the item record. [JSON/YAML API](https://www.loc.gov/apis/json-and-yaml/) needs no key and is rate-limited. |
| [NASA Images](https://images.nasa.gov/) and [SVS](https://svs.gsfc.nasa.gov/) | Space, Earth, science footage and visualizations | Follow [NASA media rules](https://www.nasa.gov/nasa-brand-center/images-and-media/). Third-party media, logos, identifiable people and endorsement need attention; not a blanket CC0 library. Record scientific visualization versus camera footage. |
| [Wikimedia Commons](https://commons.wikimedia.org/) | Documentary clips, named places, scientific/natural-history imagery | [Per-file reuse terms](https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia). CC0, public-domain, BY and BY-SA are not interchangeable. File page is the provenance record; verify original source where possible. |
| [Europeana](https://www.europeana.eu/) | European heritage, film, photographs and artwork | [APIs](https://api.europeana.eu/en) offer search/records with a free key. Metadata access does not grant media rights; follow the original institution and rights URI. Some results are metadata-only or restricted. |
| [Arkivism](https://arkivism.com/) | A close discovery analogue: natural-language and visual-neighbour search across archives, including film | Site advertises public-domain/CC0 material. Treat it as a discovery index and verify the originating institution. Account may be needed; no production API was verified. Not verified as open-source software. |

## Artwork, specimens, illustration and 3D

| Source | Useful for | Access and rights decision |
|---|---|---|
| [The Met Open Access](https://www.metmuseum.org/hubs/open-access) | Engravings, sculpture, paintings, pattern, historic objects | CC0-designated open-access images. Check object-level `isPublicDomain` and nonempty image fields. [API](https://metmuseum.github.io/) changed search to `/public/collection/v1.1/search`; old `/v1/search` retired October 2026. |
| [Smithsonian Open Access](https://www.si.edu/openaccess/faq) | Natural history, objects, scientific illustration and some 3D | Only CC0-designated assets get open-access reuse. API key through data.gov; record the original object and image-specific status. |
| [Rijksmuseum](https://data.rijksmuseum.nl/) | Paintings, prints, decorative art, historical design | Current data services include search and linked records. Majority-public-domain is not all-public-domain; check object/image terms. Avoid obsolete Rijksstudio API tutorials. |
| [National Gallery of Art](https://www.nga.gov/artworks/free-images-and-open-access) | High-quality painting/print details for crop and camera moves | [Open-access policy](https://www.nga.gov/terms-and-notices) covers designated public-domain images under CC0. Download from the object page. |
| [Biodiversity Heritage Library](https://www.biodiversitylibrary.org/) | Botanical plates, insects, anatomy, scientific engraving | [Copyright and reuse](https://about.biodiversitylibrary.org/help/copyright-and-reuse/) varies by volume, holding institution and territory. Some in-copyright material is NC-SA; do not label the whole library public domain. |
| [Openverse](https://openverse.org/about) | Cross-provider discovery of illustration, images and sound | Currently searches images/audio, not a native video catalogue. [API](https://docs.openverse.org/api/) supports programmatic discovery. Follow through to the original item; returned licence tags alone are insufficient. |
| [Poly Haven](https://polyhaven.com/license) | HDRIs, materials, models for original rendered shots | Assets are CC0; [live API terms](https://github.com/Poly-Haven/Public-API/blob/master/ToS.md) are separate and include attribution. Requires rendering, not instant stock footage. |
| [ambientCG](https://docs.ambientcg.com/license/) | PBR textures/materials and other assets for rendering | Asset files and material previews are CC0. Keep asset ID and original file provenance. |
| [Blender demo files](https://www.blender.org/download/demo-files/) | Editable example scenes and animation techniques | Each download has its own credit/licence, including BY and BY-SA. Blender's software licence does not determine scene or film rights. Check all bundled media and access requirements. |

The Public Domain Review is a useful curatorial lead, but its rights page was not
retrieved in this research. Verify original institutions rather than assuming the
editorial site text, scans and collection media share one licence. Life of Vids was
not verified against current primary terms; do not promote it from old “free stock” lists.

## Audio only when the edit needs it

[Freesound's FAQ](https://freesound.org/help/faq/) describes multiple CC licences;
filter for the intended use and retain attribution. Download/API authorization is
separate from the recording licence. [Pixabay](https://pixabay.com/service/license-summary/)
also has audio, but the video-search API is not an audio-search API. Free Music
Archive's licence guide was inaccessible in this review; verify each track rather
than assuming commercial synchronization rights. Analyze candidate audio through
the editor's Earshot workflow, not by title alone.

## Revalidation triggers

Recheck terms and access when a source redirects, an API changes, a clip is replaced,
the intended use changes to advertising/redistribution, or evidence is stale. Save
the date and canonical URL. Source discovery does not authorize scraping the entire
catalogue, creating a competing stock service or training a model on the assets.
