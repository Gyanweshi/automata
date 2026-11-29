"""Behavioral checks for scripts/stylize.py (image + video stylize effects)."""
from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "stylize.py"


def load():
    spec = importlib.util.spec_from_file_location("stylize", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["stylize"] = mod  # dataclasses need the module registered while it executes
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def sty():
    return load()


@pytest.fixture(scope="module")
def photo():
    """Gradient with a dark disc: has tone range, an edge and colour."""
    h, w = 120, 200
    y, x = np.mgrid[0:h, 0:w]
    img = np.zeros((h, w, 3), np.float32)
    img[..., 0] = x / w
    img[..., 1] = y / h
    img[..., 2] = 0.5
    img[(x - 100) ** 2 + (y - 60) ** 2 < 35 ** 2] = 0.05
    return (img * 255).astype(np.uint8)


def test_every_effect_returns_same_size_uint8(sty, photo):
    for name in sty.EFFECTS:
        out = sty.apply(name, photo, sty.Params(cell=6))
        assert out.shape == photo.shape, name
        assert out.dtype == np.uint8, name


def test_effects_are_deterministic(sty, photo):
    for name in ("halftone", "ascii", "stipple", "riso", "glitch"):
        a = sty.apply(name, photo, sty.Params(cell=6))
        b = sty.apply(name, photo, sty.Params(cell=6))
        assert np.array_equal(a, b), name


def test_tone_survives_dark_disc_darker_than_background(sty, photo):
    """Ink effects on a light-background palette must keep the dark disc dark."""
    for name in ("halftone", "ascii", "symbols", "engrave", "stipple"):
        out = sty.apply(name, photo, sty.Params(cell=6, palette="paper")).astype(float).mean(axis=2)
        disc = out[45:75, 85:115].mean()
        corner = out[5:30, 150:195].mean()
        assert disc < corner, name


def test_dark_background_palette_is_positive(sty, photo):
    out = sty.apply("halftone", photo, sty.Params(cell=6, palette="blue")).astype(float).mean(axis=2)
    assert out[45:75, 85:115].mean() < out[5:30, 150:195].mean()


def test_refuses_to_overwrite(tmp_path, photo):
    src = tmp_path / "in.png"
    Image.fromarray(photo).save(src)
    dst = tmp_path / "out.png"
    dst.write_bytes(b"keep this")
    r = subprocess.run([sys.executable, str(SCRIPT), str(src), "-o", str(dst), "--effect", "dither"],
                       capture_output=True, text=True)
    assert r.returncode == 2
    assert "exists" in r.stderr
    assert dst.read_bytes() == b"keep this"


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg is required for video")
def test_video_round_trip_keeps_frames_and_size(tmp_path):
    src = tmp_path / "in.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=160x96:rate=10:duration=1",
                    "-pix_fmt", "yuv420p", str(src)], check=True)
    dst = tmp_path / "out.mp4"
    r = subprocess.run([sys.executable, str(SCRIPT), str(src), "-o", str(dst), "--effect", "halftone"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames", "-show_entries",
                            "stream=width,height,nb_read_frames", "-of", "csv=p=0", str(dst)],
                           capture_output=True, text=True, check=True).stdout.strip()
    assert probe == "160,96,10"


def test_video_only_effects_refuse_stills(tmp_path, photo):
    src = tmp_path / "in.png"
    Image.fromarray(photo).save(src)
    r = subprocess.run([sys.executable, str(SCRIPT), str(src), "-o", str(tmp_path / "o.png"), "--effect", "trails"],
                       capture_output=True, text=True)
    assert r.returncode == 2
    assert "needs a video" in r.stderr


def test_every_effect_is_in_exactly_one_group(sty):
    grouped = [n for names in sty.GROUPS.values() for n in names]
    assert sorted(grouped) == sorted(sty.EFFECTS)


def test_trails_uses_previous_frame(sty, photo):
    p = sty.Params(decay=0.5)
    first = sty.apply("trails", photo, p)
    black = np.zeros_like(photo)
    second = sty.apply("trails", black, p)
    assert second.mean() > 0 and second.mean() < first.mean()   # echo of frame 1 fading
