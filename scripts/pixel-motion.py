#!/usr/bin/env python3
"""Render trusted Pixel Plays-style scene code to a silent PNG, GIF or MP4."""
from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
WIDTH, HEIGHT = 360, 280


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scene', type=Path, default=ROOT / 'tools/pixel-motion/scenes/studio.js')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--duration', type=float, default=4)
    parser.add_argument('--fps', type=int, default=25)
    parser.add_argument('--scale', type=int, default=3, help='Integer nearest-neighbour enlargement')
    parser.add_argument('--start', type=float, default=0, help='Scene time of first frame, in seconds')
    parser.add_argument('--overwrite', action='store_true')
    args = parser.parse_args()
    suffix = args.output.suffix.lower()
    if suffix not in {'.png', '.gif', '.mp4'}:
        parser.error('--output must end in .png, .gif or .mp4')
    if (not math.isfinite(args.duration) or args.duration <= 0 or
            not math.isfinite(args.start) or args.start < 0 or args.fps < 1 or args.scale < 1):
        parser.error('duration, fps and scale must be positive; start must be finite and non-negative')
    if suffix == '.gif' and 100 % args.fps:
        parser.error('GIF frame delays use hundredths of a second; use fps 10, 20, 25 or 50')
    count = 1 if suffix == '.png' else round(args.duration * args.fps)
    if count < 1:
        parser.error('duration must produce at least one frame')
    manifest = args.output.with_suffix(args.output.suffix + '.json')
    if not args.overwrite and (args.output.exists() or manifest.exists()):
        parser.error('output or its manifest exists; choose another path or pass --overwrite')
    if not args.scene.is_file():
        parser.error(f'scene not found: {args.scene}')
    node = shutil.which('node')
    ffmpeg = shutil.which('ffmpeg')
    if not node:
        parser.error('Node.js is required; follow docs/SETUP.md')
    if suffix != '.png' and not ffmpeg:
        parser.error('FFmpeg is required; run python scripts/deps.py install ffmpeg')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='pixel-motion-') as tmp:
        temp = Path(tmp)
        # Binary file avoids platform-dependent pipe reads and bounds Python memory.
        raw = temp / 'frames.rgba'
        with raw.open('wb') as stream:
            subprocess.run([node, str(ROOT / 'tools/pixel-motion/render.mjs'),
                            str(args.scene.resolve()), str(count), str(args.fps), str(args.start)],
                           stdout=stream, check=True)
        frame_bytes = WIDTH * HEIGHT * 4
        if raw.stat().st_size != count * frame_bytes:
            raise RuntimeError('Renderer returned an unexpected number of bytes')
        size = (WIDTH * args.scale, HEIGHT * args.scale)
        if suffix == '.png':
            frame = Image.frombytes('RGBA', (WIDTH, HEIGHT), raw.read_bytes())
            frame.resize(size, Image.Resampling.NEAREST).save(args.output)
        else:
            command = [ffmpeg, '-hide_banner', '-loglevel', 'error',
                       '-y' if args.overwrite else '-n', '-f', 'rawvideo', '-pixel_format', 'rgba',
                       '-video_size', f'{WIDTH}x{HEIGHT}', '-framerate', str(args.fps), '-i', str(raw)]
            scale = f'scale={size[0]}:{size[1]}:flags=neighbor'
            if suffix == '.gif':
                command += ['-filter_complex', scale + ',split[a][b];[a]palettegen[p];'
                            '[b][p]paletteuse=dither=none', '-loop', '0']
            else:
                command += ['-vf', scale, '-c:v', 'libx264', '-crf', '18',
                            '-pix_fmt', 'yuv420p', '-movflags', '+faststart']
            subprocess.run([*command, '-an', str(args.output)], check=True)
    manifest.write_text(json.dumps({
        'scene': args.scene.as_posix(), 'output': args.output.as_posix(),
        'width': size[0], 'height': size[1], 'fps': args.fps, 'frame_count': count,
        'duration': count / args.fps if suffix != '.png' else 0,
        'start_seconds': args.start, 'time_basis': 'scene_seconds',
        'frame_rule': 'round(duration * fps); frames 0 through count-1',
        'audio': False, 'alpha': False, 'timing': 'silent; not narration-synchronized',
        'engine': 'amirmushichge/pixel-plays',
        'upstream_commit': next(line.removeprefix('Commit: ') for line in
                                (ROOT / 'third_party/pixel-plays/UPSTREAM.txt').read_text(
                                    encoding='utf-8').splitlines() if line.startswith('Commit: ')),
    }, indent=2) + '\n', encoding='utf-8')
    print(f'Rendered {args.output}: {size[0]}x{size[1]}, {count} frame(s)')


if __name__ == '__main__':
    main()
