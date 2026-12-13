# Shader plates: free procedural backgrounds and loops

`scripts/shader_loop.py` renders scenes from GLSL Studies (MIT, `gokayfem/glsl-studies`, pinned in
`dependencies.toml` as `glsl-studies`). GLSL Studies has 546 self-contained WebGL2 shaders. Each draws one
scene from code alone: no image files, no API and no credits. Every study loops seamlessly every 3 seconds.
Rendering runs on the local GPU in headless Chromium and writes a still PNG or an H.264 loop at any size.

Check this route **before** paid generation, stock search or a request for credits whenever a job needs:

- a moving or still background for a post, reel, story or deck cover (sky, clouds, fog, water, light);
- a material or texture backdrop behind a product cut-out (brushed metal, terrazzo, glaze, fabric, stone);
- an atmosphere plate to composite over a still (fog, light beams, smoke, dust, sparks, fire);
- a nature or landscape plate that is not a real, named place (dunes, canyon, valley, glacier, forest);
- game-style VFX loops (magic, energy, explosions) for stylized motion work.

## Steps

1. Install once per machine (about 10 MB, checked against git hashes):
   `python scripts/shader_loop.py source install`
2. Find candidates with plain words. With no words it lists the 34 collections and their search words.
   `python scripts/shader_loop.py search fog light beam`
3. Compare by eye. A sheet takes collection names or study IDs:
   `python scripts/shader_loop.py sheet volumes` or `sheet volumes/23 terrain/03 metals/01`.
   Tiles are upstream previews; `--render` draws them locally instead.
4. Render a fast preview at the delivery aspect, then look at it:
   `python scripts/shader_loop.py render volumes/23 --size 1080x1920 --preview`
5. Render the final into the project workspace:
   `python scripts/shader_loop.py render volumes/23 --size 1080x1920 --seconds 9 --output workspace/<project>/motion/<run>/fog.mp4`
   Use `--still --time 1.2` for a PNG frame, `--set uCamMode=1` for a control named in the shader header.
   For clouds, fog, smoke and water add `--slow 4` (a 12 s loop at quarter speed). At the default 3 s cycle
   they churn like a time-lapse, which viewers read as fake even when the frame looks photoreal.

`make shader-loop ARGS='...'` runs the same commands.

## Checks before you use a plate

- **Framing.** Studies are composed for 4:3. A 9:16 or 1:1 render crops the sides, and some scenes hold a
  prop or object that the crop cuts. Preview at the delivery aspect and pick a study whose subject survives.
- **Motion speed.** Watch the preview at full speed, not only stills. Every study cycles in 3 s; natural
  atmosphere needs `--slow 3` to `--slow 6`. Keep the default for fire, sparks, VFX and mechanical motion.
- **Real places and products.** A plate is an invented scene. Never present it as a real location, landmark,
  product or brand asset. For a real place use real footage or a 3D render of the place.
- **Brand look.** Grade the plate to the brand palette in the edit or with `image-compositing-repair`.
  Put brand marks and type in separate layers, not in the plate.
- **Speed.** On the GTX 1650 Ti a 1080p canyon frame takes about 3 s and a 1080x1920 fog loop of 90 frames
  about 60 s. The tool prints the time per frame after the second frame. If it reports SwiftShader, it is
  on the CPU and is 10 or more times slower. A lost GPU context needs more `--bands` or a smaller `--size`.
- **Licence.** The shaders are MIT. Some helpers come from other MIT authors, listed in the cached
  `credit.md` and `THIRD_PARTY_NOTICES.md`. Rendered frames carry no notice requirement. If you ship the
  shader code itself, include those notices.

## Combining parts

GLSL Studies is three layers, not one gallery. Map a request onto all three before you say it can or cannot
be done (capability card: `docs/capabilities/shader-plates.md`).

1. **Studies** (546): finished scenes, one per file, 4:3 framing, 3 s loops. `search`, `sheet`, `render`.
2. **Function modules** (104, in sculpt, materials, volumes and interfaces): reusable functions with a
   public `*Spec` struct, for example `profileEngrave` (V, ball or flat cutter along a path), `damGroove`
   strokes, knurling, hammered metal, polish, edge finish, scrape, emboss, pocket, inlay, wax, leather,
   damascus, opal, frost, 39 volume effects (clouds, beams, halos, fog) and liquid-glass interfaces.
   They have no `main()`. Find them with `modules WORDS`; combine them with `assemble`, which adds the
   collection's `00_common` and every module the chosen ones call, in numeric order, then your host.
3. **Showcases** (348, from Shader Skills): one function or technique per runnable fragment, Shadertoy
   uniforms, 16:9: SDF shapes (`sdSphere`, `sdCylinder`…), operators (`opEngrave`, `opChamferUnion`…),
   noise, domain warps, sky and sun, water, foliage, camera, shading, tone mapping, and 30 complete
   example scenes (alpine valley, ocean, coastal water, procedural city, meadow wind…). They render
   directly (`render showcases/examples/example-alpine-valley`) and run on a straight clock, not a 3 s loop.
   Multipass showcases read buffers and cannot render here.

```bash
python scripts/shader_loop.py modules engrave cylinder          # modules, hosts, showcases by words
python scripts/shader_loop.py assemble sculpt/23 --add sculpt/operators/cylinder_coating \
    --host sculpt/examples/curved_finish --output workspace/<project>/motion/curved.glsl
python scripts/shader_loop.py render workspace/<project>/motion/curved.glsl --still --set uSpecimen=0
```

The upstream hosts (`sculpt/examples/*`, `volumes/examples/*`, `interfaces/examples/*`) are specimen
viewers with plain light. For a hero frame, write your own host: take the camera, lighting and tone mapping
from a showcase, call the modules for shape and finish, and render it with `render FILE.glsl`.

Limits that matter when you plan:

- Curved engraving is solved for cylinders (`cylinder_coating`). A sphere or other doubly curved surface
  needs its own surface chart; the upstream notes say so.
- No module draws people, hands or characters. The upstream rules forbid human silhouettes.
- Nothing is a real place, product or logo.

## Where it does not fit

Hands, people, characters and real products or places need footage, a 3D render or image generation; the
plates and modules can supply the setting, materials and atmosphere around them.
A test on 2026-12-13 (two steel balls over a desert plate, no hands) read as CG. The balls were hand-coded
instead of built from the sculpt and material modules, and the request needed hands. Map the parts first.

## Where it fits

- Text or a product over a plate: render the plate here, then build the scene in the
  [motion route](../SKILL.md) or the video editor.
- Fog, light or smoke over a still: render a plate, then composite it with
  [image-compositing-repair](../../image-compositing-repair/SKILL.md) (screen or add blend for light and fog).
- A print or retro look on the plate: run [stylize](../../image-compositing-repair/references/stylize-effects.md)
  on the rendered file.
- An exact camera move through a 3D layout: use [previz-3d](../../previz-3d/SKILL.md). Shader cameras are fixed per study.
