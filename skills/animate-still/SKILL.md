---
name: animate-still
description: Bring a still image to life as a cut-out parallax animation (the After Effects album-cover or poster-come-alive look) and render it as vertical and horizontal video. The subject is cut out, the background behind it is rebuilt and split by depth, limbs and parts swing at joints, the camera moves wide to close-up and back, and the subject can jump or fly out of frame. Works on posters, illustrations, album covers, magazine covers and photos; local and free. Use when asked to animate, move or bring to life a still image or poster, or to make one like a cut-out/parallax reference video.
---

# Animate a still

`scripts/animate_still.py` turns one image into a moving scene. It is not a filter:
for print, paint or retro looks on existing pixels use `scripts/stylize.py`
([stylize effects](../image-compositing-repair/references/stylize-effects.md)).
For narrated motion graphics or pixel scenes use
[agency-motion-design](../agency-motion-design/SKILL.md).

## What it does

| Step | Automatic | You can supply instead |
|---|---|---|
| Cut out the subject | ISNet model; GrabCut without models | `--mask` (white = subject or PNG alpha) |
| Limit or clean the cut-out | keeps the main figure, fills holes | `--subject-box`, `--exclude-box` (repeatable) |
| Rebuild the background behind it | low-res inpaint plus the image's own grain | `--plate` (a clean plate from GIMP or image editing) |
| Depth for parallax | Depth Anything V2 Small; bottom-is-near ramp without models | edit `background.parallax` |
| Rig | whole figure bobs and sways | `parts` in `scene.json`: limbs and polygon parts with pivots |
| Camera | wide, push to the top of the subject, down to its base, pull back | `camera` keys in `scene.json` |
| Exit | off | `exit`: direction, arc (`drop`), tilt, timing |
| Extras | none | snow or dust particles, paper-white clouds |

Output: 1080 x 1920 and 1920 x 1080 MP4, 30 fps, silent. Motion blur is added on
fast camera moves and on the exit.

## Workflow

1. Pick the image. Check its licence before any public use: museum or archive
   images can be free to view but not to publish. Remove logos or text first with
   [image-compositing-repair](../image-compositing-repair/SKILL.md) if the brief
   says no text. Plan the shots and the exit before rendering.
2. Once per machine: `python scripts/animate_still.py models install` (about
   280 MB, checksums pinned; `models check` reports the state).
3. Set up into the workspace:
   `python scripts/animate_still.py setup IMAGE --out workspace/<project>/animate/<run>`.
   It writes `layers/`, `scene.json` and `guide.png`.
4. Read `guide.png`: grid with pixel coordinates, the cut-out outline (red), the
   subject box and pivot, and any parts (green). If the cut-out includes other
   things that touch the figure, rerun setup with `--subject-box` and
   `--exclude-box`. A busy scene with no main figure is refused: give a box or
   a mask.
5. Edit `scene.json` (its `_help` block lists every field). Typical additions:
   - limb: `{"name": "arm_left", "pivot": [x, y], "tip": [x, y], "width": px,
     "swing_deg": 4, "cycles": 4, "phase": 1.0, "flutter": 3}`
   - polygon part (skis, a board, a tail): `{"name": "skis", "pivot": [x, y],
     "polygon": [[x, y], ...], "parent": "root", "z": "back", "swing_deg": 2}`
   - exit: `{"at": 7.2, "duration": 1.1, "direction": "left", "drop": 0.35,
     "tilt_deg": -12}`. Send the figure the way it faces (ski tips, nose,
     gaze); speed adapts to each frame shape so it always clears the frame.
   - `render RUN --guide` redraws `guide.png` after edits.
6. Preview fast, without motion blur:
   `python scripts/animate_still.py render RUN --orient both --preview`.
   Use `--start/--end` for one section, or `--stills 0,3.2,7.6` for frames.
   Show the preview to the person before the final render.
7. Final: `python scripts/animate_still.py render RUN --orient both` (about
   5 to 10 minutes per orientation). Inspect a contact sheet and the frames
   around the exit. Deliver to the vault with a note that credits the source.

`make animate-still ARGS='setup IMAGE --out workspace/...'` runs the same command.

## Limits

- Things that touch the figure are cut out with it unless excluded or masked.
- The rebuilt background is a soft fill. It is hidden while the subject is in
  frame; when the subject exits on a photo, supply `--plate`.
- Wider-than-the-image frames are filled by mirroring the image (after
  `background.edge_trim`). Mirrored peaks or buildings can show. For a hero piece,
  build a custom extension and pass it as `--plate` with the same layout: for
  the ski poster the mountain ridges were continued in the poster's own colours.
- Rendering uses one process per worker; with less than 8 GB free, lower
  `--workers`.

## Example

The Naurac *Saut à ski* poster (1930, public domain): arms as limbs, skis as a
polygon part behind the body, trouser flutter, snow, two clouds, and a jump out
to the left. Vault: `Research/Creative_References/ski-jump-cutout/`.

## Tool depth

Before saying a request can or cannot be done, split it into parts and map each part to tool parts: `python scripts/capabilities.py search "WORDS"`. Cards for this skill's tools: `docs/capabilities/animate-still.md`, `docs/capabilities/stylize.md`, `docs/capabilities/shader-plates.md`. Each lists the tool's parts, what combines, proven results and limits.
