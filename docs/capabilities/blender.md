---
id: blender
name: Blender and its MCP server
kind: mcp
cost: mixed
covers: ["mcp:blender", "dep:blender-mcp", "dep:blender"]
deps: ["blender-mcp", "blender"]
audited_pins: {"blender-mcp": "2.0.0"}
audited: 2026-12-13
sources_read: ["mcp-smoke tool list (12 tools)", "blender skill", "raea help (blender bridge)"]
inventory: mcp:blender
entry: mcp__blender__*
paid_tools: ["mcp__blender__generate_3d", "mcp__blender__generate_image", "mcp__blender__generate_video", "mcp__blender__generate_gaussian_world"]
summary: Blender driven from an agent - run any bpy Python in a live scene (modelling, materials, lighting, animation, rendering), look at the viewport, search and import free assets; the generate_* tools call paid cloud models.
---

# Blender and its MCP server

Needs Blender open with the MCP add-on (`raea setup blender` installs it). Headless work without the
MCP goes through `raea blender run` (see the raea card).

## Parts

- execute_blender_code: any bpy Python in the open scene; everything Blender can do (modelling, sculpting, geometry nodes, materials, lighting, cameras, animation, Cycles and EEVEE renders).
- get_scene_info, look (a viewport picture to check work), get_addon_status, disable_telemetry, record_trajectory_feedback.
- search_assets, import_asset: asset libraries (free sources such as Poly Haven).
- generate_3d, generate_image, generate_video, generate_gaussian_world: cloud generation (paid; ask first).

## Combines with

- blender and scenario-blender-* skills; raea (`raea blender open/back` round-trips a TSX scene).
- Shader plates rendered as image textures; GIMP for texture paint fixes.

## Proven

- Real 3D render was the right route for a real-place flythrough (memory: no AI for real-place aerials).

## Cannot or untested

- Nothing runs unless Blender is open with the add-on.
- Asset imports depend on the library's licence; check before client use.

## Log

- 2026-12-13: Card written from the live tool list.
