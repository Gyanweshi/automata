---
id: blender
name: Blender and its MCP server
kind: mcp
cost: mixed
covers: ["mcp:blender", "dep:blender-mcp", "dep:blender", "dep:blender-skills", "dep:scenario-blender-skills", "script:scripts/blender_skills.py", "script:scripts/blender_app.py"]
deps: ["blender-mcp", "blender", "blender-skills", "scenario-blender-skills"]
audited_pins: {"blender-mcp": "2.0.0", "blender-skills": "164b01d081a3a45920402b527c0dddb4b02a3b14", "scenario-blender-skills": "ba5474f9524b504f77834029e88bc6eac863325d"}
audited: 2026-12-20
sources_read: ["mcp-smoke tool list (12 tools)", "blender skill", "raea help (blender bridge)"]
inventory: mcp:blender
entry: mcp__blender__*
paid_tools: ["mcp__blender__generate_3d", "mcp__blender__generate_image", "mcp__blender__generate_video", "mcp__blender__generate_gaussian_world"]
summary: Blender driven from an agent - run any bpy Python in a live scene (modelling, materials, lighting, animation, rendering), look at the viewport, search and import free assets; the generate_* tools call paid cloud models.
---

# Blender and its MCP server

The MCP tools need Blender open with the MCP add-on (`raea setup blender` installs it). Headless work
needs no open Blender: the blender skill's runner (`pack/blender-core/scripts/run_in_blender.py --list`,
45 tools such as qa_check, camera_frame, turntable, render_batch), the scenario-blender-* scripts
(`bx_audit.py`, `bx_light.py`, run with `blender -b ... -P`), or `raea blender run` (see the raea card).
The skills need Blender 5.2 or later.

## Parts

- execute_blender_code: any bpy Python in the open scene; everything Blender can do (modelling, sculpting, geometry nodes, materials, lighting, cameras, animation, Cycles and EEVEE renders).
- get_scene_info, look (a viewport picture to check work), get_addon_status, disable_telemetry, record_trajectory_feedback.
- scripts/blender_skills.py install, check, digest [el4cteo|scenario]: keeps the blender skill's pack at the pinned EL4CTEO release (deps.py re-runs it after raea's skills) and the 16 scenario-blender-* skills at their pinned commit, each checked against a file digest; check also reports Blender older than 5.2.
- scripts/blender_app.py install, where: Linux installs the pinned LTS tarball (SHA-256 checked, ~/opt, ~/.local/bin link, launcher, previous settings copied); Windows and macOS use winget or Homebrew. `deps.py install-roles` with the 3d role runs it, then raea, then both skill sets (tested from an empty home folder 2026-12-20).
- search_assets, import_asset: asset libraries (free sources such as Poly Haven).
- generate_3d, generate_image, generate_video, generate_gaussian_world: cloud generation (paid; ask first).

## Combines with

- blender and scenario-blender-* skills; raea (`raea blender open/back` round-trips a TSX scene).
- Shader plates rendered as image textures; GIMP for texture paint fixes.

## Proven

- Real 3D render was the right route for a real-place flythrough (memory: no AI for real-place aerials).
- 2026-12-20, Blender 5.2.6 headless, GTX 1650 Ti (OptiX): both skill packs' QA gates caught all four planted defects
  (inside-out part, unapplied scale, 6 mm floating part, coplanar z-fighting) in about 1 s. EL4CTEO `qa_check` is
  stricter (fails a game asset with no UV map). Scenario's `bx_audit.deliverable` reported nothing on the clean render-profile scene.
  A 1080x1350 Cycles hero still at 256 samples took 15-23 s.
- EL4CTEO `turntable` studio rig still overexposes by about two stops under AgX in v2.1.1: set exposure -2.
  Scenario's `bx_light` (three_point, Khronos PBR Neutral) kept the glaze hue, and its `verdict` flagged its own
  black crush.

## Cannot or untested

- The MCP tools (live viewport, look, asset import, generate_*) need Blender open with the add-on; headless runs do not.
- Headless Cycles reports GPU backend NONE until a script picks CUDA/OptiX (render_batch and bx_light.preset_cycles do).
- Scenario has no auto camera fit; EL4CTEO's turntable and camera_frame fit in one call.
- Asset imports depend on the library's licence; check before client use.

## Log

- 2026-12-13: Card written from the live tool list.
