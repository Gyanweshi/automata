---
id: magnific
name: Magnific MCP (Freepik)
kind: mcp
cost: paid
covers: ["mcp:magnific", "dep:magnific-mcp"]
deps: ["magnific-mcp"]
audited: 2026-12-13
audited_pins: {}
sources_read: ["MCP tool list in a Claude Code session (324 tools)", "server instructions", "magnific:* skill catalog", "memory: Magnific via MCP only, no credits without asking"]
inventory: agent-listed
entry: mcp__magnific__*
paid_tools: ["mcp__magnific__images_*", "mcp__magnific__video_*", "mcp__magnific__audio_*", "mcp__magnific__models3d_*", "mcp__magnific__mockups_generate", "mcp__magnific__stock_download", "mcp__magnific__stock_to_creation", "mcp__magnific__flows_run", "mcp__magnific__spaces_run", "mcp__magnific__scene3d_capture", "mcp__magnific__scene3d_generate_actor_motion", "mcp__magnific__design_auto_*", "mcp__magnific__brand_kit_validation_*", "mcp__magnific__creations_deliver"]
summary: Paid cloud generation and editing - images (generate, upscale, relight, expand, restyle, retouch, segment, depth, PBR maps, SVG), video (generate, modify, extend, relight, upscale, VFX, lip-sync, color), audio (TTS, voice clone, music, SFX), 3D models (generate, rig, retexture, animate), 3D scenes with actors and cameras, Spaces workflows, editable designs, brand kits and licensed stock.
---

# Magnific MCP (Freepik)

Authenticate with /mcp; never Zen or Selenium. Every generation spends credits: the user said no credits
without asking. Call `magnific_start` first for plan, free uses left and rules.

## Parts

- Start and account: magnific_start, `account_*` (balance, profile, defaults), agent_models_list, retouch_models_list, rewards_redeem, notifications, naming_conventions, feed_view_options, feedback_report, guides_list and `guides_*`.
- Images (`images_*`): generate, variations, reimagine, restyle, relight, retouch, skin_enhancer, expand, change_camera, character_sheet, upscale (modes and presets lists), depth_map, pbr_maps, segment, remove_background, replace_background, crop, resize, split_grid, compare, generate_svg, to_svg, animate_svg, models list, show and settings; image_metadata.
- Video (`video_*`): generate, plan, keyframes, extend, modify (models list), relight, color_grade, color_transfer, hdr, upscale, zoom, speed, camera_angle, motion_shake, vfx and vfx_list, illusion_generate and illusion_cast, speak (lip-sync), music, soundfx, audio_mix, audio_isolate, extract_audio, extract_frames, view_frames, depth_map, segment, remove_background, cut, magic_cut, split_shots, concatenate, analyze, metadata, luts_list, finalize_draft, and move (create, edit, render, retry, inspect, source, get, list, show).
- Audio (`audio_*`): generate, tts and tts_direction, voice_clone, voice_change, voices list and show, music_generate, sfx_generate, isolate, clean_speech, timing_get.
- 3D (`models3d_*`): generate, text_generate, complete, rig, animate, motion_generate, retexture, multicolor, relief, remesh, resize, segment, uv_unwrap, convert, models list.
- 3D scenes (`scene3d_*`): create, create_scene, objects, cameras, shots, keyframes, object keyframes and clips, actor motion and choreography, actor appearance, library object search, sample_trajectory, settings, state, capture (render).
- Workflows: `spaces_*` (boards of nodes, pages, connections, templates, runs, sharing), `flows_*` (saved flows: run, wait, share), `simulate_*` (cost, flows, spaces dry runs).
- Design: `designs_*` (editable posters, posts, carousels, decks: blocks, fonts, check, export, resize, import), `design_auto_*` (auto layers, auto resize), `mockups_*`.
- Brand: `brand_kit_*` (kits from sites, documents, social profiles; rules, fonts, templates, validation).
- Library and files: `creations_*` and creation_status (upload, search, read, lineage, cost, deliver, comments, tags, wait), `folders_*`, `projects_*` and project_report, `library_*`, `tags_*`, `comments_*`, `trash_*`, `rooms_*`, `plugin_*`.
- Stock (`stock_*`): search, get, show, download, to_creation (licensed Freepik photos, vectors, icons, videos).

## Combines with

- People, hands, characters and real products in a frame: images_generate, character_sheet and video_generate make them (paid); the free cards supply settings, materials and atmosphere around them.
- Plan with free tools first (shader plates, stylize, raea previz, animate-still), then spend on the one part they cannot do.
- magnific:* skills (scene3d, spaces, designs, brand-kit, character-pipeline and more) for the workflows.

## Proven

- A real-place aerial through video_modify hallucinated a landmark and the wrong tower; a real 3D render replaced it.
- Seedream light preferred over Nano Banana for photoreal (memory: photoreal lighting).

## Cannot or untested

- Real places come out wrong in video modify; use a real 3D render for real aerials.
- Any spend needs the user's yes first.

## Log

- 2026-12-13: Card written from the session tool list; tool families described, not each call tried.
