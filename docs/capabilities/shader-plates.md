---
id: shader-plates
name: Shader plates and procedural parts (GLSL Studies)
kind: script
cost: free
covers: ["script:scripts/shader_loop.py", "dep:glsl-studies"]
deps: ["glsl-studies"]
audited: 2026-12-13
audited_pins: {"glsl-studies": "7ceba53a22c1a285f1c0860cda59af45d3c054f4"}
sources_read: ["upstream README.md", "AGENTS.md", "tools/README.md", "sculpt/README.md", "sculpt/TOOLS.md", "materials/README.md", "volumes/README.md", "interfaces/README.md", "every module header via the index", "scripts/shader_loop.py"]
inventory: custom:glsl-studies
entry: python scripts/shader_loop.py
guide: skills/agency-motion-design/references/shader-plates.md
gate: ["shader_loop\\.py\\s+render(?!.*--(preview|still))"]
summary: Free local GPU shader renders - 546 finished photoreal or stylized scenes and loops, 104 combinable function modules (engraving, knurling, hammered metal, materials, volumetric clouds, fog, light beams, liquid glass), and 348 showcase functions and example scenes (SDF shapes, sky, water, noise, terrain, city) that can be assembled into new scenes.
---

# Shader plates and procedural parts (GLSL Studies)

Pinned MIT library of WebGL2 fragment shaders, installed to the user cache and rendered headless on the GPU
(GTX 1650 Ti here: a 1080p frame in 0.3-3 s). Three layers: finished studies, function modules, showcases.
A request can use one study as is, or combine modules and showcase code in a new host shader.

## Parts

- `source install|check|digest`: downloads only the shader files at the pin (about 17 MB), each checked against its git hash, and builds the index. `--slow`, `--no-loop`, `--set`, `--bands`, `--gpu`, `--fps`, `--crf`, `--time`, `--seconds`, `--size`, `--output` control `render`; `--preview` renders a 480 px one-loop check; `--still` writes one PNG.
- `search WORDS` (`--collection`, `--limit`) finds finished studies; `sheet` (`--cols`, `--render`) makes a contact sheet from upstream previews; `render` draws a study, a showcase, or an assembled file.
- `modules WORDS` (`--kind module|host|showcase`) finds combinable parts and prints each module's API and what it needs; `assemble MODULES --host H` (`--add`, `--define`) writes one fragment with the collection's common layer and every needed module in numeric order.
- Studies, 546 in 34 collections, 4:3 framing, seamless 3 s loops (stretch with `--slow 4` for clouds, fog, smoke and water): terrain (67: deserts, dunes, canyons, valleys, mountains, aerials), volumes (40: clouds, fog, beams, haze), sculpt (28), plants (22), textiles (20), materials (19), minerals (19), animal (18: feathers, scales, shells), ice (16), optics (16: lenses, caustics, prisms), wear (16: rust, patina, grime), ceramics (15), construction (15), food (15), granular (15: sand, powder, soil), liquids (15), metals (15), fibres (11), leaves (11), mechanical (11: gears, springs, bearings, chain), print (11), vfx_realistic (11), deformation (10), electronics (10), foams (10), fungi_marine (10), fur (10), interfaces (10), skin (10), thermal (10: fire, plasma, embers), urban (10), vfx_animated (10), vfx_palette (10), vfx_stylized (10).
- Sculpt modules (shape and surface cuts on any SDF): 00_common (hashes, noise, Voronoi, SDF helpers), 00_fibre, 01_terrace, 02_polish, 03_crater, 04_mudcrack, 05_hammered, 06_scales, 07_knurl, 08_panels, 09_strata, 10_weave, 11_claystrips, 12_facetnoise, 13_chiseledge (needs 12), 14_trimfacet, 15_fracture, 16_damgroove (stroke helpers for paths), 17_weldbead, 18_peellayer (needs 12), 19_gyroidinfill, 20_wrinkle (needs 10), 21_edge_finish (chamfer, fillet), 22_local_scrape, 23_profile_engrave (V, ball or flat cutter along a centreline), 24_outline_stamp (emboss, deboss), 25_stepped_pocket, 26_fitted_inlay (two materials), 27_pinch_crease, 28_scallop_gouge. Units, inputs and checks per tool are in upstream sculpt/TOOLS.md.
- Material modules (surface appearance): 00_common, 00_fibre, 01_feather, 02_brocade (needs 00_fibre), 04_jelly, 05_citrus, 06_thinfilm, 07_endgrain, 08_ferrofluid, 09_frost, 10_opal, 11_honeycomb, 12_kelp, 13_coral, 14_wax, 15_leather, 16_rosette, 17_coiling, 18_dew, 19_damascus, 20_gills.
- Volume modules (participating media with Beer-Lambert shadowing): 00_common, 01_backlit_cumulus, 02_self_shadowed_plume, 03_moving_oculus, 04_valley_inversion, 05_vortex_ring, 06_slatted_window, 07_sweeping_searchlight, 08_dust_devil, 09_underwater_shimmer, 10_eclipse_shadow, 11_crossed_aerosol_beams, 12_chromatic_extinction_cells, 13_auroral_curtain, 14_soot_flame, 15_twilight_limb, 16_laser_sheet_billows, 17_embedded_lantern, 18_mist_against_backdrop, 19_shock_cells, 20_second_scatter_cloud, 21_dust_sheet_echo, 22_two_deck_lidar, 23_range_gated_fog, 24_pulsating_dust_cavity, 25_fluorescent_dye, 26_bioluminescent_wake, 27_diver_colour_chart, 28_off_axis_strobe, 29_cirrus_ice_halo, 30_plate_crystal_sundogs, 31_ice_plate_light_pillar, 32_lunar_corona, 33_aircraft_glory, 34_fogbow_to_rainbow, 35_polarized_skylight, 36_milk_pencil_beam, 37_marble_relief, 38_nebula_pair, 39_zodiacal_dust_disk (needs 01), 40_night_limb_airglow, 41_sparse_fog_sun_shaft.
- Interface modules (liquid, glass and air boundaries with refraction): 00_common, 01_half_filled_tumbler, 02_oil_over_water, 03_entrained_bubbles, 04_fluted_crystal, 05_submerged_lens, 06_inverted_air_bell, 07_dye_cuvette, 08_ripple_dish, 09_pendant_drop, 10_dispersive_prism.
- Hosts and operators (entry points that call modules): tool_studies (sculpt 21-28 gallery, `#define TOOL_STUDY`), curved_finish with cylinder_coating (engraving and chipped enamel on a cylinder), volumes render, components, experiment_common, experiment_render, interfaces render, transport, receiver.vert and receiver.frag (a second camera pass), wind and wind_cable (shared wind), checks geometry, emission, experiments, slab, reflection and tumbler (numeric test fixtures).
- Showcase groups (348 runnable fragments, Shadertoy uniforms, 16:9, straight clock): examples (30 finished scenes: alpine valley, ocean, coastal water, cloudline forest, salt marsh, meadow wind, kelp passage, procedural city, patinated brass, banded agate, pigment chamber, terrain and more), sdf3d (sphere, box, round box, torus, capsule, cylinder, cone, ellipsoid, cut and hollow spheres, gyroid, triangle meshes, SDF atlas), sdf2d (circle, box, polygon, star, heart, bezier, JFA), operators (union, subtract, smooth min, chamfer, stairs, opEngrave, round, onion, extrude, revolve, elongate), noise (value, gradient, simplex, fbm, ridged, eroded, billow, warped, curl, Voronoi), domain (repeat, mirror, polar, fold, twist, bend), shading (GGX PBR, Fresnel, translucency, rim, hemisphere light), atmosphere (sky, sun disk, extinction, lunar light), water (waves, dispersion, caustics, shoreline), volume (phase functions, height and distance fog, delta tracking, brick DDA), foliage (wind, contact, cover), camera (camera matrix, thin lens, ortho), tonemap (AgX, ACES, neutral, Reinhard), color (Oklab, blackbody, palettes), post (AA, vignette, film grain, dither), raymarch (march, normals, soft shadow, AO), intersect (plane, sphere, box, ellipsoid), pattern (checker, grid, hex, truchet), hash, common, debug, splat (Gaussian splats), temporal (reprojection), transfer (spherical harmonics, leaf transmittance), architecture (building profile, facade windows), relativity, world (dive, landscape engine), multipass (13 multi-buffer adaptations).

## Combines with

- Modules plus a host you write: take camera, light and tone mapping from a showcase (`raymarch`, `shading`, `tonemap`, `atmosphere`), the shape from `sdf3d` and `operators`, and the surface from sculpt and material modules; `assemble` resolves the module order.
- A plate behind a subject made elsewhere: composite with image-compositing-repair or ffmpeg; render at the exact edit size.
- Upstream `tools/studies.py` (in the full clone only) has the same `source --library` assembly and a gallery viewer; this tool reproduces the assembly from the cache.
- Before paid generation: a free plate, texture or atmosphere layer for a storyboard frame (agency-storyboard).

## Proven

- 2026-12-13: fog plate 1080x1920, 9 s, 61 s render; valley plate 6 s, 70 s; slowed 12 s loop, 260 s (workspace/shader-plates/).
- 2026-12-13: blind A/B, repo plate beat a hand-written shader; the user named cloud speed as the giveaway, fixed by `--slow`.
- 2026-12-13: `assemble sculpt/23 --add sculpt/operators/cylinder_coating --host sculpt/examples/curved_finish` rendered engraving on a brass cylinder and chipped enamel (workspace/shader-plates/combine/).
- 2026-12-13: showcases/examples/example-alpine-valley rendered photoreal 640x360 in 2 s.

## Cannot or untested

- At the native 3 s loop, clouds, fog, smoke and water move like a time-lapse; use `--slow 4` (a 12 s loop at quarter speed).
- No people, hands, characters or faces: the upstream rules forbid human silhouettes. A frame about a person needs footage, a 3D render or generation.
- Curved engraving is solved for cylinders only; a sphere or other doubly curved surface needs its own surface chart in the host (untested here).
- Upstream hosts are plain specimen viewers; a hero frame needs your own host with lighting and grade.
- Multipass showcases (multipass group) need several buffers; the renderer is single-pass, so they are untested and one is refused.
- Invented scenes only: never a real place, product, logo or landmark.
- Heavy studies at 4K can lose the GPU context; use `--bands`.

## Log

- 2026-12-13: Steel balls in a desert read as CG. The balls were hand-coded and the request needed hands; the modules (sculpt 16/23 engraving, 05 hammered, 02 polish, shading and tonemap showcases) were not used. Map parts first.
- 2026-12-13: Card written from a full read; modules, hosts and showcases added to the tool (they were missing).
