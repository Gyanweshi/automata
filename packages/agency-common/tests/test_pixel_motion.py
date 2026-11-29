"""Behavioral checks for the pixel scene adapter and export CLI."""
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[3]
NODE = shutil.which('node')
FRAME_BYTES = 360 * 280 * 4


def render(count=1, fps=25, start=0):
    return subprocess.run([
        NODE, str(ROOT / 'tools/pixel-motion/render.mjs'),
        str(ROOT / 'tools/pixel-motion/scenes/studio.js'),
        str(count), str(fps), str(start),
    ], capture_output=True, check=True).stdout


@pytest.mark.skipif(not NODE, reason='Node.js is required for the pixel rasteriser')
def test_seek_matches_sequential_frame_and_loop_closes():
    frames = render(count=3, fps=1)
    assert len(frames) == 3 * FRAME_BYTES
    assert frames[2 * FRAME_BYTES:] == render(start=2)
    assert frames[:FRAME_BYTES] == render(start=4)
    assert frames[:FRAME_BYTES] != frames[2 * FRAME_BYTES:]
    assert set(frames[3::4]) == {255}


def test_export_refuses_overwrite(tmp_path):
    output = tmp_path / 'existing.png'
    output.write_bytes(b'keep this')
    result = subprocess.run([sys.executable, str(ROOT / 'scripts/pixel-motion.py'),
                             '--output', str(output)], capture_output=True, text=True)
    assert result.returncode == 2
    assert 'exists' in result.stderr
    assert output.read_bytes() == b'keep this'


def test_gif_rejects_inexact_frame_delay(tmp_path):
    result = subprocess.run([sys.executable, str(ROOT / 'scripts/pixel-motion.py'),
                             '--output', str(tmp_path / 'loop.gif'), '--fps', '30'],
                            capture_output=True, text=True)
    assert result.returncode == 2
    assert 'hundredths' in result.stderr
