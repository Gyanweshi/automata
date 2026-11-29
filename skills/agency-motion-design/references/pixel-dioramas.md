# Pixel diorama animation

Use this route to recreate the rendering approach of
[Pixel Plays](https://github.com/amirmushichge/pixel-plays) for new scenes,
pixel videos, GIF loops and stills. Only its MIT `engine.js` and license are
vendored under `third_party/pixel-plays/`; no games, menus or music are included.
The local adapter and studio example live in `tools/pixel-motion/`.

## Visual method

- Draw a small place on white, through a fixed 30-degree orthographic camera.
- Render at 360 x 280, then enlarge by an integer with nearest-neighbour sampling.
- Build objects from `box`, `sphere`, `capsule`, `figure` and optionally `growTree`.
- Keep violet shadows, warm highlights, restrained dither and readable silhouettes.
- Use depth-buffer occlusion and hard cast shadows to connect objects to the ground.
- Give the scene one readable action; keep characters crisp against textured ground.

This is a small software renderer with a fixed camera and canvas, not a general
3D engine. The current exporter produces opaque, silent assets. For vertical or
widescreen delivery, compose the pixel scene into the final canvas without
stretching it. Add captions and sound in the video-editing workflow.

## Author a new scene

Copy `tools/pixel-motion/scenes/studio.js` to
`workspace/<project>/motion/<run>/scene.js`. Keep project-specific work there.
Set `globalThis.PIXEL_SCENE` with:

- `config`: optional `originY`, `shadowX`, `shadowY` camera/shadow settings.
- `groundColor(x, y, ix, iy, i)`: return packed `rgb(r,g,b)` or zero for white
  outside the ground. Use `hash`/`noise` for deterministic texture.
- `bake()`: draw static objects once. The adapter saves their pixels and depth.
- `draw(t)`: draw dynamic objects from absolute scene seconds. The adapter restores
  the baked scene and clears transient shadows before each frame.

The engine's globals are available inside those functions. Scene top-level code
runs before the engine is loaded, so call engine functions only inside callbacks.
Scene files are trusted JavaScript; review external scene code before executing it.
The Node VM isolates names but is not a security boundary.

Useful primitives (inspect `engine.js` for complete signatures):

```js
box(x0, y0, z0, x1, y1, z1, [r, g, b]);
sphere(x, y, z, radius, [r, g, b], 'solid');
castShadow(x, y, z, radius);
figure(x, y, yaw, pose, palette, dynamicAdd);
```

`dynamicAdd` queues character shadows; other objects need explicit `castShadow`.
`growTree` records foliage in `bake()`; call `drawLeaves(t)` in `draw()` to show it.
For a seamless loop, all motion must have the same period. Native wind uses
several frequencies, so freeze it with `drawLeaves(0)` or implement periodic sway.
Do not accumulate physics, rely on wall-clock time, mutate the baked buffers or
use unseeded randomness. Derive positions and poses directly from `t`.

## Export and inspect

From the repo root (use `.venv/bin/python` on Linux or `.venv/Scripts/python.exe`
on Windows in place of `python`):

```text
python scripts/pixel-motion.py --scene workspace/example/motion/run/scene.js --output workspace/example/motion/run/key.png --start 1
python scripts/pixel-motion.py --scene workspace/example/motion/run/scene.js --output workspace/example/motion/run/loop.gif --duration 4 --fps 25 --scale 3
python scripts/pixel-motion.py --scene workspace/example/motion/run/scene.js --output workspace/example/motion/run/clip.mp4 --duration 4 --fps 25 --scale 3
```

Omit `--scene` to render the original studio example. `make pixel-motion ARGS='...'
is the Linux shortcut. PNG exports one frame at `--start`. Animated exports use
`round(duration * fps)` frames, with an exclusive end. GIF requires an exactly
representable centisecond frame delay (for example 20 or 25 fps). The four-second
example is designed to loop; arbitrary scenes and durations are not automatically
made seamless. Use `--overwrite` only for an intended revision.

Each export includes a `.json` manifest with source, canvas, timing and upstream
revision. The renderer uses temporary raw RGBA frames (about 0.4 MB per frame),
so allow disk space for longer sequences. It requires Node.js and Pillow; GIF/MP4
also require FFmpeg. Use the repo setup/dependency commands for missing tools.

Inspect PNGs at the start, key action and end before encoding. Check the decoded
GIF/MP4, including the last-to-first transition for loops. Confirm measured frame
count, size and duration with ffprobe. Seeking to the same time should reproduce
the same image independent of previously rendered frames. Retain the engine's
MIT notice when redistributing its code; generated scenes need their own asset
provenance. No third-party music is supplied.
