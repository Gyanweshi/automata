---
id: motiscope
name: motiscope (measure an animation, rebuild it as code)
kind: script
cost: free
covers: ["script:scripts/motiscope.py", "dep:motiscope"]
deps: ["motiscope"]
audited_pins: {"motiscope": "c0ce3ddedfbe59f445b74372a064e908587a648a"}
audited: 2026-12-13
sources_read: ["scripts/motiscope.py", "upstream README at the pinned commit"]
inventory: none
inventory_note: The wrapper forwards to the pinned upstream CLI and prints a one-line usage, not a parseable help; its commands are install, check, home and analyze, and analyze's flags are listed in Parts.
entry: python scripts/motiscope.py analyze VIDEO --out DIR
summary: Free local motion measurement - from a screen recording of an animation it measures timing, easing curves (fitted cubic-bezier), beats, stagger, holds and loop period, and picks keyframes, so the agent can rebuild it as GSAP, CSS, Framer Motion or Lottie code.
---

# motiscope (measure an animation, rebuild it as code)

## Parts

- install, check, home: manage the pinned checkout under .tools/motiscope.
- analyze VIDEO --out DIR: motion-energy curve, ffmpeg signal analysis, per-segment easing, beat and segment boundaries, loop period, stagger hint, curated keyframes, manifest.json and a report. Flags: --preset draft, balanced, detailed or landing; --start, --end, --fps, --frame-budget, --resolution, --format png or jpg, --decompose or --no-decompose, --no-dedup.
- Upstream extras not wrapped here: doctor, config, assets generate (paid image providers with your keys), install (agent skills for recreate and rebuild-site).
- Recreate targets (agent work after analyze): GSAP, CSS, Framer Motion, Lottie, animated SVG.

## Combines with

- agency-motion-design and raea to rebuild a reference motion; earshot to time sound to the same beats.

## Proven

- 2026-12-13: installed here; analyze --preset draft on a 6 s 1080x1920 cloud plate (two repeats of a 3 s seamless loop) ran in about 2 s, gave 12 curated frames, linear easing, low motion (workspace/shader-plates/motiscope-test/).
- Upstream examples: tomato-to-banana and ambient tile loop recreations (README).

## Cannot or untested

- It measures timing; it does not classify what each element is (the agent reads the frames).
- Loop detection missed a true 3 s loop on continuous ambient motion (clouds): is_loop false, confidence 0.41. Trust it on discrete UI or graphic animation, not on drifting textures.

## Log

- 2026-12-13: Card written from the upstream README; installed (it had no machine role, so setup never installed it; now role video) and run once.
