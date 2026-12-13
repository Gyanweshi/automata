---
id: gimp
name: GIMP and its MCP server
kind: mcp
cost: free
covers: ["mcp:gimp", "dep:gimp-mcp", "dep:gimp", "script:scripts/install-gimp-mcp.py"]
deps: ["gimp-mcp", "gimp"]
audited_pins: {"gimp-mcp": "7325865385541a01aaf336ebc93b00332297f77f"}
audited: 2026-12-13
sources_read: ["mcp-smoke tool list (79 tools)", "skills/image-compositing-repair/SKILL.md", "memory: GIMP MCP on Linux"]
inventory: mcp:gimp
entry: mcp__gimp__*
summary: Free local image editing through GIMP 3.2 - layers, selections, masks by colour, curves, levels, colour balance, hue, blur, sharpen, denoise, warp, text, gradients, drawing, crop and resize, and batch or social-size exports.
---

# GIMP and its MCP server

GIMP must run with Tools > MCP > Start MCP Server (on Linux the Flatpak plugin needs a manual start;
memory: GIMP MCP on Linux). `scripts/install-gimp-mcp.py` (`--gimp-version`) installs the plugin.

## Parts

- Server: check_server, restart_server, get_gimp_info, call_api (any GIMP PDB procedure: the escape hatch for what no tool wraps).
- Images and state: new_canvas, open_image, list_images, set_active_image, close_image, save_xcf, get_image_metadata, get_image_bitmap, get_state_snapshot, get_context_state, get_histogram, get_pixel_color, undo, redo.
- Layers: create_layer, duplicate_layer, delete_layer, rename_layer, reorder_layer, set_layer_properties (opacity, mode, visibility), list_layers, merge_visible_layers, flatten_image, fill_layer.
- Selections: select_all, select_none, select_rectangle, select_ellipse, select_by_color, invert_selection, modify_selection (grow, shrink, feather, border), get_selection_bounds, fill_selection, crop_to_selection.
- Colour: adjust_curves, auto_levels, adjust_brightness_contrast, adjust_color_balance, adjust_hue_saturation, desaturate, invert_colors, convert_color_mode, set_colors.
- Filters: blur, apply_gaussian_blur, sharpen, denoise, apply_noise, apply_pixelate, apply_vignette, apply_emboss, apply_drop_shadow, warp_region.
- Drawing and text: draw_line, draw_rectangle, draw_ellipse, fill_rectangle, fill_ellipse, gradient_fill, add_text, edit_text, list_fonts.
- Geometry: crop_to_rect, resize_canvas, scale_image, scale_to_fit, rotate_image, flip_image.
- Export: export_image, export_web_optimized, export_social_media_kit, export_icon_sizes, export_sprite_sheet, batch_export, batch_resize.

## Combines with

- image-compositing-repair skill: GIMP for interactive edits, Python/OpenCV/Pillow for scripted ones.
- Shader plates as fog, light or texture layers; stylize for looks.

## Proven

- Composites with soft mattes from hi-res sources and tone-matching (memory: composite realism).

## Cannot or untested

- Snapshot, gradient and contrast quirks on Linux (memory: GIMP MCP on Linux).
- No generative fill; that needs a paid tool.

## Log

- 2026-12-13: Card written from the live tool list.
