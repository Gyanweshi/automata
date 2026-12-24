"""Behavioral checks for scripts/texture.py (texture overlays)."""
from __future__ import annotations

import importlib.util
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "texture.py"
_spec = importlib.util.spec_from_file_location("texture_overlay", SCRIPT)
tex = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tex)


def grain(level, size=(80, 100), spread=0.05):
    rng = np.random.default_rng(1)
    return np.clip(rng.normal(level, spread, size), 0, 1).astype(np.float32)


@pytest.fixture
def files(tmp_path):
    art = np.full((90, 160, 3), (200, 90, 40), np.uint8)
    Image.fromarray(art).save(tmp_path / "art.png")
    Image.fromarray((grain(0.45) * 255).astype(np.uint8)).save(tmp_path / "tex.png")
    return tmp_path


@pytest.mark.parametrize("mode,neutral", [("multiply", 1.0), ("screen", 0.0), ("overlay", 0.5), ("soft-light", 0.5),
                                          ("hard-light", 0.5), ("linear-light", 0.5)])
def test_neutral_tone_leaves_artwork_unchanged(mode, neutral):
    base = np.linspace(0, 1, 50, dtype=np.float32)
    assert np.allclose(tex.blend(base, np.full_like(base, neutral), mode), base, atol=1e-5)


@pytest.mark.parametrize("level,mode", [(0.9, "multiply"), (0.1, "screen"), (0.5, "overlay")])
def test_auto_blend_follows_the_texture_tone(level, mode):
    assert tex.pick_blend(grain(level), np.full((10, 10), 0.5))[0] == mode


def test_auto_blend_avoids_contrast_modes_on_white_and_black_art():
    assert tex.pick_blend(grain(0.5), np.ones((10, 10)))[0] == "multiply"
    assert tex.pick_blend(grain(0.5), np.zeros((10, 10)))[0] == "screen"


def test_normalising_an_off_grey_texture_stops_the_brightness_shift():
    art = np.full((80, 100, 3), 128, np.uint8)
    dark = grain(0.3)
    raw = tex.composite(art, dark, "overlay", 1.0).mean() - 128
    fixed = tex.composite(art, tex.normalise(dark, "overlay"), "overlay", 1.0).mean() - 128
    assert raw < -40
    assert abs(fixed) < 3


def test_faint_scans_are_lifted_and_strong_ones_left_alone():
    assert tex.auto_contrast(grain(0.5, spread=0.02), "overlay") > 2
    assert tex.auto_contrast(grain(0.5, spread=0.2), "overlay") == 1


def test_seamless_tile_has_no_edge_jump():
    ramp = np.tile(np.linspace(0.2, 0.8, 200, dtype=np.float32), (200, 1))
    out = tex.make_seamless(ramp)
    assert abs(out[:, 0] - out[:, -1]).max() < 0.05 < abs(ramp[:, 0] - ramp[:, -1]).max()


def test_unevenly_lit_scan_does_not_repeat_as_bands():
    scan = grain(0.5, (200, 200), 0.02) * np.linspace(0.8, 1.2, 200, dtype=np.float32)
    columns = tex.tile_to(scan, 400, 800, 200, seamless=False).mean(0)
    smooth = np.convolve(columns, np.ones(20) / 20, "valid")
    assert np.ptp(smooth) < 0.02


def test_inches_set_the_tile_size_and_coin_is_separate(files, capsys):
    assert tex.main([str(files / "art.png"), "-t", str(files / "tex.png"), "-o", str(files / "o.png"),
                     "--art-inches", "8", "--texture-inches", "4", "--coin"]) == 0
    assert "tile 80px" in capsys.readouterr().out
    assert (files / "o-coin.png").is_file()


def test_mask_and_alpha_are_respected(files):
    rgba = np.dstack([np.full((90, 160, 3), 120, np.uint8), np.full((90, 160), 77, np.uint8)])
    Image.fromarray(rgba).save(files / "a.png")
    mask = np.zeros((90, 160), np.uint8)
    mask[:, 80:] = 255
    Image.fromarray(mask).save(files / "m.png")
    assert tex.main([str(files / "a.png"), "-t", str(files / "tex.png"), "-o", str(files / "o.png"),
                     "--mask", str(files / "m.png")]) == 0
    out = np.asarray(Image.open(files / "o.png"))
    assert (out[..., 3] == 77).all()
    assert (out[:, :70, :3] == 120).all()
    assert out[:, 90:, 0].std() > 1


def test_never_overwrites_without_force(files):
    argv = [str(files / "art.png"), "-t", str(files / "tex.png"), "-o", str(files / "o.png")]
    assert tex.main(argv) == 0
    assert tex.main(argv) == 2
    assert tex.main([*argv, "--force"]) == 0
    replace_source = [str(files / "art.png"), "-t", str(files / "tex.png"), "-o", str(files / "art.png"), "--force"]
    assert tex.main(replace_source) == 2


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
def test_video_keeps_frames_and_audio(files):
    clip, out = files / "c.mp4", files / "o.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=teal:s=160x90:r=10:d=1", "-f", "lavfi",
                    "-i", "sine=d=1", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(clip)], check=True)
    assert tex.main([str(clip), "-t", str(files / "tex.png"), "-o", str(out)]) == 0
    info = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-show_entries",
                           "stream=codec_type,nb_read_frames", "-of", "csv=p=0", str(out)],
                          capture_output=True, text=True, check=True).stdout
    assert "video,10" in info
    assert "audio" in info
