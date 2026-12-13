---
id: higgsfield
name: Higgsfield MCP
kind: mcp
cost: paid
covers: ["mcp:higgsfield", "dep:higgsfield-mcp"]
deps: ["higgsfield-mcp"]
audited: 2026-12-13
audited_pins: {}
sources_read: ["MCP tool list in a Claude Code session (229 tools)", "server instructions", "higgsfield-* skills", "memory: no credits without asking"]
inventory: agent-listed
entry: mcp__higgsfield__*
paid_tools: ["mcp__higgsfield__generate_*", "mcp__higgsfield__execute_preset", "mcp__higgsfield__upscale_*", "mcp__higgsfield__outpaint_image", "mcp__higgsfield__remove_background", "mcp__higgsfield__reframe", "mcp__higgsfield__motion_control", "mcp__higgsfield__voice_change", "mcp__higgsfield__separate_stems", "mcp__higgsfield__create_voice*", "mcp__higgsfield__gpu_rent*", "mcp__higgsfield__gpu_job_start", "mcp__higgsfield__gpu_generate", "mcp__higgsfield__canvas_run", "mcp__higgsfield__editing_room_render_timeline", "mcp__higgsfield__scene_builder_3d_generate_*", "mcp__higgsfield__ads_studio_generate", "mcp__higgsfield__ai_influencer_generate", "mcp__higgsfield__build_ai_influencer", "mcp__higgsfield__video_analysis_create", "mcp__higgsfield__download_sound_effect"]
summary: Paid cloud generation - images, video, audio and 3D (generate_*), presets and Marketing Studio, ads studio, AI influencers and Soul character training, canvas boards, editing room timelines, 3D scene builder, GPU rental, upscaling, outpainting, reframing, voices, websites and TikTok or Meta ads publishing.
---

# Higgsfield MCP

OAuth via /mcp. Every generation spends credits: ask the user first. Follow the server's routing
(get_preset_instructions before workflows, model 'auto' unless named, jobs_wait to poll).

## Parts

- Generate (`generate_*`): generate_image, generate_image_batch, generate_video, generate_video_batch, generate_audio, generate_audio_batch, generate_3d; estimate_image_cost, estimate_video_cost, estimate_audio_cost; jobs_wait, job_display, show_generations, show_generation_by_ids, show_result, register_result, show_medias.
- Models and presets: models_explore, get_presets, get_preset_instructions, execute_preset, resolve_explainer_preset, get_more_tools, apps_search, apps_describe, apps_invoke, animation_actions, motion_control, show_marketing_studio_v2, show_marketing_studio_generations, get_drama_ads_config.
- Edits: upscale_image, upscale_video, outpaint_image, remove_background, reframe, voice_change, separate_stems, virality_predictor, video_analysis_create, video_analysis_jobs, video_analysis_status.
- Characters: soul_train_wizard, show_characters, `ai_influencer_*` (options, presets, settings, prepare, generate), build_ai_influencer, `elements_*` (reference elements), show_reference_elements.
- Audio and voices: create_voice, create_voice_from_confirmed_audio, list_voices, search_sound_effects, preview_sound_effect, download_sound_effect.
- Ads: `ads_studio_*` (brands, products, avatars, story presets, recipes, stages, quote, generate, runs), `meta_ads_*` (connect, read, write, tools).
- Boards and edits: `canvas_*` and open_canvas (node boards, run), `editing_room_*`, open_editing_room, prepare_editing_room, inspect_editing_room, export_editing_room (timelines, cuts, trims, render).
- 3D: `scene_builder_3d_*` (projects, assets, angles, video, run and query Python, glb and blend exports).
- GPU: `gpu_*` (explore, list GPUs, models, LoRAs, private models, import LoRA, quote, start, status, cancel jobs, rent, rental exec, logs, generate, stop, show computer).
- Media and projects: media_upload, media_upload_widget, media_confirm, media_import_url, find_assets_by_id, create_project, get_project, update_project, delete_project, archive_project, unarchive_project, list_projects, list_project_assets, attach_project_asset, copy_project_asset, move_project_asset, remove_project_asset, resolve_project_assets, update_project_assets, set_project_assets_review_status, get_project_asset_prompt, get_project_asset_source, get_project_sharing, update_project_sharing, share_project, publish_project, unpublish_project, get_project_publication, update_project_publication, save_project_publication_preview, confirm_project_publication_review, cancel_project_publication_review, folders (create_folder, get_folder, list_folders, move_folder, rename_folder, delete_folder, search_folders).
- Websites and games: create_website, deploy_website, publish_website, rename_website, list_websites, list_website_categories, `website_*` (db, repo access, secrets, status), publish_playable_game, get_playable_game_publication, sandbox_exec.
- Social: `tiktok_*` (accounts, connect, reconnect, music trending and tune, prepare publish, publish status), start_social_account_verification, check_social_account_verification, get_social_account_verification, open_musical_greeting_cards.
- Contests: join_hustle_contest, enroll_hustle_account, disable_hustle_account, get_hustle_submissions, show_hustle_contest, show_hustle_contest_entry, participate_in_contest, show_arena_submissions.
- Account: balance, transactions, show_plans_and_credits, show_usage_limits, request_group_limit_increase, cancel_trial_auto_renewal, renew_trial_auto_renewal, get_preferences, update_preferences, list_workspaces, select_workspace, `workspace_*` (credits, members, member pause, usage), sync_agents.

## Combines with

- People, hands, characters and products in a frame: generate_image and generate_video make them, Soul training keeps a face consistent (paid).
- higgsfield-* skills (generate, brandkit, product photoshoot, soul id, explainer, websites, thumbnails).
- Free planning first: storyboard, raea previz, shader plates, stylize.

## Proven

- Used for past brand image and video work (see brand notes); credits now need the user's yes.

## Cannot or untested

- Real places and real products drift; check fidelity element by element.
- Spend without the user's yes is not allowed.

## Log

- 2026-12-13: Card written from the session tool list.
