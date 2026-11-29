#!/usr/bin/env python3
"""Stylize any image or video: 43 looks in seven groups.

print   halftone cmyk riso engrave crosshatch stipple woodcut screenprint
glyph   ascii symbols
paint   oil watercolor pointillism brush sketch
graphic comic toon papercut stainedglass lowpoly mosaic lego crossstitch blueprint topo
retro   dither pixel led crt vhs glitch pixelsort
photo   duotone film infrared thermal neon tiltshift kaleido
video   trails slitscan flowmosh longexposure   (need a video input)

Examples:
    python scripts/stylize.py --list
    python scripts/stylize.py photo.jpg -o workspace/stylize/photo-ascii.png --effect ascii --palette blue
    python scripts/stylize.py photo.jpg -o workspace/stylize/sheet.png --sheet
    python scripts/stylize.py clip.mp4 -o workspace/stylize/clip-halftone.mp4 --effect halftone --palette paper

Video is processed frame by frame through ffmpeg; audio is copied. Tone levels,
palettes and grain are locked to the first frame so the result does not flicker.
Existing outputs are never overwritten unless --force is given.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter

VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".gif"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}

# Palettes: colours run dark -> light; "bg" says which end is the background for
# ink-on-ground effects (ascii, symbols, engrave ...).
PALETTES = {
    "paper": {"colors": ["#161616", "#E9E6DE"], "bg": "light"},
    "mono": {"colors": ["#000000", "#FFFFFF"], "bg": "light"},
    "blue": {"colors": ["#063AE4", "#EEF0F4"], "bg": "dark"},
    "red": {"colors": ["#D7261E", "#F4EFE6"], "bg": "dark"},
    "sepia": {"colors": ["#2B1D12", "#F1E3C8"], "bg": "light"},
    "terminal": {"colors": ["#07100A", "#39FF6A"], "bg": "dark"},
    "amber": {"colors": ["#140B00", "#FFB000"], "bg": "dark"},
    "night": {"colors": ["#0A0A0F", "#F2F2F2"], "bg": "dark"},
    "gameboy": {"colors": ["#0F380F", "#306230", "#8BAC0F", "#9BBC0F"], "bg": "dark"},
    "riso": {"colors": ["#0078BF", "#FF48B0", "#F2EFE6"], "bg": "light"},  # ink A, ink B, paper
    "cmyk": {"colors": ["#00AEEF", "#EC008C", "#FFF200", "#1A1A1A", "#F4F1EA"], "bg": "light"},
    "pico8": {"colors": ["#000000", "#1D2B53", "#7E2553", "#008751", "#AB5236", "#5F574F", "#C2C3C7", "#FFF1E8",
                         "#FF004D", "#FFA300", "#FFEC27", "#00E436", "#29ADFF", "#83769C", "#FF77A8", "#FFCCAA"],
              "bg": "dark"},
}


def hex_rgb(h: str) -> np.ndarray:
    h = h.strip().lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32) / 255


@dataclass
class Params:
    cell: float | None = None
    angle: float = 45.0
    shape: str = "dot"
    palette: str = "paper"
    colors: list[str] | None = None
    bg: str | None = None
    contrast: float = 0.6
    grain: float = 0.03
    chars: str | None = None
    font: str | None = None
    color: bool = False
    mode: str = "bayer"
    decay: float = 0.8
    levels: int = 0
    frame: int = 0
    state: dict = field(default_factory=dict)

    def pal(self) -> tuple[list[np.ndarray], str]:
        base = PALETTES.get(self.palette, PALETTES["paper"])
        cols = [hex_rgb(c) for c in (self.colors or base["colors"])]
        return cols, (self.bg or base["bg"])

    def cellsize(self, default_at_1080p: float, width: int) -> float:
        """Explicit --cell, else the default scaled by frame area relative to 1920x1080
        (so portrait and landscape frames of the same pixel count get the same cells)."""
        if self.cell:
            return float(self.cell)
        scale = self.state.get("area_scale", width / 1920)
        return max(2.0, default_at_1080p * scale)


# ------------------------------------------------------------------ tone

def lightness(rgb: np.ndarray) -> np.ndarray:
    return (rgb.max(axis=2) + rgb.min(axis=2)) / 2


def prep_tone(rgb: np.ndarray, p: Params) -> np.ndarray:
    """Greyscale with locked percentile levels, local contrast and a gentle S-curve."""
    g = lightness(rgb)
    if "levels" not in p.state:
        p.state["levels"] = tuple(float(v) for v in np.percentile(g, [2, 99]))
    lo, hi = p.state["levels"]
    g = np.clip((g - lo) / max(hi - lo, 1e-3), 0, 1)
    if p.contrast:
        sigma = max(1.0, g.shape[1] * 0.012)
        blur = cv2.GaussianBlur(g, (0, 0), sigma)
        g = np.clip(g + p.contrast * (g - blur), 0, 1)
    return (g * g * (3 - 2 * g) * 0.5 + g * 0.5).astype(np.float32)


def grain(shape, amount: float, seed: int = 7) -> np.ndarray:
    if amount <= 0:
        return np.zeros(shape, np.float32)
    rng = np.random.default_rng(seed)
    n = rng.normal(0, amount, shape).astype(np.float32)
    specks = (rng.random(shape) < 0.002).astype(np.float32)
    specks = cv2.GaussianBlur(specks, (0, 0), 0.8) * 1.5
    return n - specks


def gradient_map(v: np.ndarray, colors: list[np.ndarray]) -> np.ndarray:
    """v 0..1 -> colour along the stops (dark -> light)."""
    stops = np.stack(colors)
    x = np.clip(v, 0, 1) * (len(stops) - 1)
    i = np.clip(np.floor(x).astype(int), 0, len(stops) - 2)
    f = (x - i)[..., None]
    return stops[i] * (1 - f) + stops[i + 1] * f


def to_u8(rgb: np.ndarray) -> np.ndarray:
    return (np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)


# ------------------------------------------------------------------ screens

def hard_mix(g: np.ndarray, t: np.ndarray, cell: float) -> np.ndarray:
    """Photoshop Hard Mix of image g with threshold field t (reduced Fill = soft edge).
    Returns paper fraction: 1 = no ink, 0 = full ink."""
    fill = 1 - min(0.3, 1.4 / max(cell, 1.0))
    return np.clip((g - fill * (1 - t)) / (1 - fill), 0, 1)


def rotated_uv(h: int, w: int, cell: float, angle: float, dx: float = 0, dy: float = 0):
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    x += dx
    y += dy
    a = np.radians(angle)
    u = (x * np.cos(a) + y * np.sin(a)) / cell
    v = (-x * np.sin(a) + y * np.cos(a)) / cell
    return u, v


def screen_field(h: int, w: int, cell: float, angle: float, shape: str, dx=0.0, dy=0.0) -> np.ndarray:
    """Threshold field t in 0..1 (0 = cell centre, where ink starts)."""
    u, v = rotated_uv(h, w, cell, angle, dx, dy)
    fu = u - np.floor(u) - 0.5
    fv = v - np.floor(v) - 0.5
    if shape == "line":
        return np.abs(fv) / 0.5
    if shape == "square":
        return np.maximum(np.abs(fu), np.abs(fv)) / 0.5
    if shape == "diamond":
        return (np.abs(fu) + np.abs(fv)) / 1.0
    if shape == "cross":
        return np.minimum(np.abs(fu), np.abs(fv)) / 0.5
    return np.clip(np.hypot(fu, fv) / (0.5 * np.sqrt(2)), 0, 1)  # dot


def two_tone(paper_frac_fn, g: np.ndarray, p: Params, grain_amt: float | None = None) -> np.ndarray:
    """Run an ink screen and map it to the palette. Light background: dark ink where
    the image is dark. Dark background: light ink where the image is light."""
    cols, bg = p.pal()
    dark, light = cols[0], cols[-1]
    if bg == "light":
        v = paper_frac_fn(g)
    else:
        v = 1 - paper_frac_fn(1 - g)
    v = v + grain(v.shape, p.grain if grain_amt is None else grain_amt)
    return gradient_map(v, [dark, light])


def fx_halftone(rgb, p):
    g = prep_tone(rgb, p)
    h, w = g.shape
    cell = p.cellsize(8, w)
    t = screen_field(h, w, cell, p.angle, p.shape)
    return two_tone(lambda x: hard_mix(cv2.GaussianBlur(x, (0, 0), cell * 0.1), t, cell), g, p)


def fx_cmyk(rgb, p):
    h, w = rgb.shape[:2]
    cell = p.cellsize(7, w)
    cols, _ = p.pal()
    if len(cols) < 5:
        cols = [hex_rgb(c) for c in PALETTES["cmyk"]["colors"]]
    inks, paper = cols[:4], cols[4]
    c, m, y = 1 - rgb[..., 0], 1 - rgb[..., 1], 1 - rgb[..., 2]
    k = np.minimum(np.minimum(c, m), y) * 0.9
    sep = [(c - k) / (1 - k + 1e-4), (m - k) / (1 - k + 1e-4), (y - k) / (1 - k + 1e-4), k]
    out = np.ones_like(rgb) * paper
    for tone, ink, ang in zip(sep, inks, (15, 75, 0, 45)):
        t = screen_field(h, w, cell, ang, "dot")
        cov = 1 - hard_mix(1 - np.clip(tone, 0, 1).astype(np.float32), t, cell)
        out *= 1 - cov[..., None] * (1 - ink)
    return out + grain((h, w), p.grain * 0.5)[..., None]


def fx_riso(rgb, p):
    g = prep_tone(rgb, p)
    h, w = g.shape
    cell = p.cellsize(7, w)
    cols, _ = p.pal()
    if len(cols) < 3:
        cols = [hex_rgb(c) for c in PALETTES["riso"]["colors"]]
    ink_a, ink_b, paper = cols[0], cols[1], cols[-1]
    sat = rgb.max(axis=2) - rgb.min(axis=2)
    tone_a = np.clip((0.62 - g) / 0.62, 0, 1)                      # shadows -> ink A
    tone_b = np.clip((1 - g) * 0.55 + sat * 0.6, 0, 1)             # mids + colour -> ink B
    rng = np.random.default_rng(3)
    mottle = cv2.GaussianBlur(rng.random((h, w)).astype(np.float32), (0, 0), cell * 2)
    mottle = 0.85 + 0.3 * (mottle - mottle.min()) / (np.ptp(mottle) + 1e-6)
    cov_a = 1 - hard_mix(1 - tone_a, screen_field(h, w, cell, 15, "dot"), cell)
    off = cell * 0.35                                               # misregistration
    cov_b = 1 - hard_mix(1 - tone_b, screen_field(h, w, cell, 75, "dot", off, -off * 0.6), cell)
    out = np.ones_like(rgb) * paper
    out *= 1 - (cov_a * mottle)[..., None] * (1 - ink_a)
    out *= 1 - (cov_b * mottle)[..., None] * (1 - ink_b)
    return out + grain((h, w), p.grain)[..., None]


def fx_engrave(rgb, p):
    g = prep_tone(rgb, p)
    h, w = g.shape
    cell = p.cellsize(6, w)
    smooth = cv2.GaussianBlur(g, (0, 0), cell * 1.5)
    u, _ = rotated_uv(h, w, cell, p.angle if p.angle != 45 else 30)

    def paper(x):
        bend = cv2.GaussianBlur(x, (0, 0), cell * 1.5) if x is not g else smooth
        phase = u + 1.4 * bend                     # lines bend along the tone, like a banknote
        d = np.abs(((phase + 0.5) % 1) - 0.5) * 2
        return hard_mix(x, d, cell)
    return two_tone(paper, g, p, grain_amt=p.grain * 0.5)


def fx_crosshatch(rgb, p):
    g = prep_tone(rgb, p)
    h, w = g.shape
    cell = p.cellsize(7, w)
    layers = [(45, 0.9), (-45, 0.7), (0, 0.5), (90, 0.3)]

    def paper(x):
        v = np.ones_like(x)
        for ang, thr in layers:
            u, _ = rotated_uv(h, w, cell, ang)
            d = np.abs(((u + 0.5) % 1) - 0.5) * 2
            line = np.clip((0.34 - d) / 0.08 + 0.5, 0, 1)                 # anti-aliased pen stroke
            active = np.clip((thr - x) / 0.06 + 0.5, 0, 1)
            v *= 1 - line * active
        return v
    return two_tone(paper, g, p, grain_amt=p.grain * 0.5)


def blue_noise(size: int = 96, seed: int = 11) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = rng.random((size, size)).astype(np.float32)
    for _ in range(3):
        n = n - gaussian_filter(n, 1.6, mode="wrap")  # wrap so the tile repeats seamlessly
    ranks = n.ravel().argsort().argsort().reshape(n.shape)
    return (ranks / ranks.size).astype(np.float32)


def fx_stipple(rgb, p):
    g = prep_tone(rgb, p)
    h, w = g.shape
    cell = p.cellsize(2.2, w)
    tile = blue_noise()
    small = cv2.resize(g, (max(1, int(w / cell)), max(1, int(h / cell))), interpolation=cv2.INTER_AREA)
    reps = (small.shape[0] // tile.shape[0] + 1, small.shape[1] // tile.shape[1] + 1)
    t = np.tile(tile, reps)[: small.shape[0], : small.shape[1]]

    def paper(x):
        sm = cv2.resize(x, (small.shape[1], small.shape[0]), interpolation=cv2.INTER_AREA)
        ink = (sm < t).astype(np.float32)
        big = cv2.resize(ink, (w, h), interpolation=cv2.INTER_NEAREST)
        big = cv2.GaussianBlur(big, (0, 0), cell * 0.35)
        return 1 - np.clip((big - 0.35) * 3, 0, 1)                     # round the dots
    return two_tone(paper, g, p, grain_amt=0)


# ------------------------------------------------------------------ glyph mosaics

def find_mono_font() -> str | None:
    if shutil.which("fc-match"):
        r = subprocess.run(["fc-match", "-f", "%{file}", "monospace:bold"], capture_output=True, text=True)
        if r.returncode == 0 and Path(r.stdout.strip()).is_file():
            return r.stdout.strip()
    candidates = []
    if os.environ.get("WINDIR"):
        fonts = Path(os.environ["WINDIR"]) / "Fonts"
        candidates += [fonts / "consolab.ttf", fonts / "consola.ttf", fonts / "lucon.ttf"]
    candidates += [Path("/System/Library/Fonts/Menlo.ttc"), Path("/Library/Fonts/Courier New Bold.ttf")]
    return next((str(c) for c in candidates if c.is_file()), None)


ASCII_CHARS = "".join(chr(c) for c in range(32, 127))


def font_atlas(chars: str, font_path: str | None, cw: int, ch: int) -> tuple[list[str], np.ndarray]:
    size = max(6, round(ch * 0.95))
    font = ImageFont.truetype(font_path, size) if font_path else ImageFont.load_default(size)
    names, bms = [], []
    for c in dict.fromkeys(" " + chars):
        im = Image.new("L", (cw, ch), 0)
        ImageDraw.Draw(im).text((cw / 2, ch / 2), c, font=font, fill=255, anchor="mm")
        names.append(c)
        bms.append(np.asarray(im, np.float32) / 255)
    return names, np.stack(bms)


def symbol_atlas(cs: int) -> tuple[list[str], np.ndarray]:
    """Procedural symbols (no font needed): dots, ring, squares, diamond, triangle, plus, x, bars, slashes."""
    S = cs * 4
    m = S / 2

    def blank():
        im = Image.new("L", (S, S), 0)
        return im, ImageDraw.Draw(im)

    shapes = {}
    for name, r in (("dot1", .10), ("dot2", .19), ("dot3", .29), ("dot4", .40), ("dot5", .47)):
        im, d = blank(); d.ellipse([m - r * S, m - r * S, m + r * S, m + r * S], fill=255); shapes[name] = im
    im, d = blank(); d.ellipse([m - .36 * S, m - .36 * S, m + .36 * S, m + .36 * S], outline=255, width=int(.1 * S)); shapes["ring"] = im
    for name, r in (("sq1", .16), ("sq2", .3), ("sq3", .4)):  # never a full cell: symbols stay readable
        im, d = blank(); d.rectangle([m - r * S, m - r * S, m + r * S, m + r * S], fill=255); shapes[name] = im
    im, d = blank(); d.polygon([(m, .05 * S), (.95 * S, m), (m, .95 * S), (.05 * S, m)], fill=255); shapes["diamond"] = im
    im, d = blank(); d.polygon([(m, .12 * S), (.9 * S, .85 * S), (.1 * S, .85 * S)], fill=255); shapes["tri"] = im
    lw = int(.14 * S)
    im, d = blank(); d.line([(m, .1 * S), (m, .9 * S)], fill=255, width=lw); d.line([(.1 * S, m), (.9 * S, m)], fill=255, width=lw); shapes["plus"] = im
    im, d = blank(); d.line([(.15 * S, .15 * S), (.85 * S, .85 * S)], fill=255, width=lw); d.line([(.85 * S, .15 * S), (.15 * S, .85 * S)], fill=255, width=lw); shapes["x"] = im
    im, d = blank(); d.line([(0, m), (S, m)], fill=255, width=lw); shapes["hbar"] = im
    im, d = blank(); d.line([(m, 0), (m, S)], fill=255, width=lw); shapes["vbar"] = im
    im, d = blank(); d.line([(0, S), (S, 0)], fill=255, width=lw); shapes["slash"] = im
    im, d = blank(); d.line([(0, 0), (S, S)], fill=255, width=lw); shapes["bslash"] = im
    names = [" "] + list(shapes)
    bms = [np.zeros((cs, cs), np.float32)] + [
        np.asarray(s.resize((cs, cs), Image.LANCZOS), np.float32) / 255 for s in shapes.values()]
    return names, np.stack(bms)


def glyph_mosaic(rgb, p, atlas: np.ndarray, tone_w: float = 0.6) -> np.ndarray:
    """Each cell takes the glyph whose bitmap best matches the image patch (shape)
    and coverage (tone); the glyph is shaded between bg and ink so tone survives."""
    g = prep_tone(rgb, p)
    h, w = g.shape
    n, ch, cw = atlas.shape
    rows, cols = h // ch, w // cw
    cols_p, bg_mode = p.pal()
    if p.color:
        T = g
        bg_c = np.array([0.03, 0.03, 0.04], np.float32)
    else:
        T = (1 - g) if bg_mode == "light" else g
        bg_c = cols_p[-1] if bg_mode == "light" else cols_p[0]
        ink_c = cols_p[0] if bg_mode == "light" else cols_p[-1]
    oy, ox = (h - rows * ch) // 2, (w - cols * cw) // 2
    P = T[oy:oy + rows * ch, ox:ox + cols * cw].reshape(rows, ch, cols, cw).transpose(0, 2, 1, 3).reshape(rows * cols, ch * cw)
    G = atlas.reshape(n, ch * cw)
    gcov = G.mean(axis=1)
    gmax = gcov.max()
    pmean = P.mean(axis=1)
    shape_cost = ((P ** 2).sum(1, keepdims=True) - 2 * P @ G.T + (G ** 2).sum(1)[None, :]) / (ch * cw)
    tone_cost = (pmean[:, None] * gmax - gcov[None, :]) ** 2 / gmax ** 2
    idx = (shape_cost + tone_w * tone_cost).argmin(axis=1)
    k = np.clip(pmean * gmax / np.maximum(gcov[idx], 1e-3), 0.3, 1.0)
    alpha = (atlas[idx] * k[:, None, None]).reshape(rows, cols, ch, cw).transpose(0, 2, 1, 3).reshape(rows * ch, cols * cw)
    out = np.ones((h, w, 3), np.float32) * bg_c
    if p.color:
        cell_rgb = cv2.resize(rgb[oy:oy + rows * ch, ox:ox + cols * cw], (cols, rows), interpolation=cv2.INTER_AREA)
        cell_rgb = cell_rgb / np.maximum(cell_rgb.max(axis=2, keepdims=True), 0.25)  # full-brightness hue
        ink = np.repeat(np.repeat(cell_rgb, ch, axis=0), cw, axis=1)
    else:
        ink = ink_c
    region = out[oy:oy + rows * ch, ox:ox + cols * cw]
    out[oy:oy + rows * ch, ox:ox + cols * cw] = region + (ink - region) * alpha[..., None]
    return out


def fx_ascii(rgb, p):
    w = rgb.shape[1]
    cw = max(4, round(p.cellsize(8, w)))
    ch = round(cw * 1.66)
    key = ("ascii", cw, p.chars, p.font)
    if p.state.get("atlas_key") != key:
        p.state["atlas_key"] = key
        p.state["atlas"] = font_atlas(p.chars or ASCII_CHARS, p.font or find_mono_font(), cw, ch)[1]
    return glyph_mosaic(rgb, p, p.state["atlas"])


def fx_symbols(rgb, p):
    w = rgb.shape[1]
    cs = max(4, round(p.cellsize(9, w)))
    key = ("symbols", cs)
    if p.state.get("atlas_key") != key:
        p.state["atlas_key"] = key
        p.state["atlas"] = symbol_atlas(cs)[1]
    return glyph_mosaic(rgb, p, p.state["atlas"])


# ------------------------------------------------------------------ pixel / dither

BAYER2 = np.array([[0, 2], [3, 1]], np.float32)


def bayer(n: int) -> np.ndarray:
    m = BAYER2
    while m.shape[0] < n:
        m = np.block([[4 * m, 4 * m + 2], [4 * m + 3, 4 * m + 1]])
    return (m + 0.5) / m.size


def nearest_palette(rgb: np.ndarray, pal: np.ndarray) -> np.ndarray:
    """Index of the nearest palette colour per pixel (|x|^2 - 2x.p + |p|^2, no HxWxKx3 temp)."""
    d = (pal ** 2).sum(1) - 2 * (rgb.astype(np.float32) @ pal.T.astype(np.float32))
    return d.argmin(-1)


def error_diffuse(img: np.ndarray, pal: np.ndarray, kernel: str) -> np.ndarray:
    """Floyd-Steinberg or Atkinson on a small image (pixel loop; keep the image small)."""
    a = img.astype(np.float32).copy()
    h, w = a.shape[:2]
    out = np.zeros((h, w), np.int32)
    taps = ([(0, 1, 7 / 16), (1, -1, 3 / 16), (1, 0, 5 / 16), (1, 1, 1 / 16)] if kernel == "floyd"
            else [(0, 1, 1 / 8), (0, 2, 1 / 8), (1, -1, 1 / 8), (1, 0, 1 / 8), (1, 1, 1 / 8), (2, 0, 1 / 8)])
    for y in range(h):
        for x in range(w):
            px = a[y, x]
            i = int(((pal - px) ** 2).sum(1).argmin())
            out[y, x] = i
            err = px - pal[i]
            for dy, dx, f in taps:
                yy, xx = y + dy, x + dx
                if 0 <= yy < h and 0 <= xx < w:
                    a[yy, xx] += err * f
    return out


def fx_dither(rgb, p):
    h, w = rgb.shape[:2]
    px = max(1, round(p.cellsize(3, w)))
    cols, _ = p.pal()
    pal = np.stack(cols).astype(np.float32)
    sw, sh = max(1, w // px), max(1, h // px)
    if len(pal) <= 2 and not p.color:
        g = prep_tone(rgb, p)
        small = cv2.resize(g, (sw, sh), interpolation=cv2.INTER_AREA)[..., None] * np.ones(3, np.float32)
        small = pal[0] + (pal[-1] - pal[0]) * small[..., :1]
    else:
        small = cv2.resize(rgb, (sw, sh), interpolation=cv2.INTER_AREA)
    if p.mode in ("floyd", "atkinson"):
        idx = error_diffuse(small, pal, p.mode)
    else:
        n = {"bayer2": 2, "bayer4": 4}.get(p.mode, 8)
        t = np.tile(bayer(n), (sh // n + 1, sw // n + 1))[:sh, :sw]
        spread = 1.0 / max(1, len(pal) - 1)
        idx = nearest_palette(small + (t[..., None] - 0.5) * spread, pal)
    return cv2.resize(pal[idx], (w, h), interpolation=cv2.INTER_NEAREST)


def fx_pixel(rgb, p):
    h, w = rgb.shape[:2]
    px = max(2, round(p.cellsize(8, w)))
    sw, sh = max(1, w // px), max(1, h // px)
    small = cv2.resize(rgb, (sw, sh), interpolation=cv2.INTER_AREA)
    if p.colors or p.palette in ("gameboy", "pico8"):
        cols, _ = p.pal()
        pal = np.stack(cols)
        q = pal[nearest_palette(small, pal)]
    else:
        n = p.levels or 16
        if "pix_pal" not in p.state:   # lock an adaptive palette from the first frame
            pim = Image.fromarray(to_u8(small)).quantize(colors=n, method=Image.Quantize.MEDIANCUT)
            p.state["pix_pal"] = np.array(pim.getpalette()[: n * 3], np.float32).reshape(-1, 3) / 255
        pal = p.state["pix_pal"]
        q = pal[nearest_palette(small, pal)]
    return cv2.resize(q, (w, h), interpolation=cv2.INTER_NEAREST)


# ------------------------------------------------------------------ tone / photo looks

def fx_duotone(rgb, p):
    g = prep_tone(rgb, p)
    cols, _ = p.pal()
    return gradient_map(g + grain(g.shape, p.grain), cols)


def fx_sketch(rgb, p):
    g = lightness(rgb).astype(np.float32)
    w = g.shape[1]
    sigma = p.cellsize(6, w)
    blur = cv2.GaussianBlur(1 - g, (0, 0), sigma)
    dodge = np.clip(g / np.maximum(1 - blur, 1e-3), 0, 1)
    dodge = np.clip((dodge - 0.55) / 0.45, 0, 1) ** 1.6
    cols, bg = p.pal()
    v = dodge if bg == "light" else 1 - dodge
    return gradient_map(v + grain(g.shape, p.grain * 0.6), [cols[0], cols[-1]])


def fx_led(rgb, p):
    h, w = rgb.shape[:2]
    cs = max(3, round(p.cellsize(12, w)))
    cols, rows = w // cs, h // cs
    oy, ox = (h - rows * cs) // 2, (w - cols * cs) // 2
    cell_rgb = cv2.resize(rgb[oy:oy + rows * cs, ox:ox + cols * cs], (cols, rows), interpolation=cv2.INTER_AREA)
    cell_rgb = np.clip(cell_rgb * 1.45, 0, 1)
    yy, xx = np.mgrid[0:cs, 0:cs].astype(np.float32) + 0.5
    r = np.hypot(xx - cs / 2, yy - cs / 2) / (cs / 2)
    mask = np.clip((0.82 - r) * cs * 0.5, 0, 1)
    tiled = np.tile(mask, (rows, cols))
    lit = np.repeat(np.repeat(cell_rgb, cs, 0), cs, 1) * tiled[..., None]
    out = np.zeros_like(rgb) + 0.02
    out[oy:oy + rows * cs, ox:ox + cols * cs] += lit
    return out + 0.3 * cv2.GaussianBlur(out, (0, 0), cs * 0.6)


def fx_crt(rgb, p):
    h, w = rgb.shape[:2]
    line = max(2, round(p.cellsize(3, w)))
    img = cv2.GaussianBlur(rgb, (0, 0), sigmaX=line * 0.35, sigmaY=0.1)
    scan = 0.62 + 0.38 * (np.sin((np.arange(h) / line) * 2 * np.pi) * 0.5 + 0.5) ** 0.6
    out = img * scan[:, None, None]
    mask = np.ones((w, 3), np.float32) * 0.72
    mask[np.arange(w), np.arange(w) % 3] = 1.0
    out = out * mask[None]
    out = out + 0.35 * cv2.GaussianBlur(out, (0, 0), line * 2.5)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    vig = 1 - 0.35 * (((xx / w - 0.5) * 2) ** 2 + ((yy / h - 0.5) * 2) ** 2) ** 1.5
    return out * np.clip(vig, 0, 1)[..., None] * 1.1


def fx_glitch(rgb, p):
    h, w = rgb.shape[:2]
    rng = np.random.default_rng(1000 + p.frame)
    shift = max(2, round(p.cellsize(6, w)))
    out = rgb.copy()
    out[..., 0] = np.roll(rgb[..., 0], shift, axis=1)
    out[..., 2] = np.roll(rgb[..., 2], -shift, axis=1)
    for _ in range(rng.integers(4, 12)):
        y0 = int(rng.integers(0, h))
        bh = int(rng.integers(max(2, h // 120), max(3, h // 18)))
        out[y0:y0 + bh] = np.roll(out[y0:y0 + bh], int(rng.integers(-w // 12, w // 12)), axis=1)
    scan = 0.9 + 0.1 * (np.arange(h) % 3 == 0)
    return out * scan[:, None, None]


# ------------------------------------------------------------------ style helpers

LUMA = np.array([0.299, 0.587, 0.114], np.float32)


def lum(rgb: np.ndarray) -> np.ndarray:
    return (rgb @ LUMA).astype(np.float32)


def saturate(rgb: np.ndarray, amount: float) -> np.ndarray:
    g = lum(rgb)[..., None]
    return np.clip(g + (rgb - g) * amount, 0, 1)


def blur(a: np.ndarray, sigma: float) -> np.ndarray:
    return cv2.GaussianBlur(a, (0, 0), max(0.3, float(sigma)))


def bilateral(rgb: np.ndarray, passes: int = 2, d: int = 9, sc: float = 0.12, ss: float = 7) -> np.ndarray:
    out = rgb.astype(np.float32)
    for _ in range(passes):
        out = cv2.bilateralFilter(out, d, sc, ss)
    return out


def low_noise(h: int, w: int, scale: float, seed: int) -> np.ndarray:
    """Smooth value noise 0..1 with features about `scale` pixels wide."""
    rng = np.random.default_rng(seed)
    n = rng.random((max(2, int(h / scale) + 2), max(2, int(w / scale) + 2))).astype(np.float32)
    return np.clip(cv2.resize(n, (w, h), interpolation=cv2.INTER_CUBIC), 0, 1)


def sobel(a: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    return cv2.Sobel(a, cv2.CV_32F, 1, 0, ksize=3) / 8, cv2.Sobel(a, cv2.CV_32F, 0, 1, ksize=3) / 8


def shift(a: np.ndarray, dx: float, dy: float) -> np.ndarray:
    m = np.float32([[1, 0, dx], [0, 1, dy]])
    return cv2.warpAffine(a, m, (a.shape[1], a.shape[0]), borderMode=cv2.BORDER_REPLICATE)


def kmeans_palette(rgb: np.ndarray, k: int, p: "Params", key: str = "kmeans") -> np.ndarray:
    """Adaptive palette, measured once (first frame) and reused so video does not flicker."""
    if key not in p.state:
        sw = 200
        small = cv2.resize(rgb, (sw, max(1, round(sw * rgb.shape[0] / rgb.shape[1]))), interpolation=cv2.INTER_AREA)
        crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 1e-3)
        cv2.setRNGSeed(5)
        _, _, centers = cv2.kmeans(small.reshape(-1, 3).astype(np.float32), k, None, crit, 4, cv2.KMEANS_PP_CENTERS)
        p.state[key] = centers.astype(np.float32)
    return p.state[key]


def ink_lines(rgb: np.ndarray, thickness: int, block: int, c: float = 7) -> np.ndarray:
    """Cartoon outlines: adaptive threshold of the smoothed luminance. 1 = line."""
    g = cv2.medianBlur(to_u8(lum(rgb)), 5)
    e = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, max(3, block | 1), c)
    ink = 255 - e
    if thickness > 1:
        ink = cv2.dilate(ink, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (thickness, thickness)))
    return ink.astype(np.float32) / 255


def vignette(h: int, w: int, amount: float = 0.35) -> np.ndarray:
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r2 = ((xx / w - 0.5) * 2) ** 2 + ((yy / h - 0.5) * 2) ** 2
    return np.clip(1 - amount * r2 ** 1.5, 0, 1)[..., None]


def hsv_from(rgb):
    return cv2.cvtColor(rgb.astype(np.float32), cv2.COLOR_RGB2HSV)


def rgb_from_hsv(hsv):
    return cv2.cvtColor(hsv.astype(np.float32), cv2.COLOR_HSV2RGB)


def relief(img: np.ndarray, height: np.ndarray, strength: float) -> np.ndarray:
    """Light the image from the top-left using `height` as a bump map (paint, paper)."""
    gx, gy = sobel(height)
    shade = np.clip((-gx - gy) * strength, -1, 1)
    return np.clip(img * (1 + 0.28 * shade[..., None]), 0, 1)


# ------------------------------------------------------------------ paint

def kuwahara(img: np.ndarray, r: int) -> np.ndarray:
    l = lum(img)
    k = (r + 1, r + 1)
    out, best = None, None
    for anchor in ((0, 0), (r, 0), (0, r), (r, r)):
        m = cv2.boxFilter(img, -1, k, anchor=anchor, borderType=cv2.BORDER_REFLECT)
        ml = cv2.boxFilter(l, -1, k, anchor=anchor, borderType=cv2.BORDER_REFLECT)
        ml2 = cv2.boxFilter(l * l, -1, k, anchor=anchor, borderType=cv2.BORDER_REFLECT)
        var = ml2 - ml * ml
        if out is None:
            out, best = m, var
        else:
            sel = var < best
            best = np.where(sel, var, best)
            out = np.where(sel[..., None], m, out)
    return out


def fx_oil(rgb, p):
    h, w = rgb.shape[:2]
    r = max(2, round(p.cellsize(6, w)))
    a = kuwahara(kuwahara(rgb, max(2, r // 2)), r)
    a = saturate(a, 1.15)
    bristles = blur(np.random.default_rng(8).random((h, w)).astype(np.float32), 0.8)
    height = blur(lum(a), 0.8) + 0.06 * bristles
    a = relief(a, height, 6.0)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    weave = 1 + 0.025 * np.sin(xx * 1.9) * np.sin(yy * 1.9)          # canvas weave
    return a * weave[..., None]


def fx_watercolor(rgb, p):
    h, w = rgb.shape[:2]
    s = p.cellsize(6, w)
    base = cv2.stylization(to_u8(rgb), sigma_s=60, sigma_r=0.45).astype(np.float32) / 255
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (low_noise(h, w, s * 8, 1) - 0.5) * s * 1.4
    ny = (low_noise(h, w, s * 8, 2) - 0.5) * s * 1.4
    base = cv2.remap(base, xx + nx, yy + ny, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)   # bleed
    wash = 1 - (1 - base) * 0.82                                       # transparent pigment
    gx, gy = sobel(blur(lum(base), 1.0))
    edge = np.clip(np.hypot(gx, gy) * 9, 0, 1)
    wash = wash * (1 - 0.3 * edge[..., None])                          # pigment pools at edges
    gran = blur(np.random.default_rng(2).random((h, w)).astype(np.float32), 0.7) - 0.5
    wash = wash * (1 + gran[..., None] * 0.22 * (1 - lum(wash))[..., None])   # granulation
    wash = np.where(lum(base)[..., None] > 0.9, 1.0, wash)             # leave paper white
    paper = hex_rgb("#F7F2E8") * (0.97 + 0.06 * low_noise(h, w, s * 2, 3))[..., None]
    return wash * paper


def fx_pointillism(rgb, p):
    h, w = rgb.shape[:2]
    s = p.cellsize(6, w)
    rng = np.random.default_rng(4)
    canvas = np.empty((h, w, 3), np.uint8)
    canvas[:] = to_u8(hex_rgb("#F3EEE3"))
    src = to_u8(saturate(rgb, 1.45))
    for spacing, radius, sigma in ((s, 0.78 * s, s * 0.5), (s * 0.75, 0.45 * s, 0.6)):
        ys, xs = np.meshgrid(np.arange(spacing / 2, h, spacing), np.arange(spacing / 2, w, spacing), indexing="ij")
        ys = (ys + rng.uniform(-spacing / 2, spacing / 2, ys.shape)).ravel()
        xs = (xs + rng.uniform(-spacing / 2, spacing / 2, xs.shape)).ravel()
        order = rng.permutation(len(xs))
        bl = cv2.GaussianBlur(src, (0, 0), sigma)
        cols = bl[np.clip(ys.astype(int), 0, h - 1), np.clip(xs.astype(int), 0, w - 1)].astype(np.float32)
        cols = np.clip(cols * rng.normal(1, 0.08, (len(xs), 1)), 0, 255).astype(np.uint8)
        rr = max(1, int(radius * 8))
        for i in order:
            cv2.circle(canvas, (int(xs[i] * 8), int(ys[i] * 8)), rr, cols[i].tolist(), -1, cv2.LINE_AA, shift=3)
    return canvas.astype(np.float32) / 255


def stroke_field(rgb, s):
    """Edge-tangent angle and strength from the smoothed structure tensor."""
    gx, gy = sobel(blur(lum(rgb), s * 0.5))
    jxx, jxy, jyy = blur(gx * gx, s), blur(gx * gy, s), blur(gy * gy, s)
    theta = 0.5 * np.arctan2(2 * jxy, jxx - jyy) + np.pi / 2
    return theta, np.hypot(gx, gy)


def fx_brush(rgb, p):
    h, w = rgb.shape[:2]
    s = p.cellsize(7, w)
    theta, mag = stroke_field(rgb, s)
    rng = np.random.default_rng(6)
    canvas = to_u8(blur(rgb, s))
    detail_thr = np.percentile(mag, 60)
    for spacing, length, width, src, sel in ((s * 1.6, s * 3.2, s * 1.2, blur(rgb, s * 0.6), False),
                                             (s * 0.9, s * 1.8, s * 0.6, rgb, True)):
        ys, xs = np.meshgrid(np.arange(spacing / 2, h, spacing), np.arange(spacing / 2, w, spacing), indexing="ij")
        ys = np.clip(ys + rng.uniform(-spacing / 2, spacing / 2, ys.shape), 0, h - 1).ravel().astype(int)
        xs = np.clip(xs + rng.uniform(-spacing / 2, spacing / 2, xs.shape), 0, w - 1).ravel().astype(int)
        if sel:
            keep = mag[ys, xs] > detail_thr
            ys, xs = ys[keep], xs[keep]
        cols = to_u8(np.clip(src[ys, xs] * rng.normal(1, 0.05, (len(xs), 1)), 0, 1))
        ang = theta[ys, xs] + rng.normal(0, 0.12, len(xs))
        dx, dy = np.cos(ang) * length / 2, np.sin(ang) * length / 2
        th = max(1, int(round(width)))
        for i in rng.permutation(len(xs)):
            cv2.line(canvas, (int(xs[i] - dx[i]), int(ys[i] - dy[i])), (int(xs[i] + dx[i]), int(ys[i] + dy[i])),
                     cols[i].tolist(), th, cv2.LINE_AA)
    out = canvas.astype(np.float32) / 255
    streak = blur(np.random.default_rng(9).random((h, w)).astype(np.float32), 0.7)
    return relief(out, blur(lum(out), 0.7) + 0.05 * streak, 5.0)


# ------------------------------------------------------------------ graphic

def fx_comic(rgb, p):
    h, w = rgb.shape[:2]
    s = p.cellsize(7, w)
    sm = saturate(bilateral(rgb, 3, 9, 0.15, s), 1.4)
    pal = kmeans_palette(sm, p.levels or 6, p)
    q = saturate(pal[nearest_palette(sm, pal)], 1.3)
    l = lum(q)
    paper = hex_rgb("#F7F1E1")
    t = screen_field(h, w, s, 45, "dot")
    dens = np.clip((0.92 - l) / 0.55, 0, 1)
    dot = np.clip((dens - t) / 0.08 + 0.5, 0, 1)
    benday = paper + (q - paper) * dot[..., None]                      # Ben-Day dots in the mid-tones
    solid = np.clip((0.42 - l) / 0.1, 0, 1)[..., None]
    out = benday * (1 - solid) + q * solid
    lines = ink_lines(bilateral(rgb, 2, 9, 0.1, s), max(1, round(s / 3.5)), round(s * 1.6))
    return out * (1 - lines[..., None]) + hex_rgb("#141414") * lines[..., None]


def fx_toon(rgb, p):
    h, w = rgb.shape[:2]
    s = p.cellsize(5, w)
    sm = bilateral(rgb, 3, 9, 0.1, s)
    hsv = hsv_from(sm)
    n = p.levels or 4
    hsv[..., 2] = 0.12 + 0.88 * (np.floor(hsv[..., 2] * n) + 0.75) / n
    hsv[..., 1] = np.clip(hsv[..., 1] * 1.3, 0, 1)
    col = np.clip(rgb_from_hsv(hsv), 0, 1)
    edges = cv2.Canny(to_u8(blur(lum(sm), 1.2)), 30, 90)
    th = max(1, round(s / 2.5))
    edges = cv2.dilate(edges, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (th, th))).astype(np.float32) / 255
    return col * (1 - edges[..., None]) + 0.05 * edges[..., None]


def fx_papercut(rgb, p):
    h, w = rgb.shape[:2]
    s = p.cellsize(6, w)
    g = prep_tone(rgb, p)
    gs = cv2.medianBlur(to_u8(blur(g, s * 0.5)), 5).astype(np.float32) / 255
    n = p.levels or 6
    if p.colors and len(p.colors) >= 2:
        stops = [hex_rgb(c) for c in p.colors]
    elif p.palette == "paper":
        stops = [hex_rgb(c) for c in ("#24182F", "#5E2D51", "#A8444F", "#E07A4F", "#F4B266", "#FCEBC7")]
    else:
        stops = p.pal()[0]
    cols = [gradient_map(np.array([i / (n - 1)], np.float32), stops)[0] for i in range(n)]
    canvas = np.ones((h, w, 3), np.float32) * cols[0]
    for i in range(1, n):
        m = np.clip((gs - i / n) / 0.015 + 0.5, 0, 1)
        sh = blur(shift(m, s * 0.6, s * 0.8), s * 1.2)
        canvas *= (1 - 0.45 * sh * (1 - m))[..., None]                # upper sheet shades the one below
        canvas = canvas * (1 - m[..., None]) + cols[i] * m[..., None]
    fibre = 0.97 + 0.06 * blur(np.random.default_rng(5).random((h, w)).astype(np.float32), 1.2)
    return canvas * fibre[..., None]


def jittered_seeds(h, w, spacing, rng, extra_weight=None, extra_frac=0.0):
    ys, xs = np.meshgrid(np.arange(spacing / 2, h, spacing), np.arange(spacing / 2, w, spacing), indexing="ij")
    pts = np.c_[(xs + rng.uniform(-0.4, 0.4, xs.shape) * spacing).ravel(),
                (ys + rng.uniform(-0.4, 0.4, ys.shape) * spacing).ravel()]
    if extra_weight is not None and extra_frac > 0:
        wgt = extra_weight.ravel().astype(np.float64)
        wgt = wgt / wgt.sum()
        k = int(len(pts) * extra_frac)
        idx = rng.choice(wgt.size, size=k, p=wgt, replace=False)
        pts = np.r_[pts, np.c_[idx % w, idx // w].astype(np.float64)]
    return np.clip(pts, 0, [w - 1, h - 1])


def fx_stainedglass(rgb, p):
    from scipy.spatial import cKDTree
    h, w = rgb.shape[:2]
    s = p.cellsize(40, w)
    key = ("glass", h, w, s)
    if p.state.get("glass_key") != key:
        f = 0.5
        hh, ww = max(1, int(h * f)), max(1, int(w * f))
        small = cv2.resize(rgb, (ww, hh), interpolation=cv2.INTER_AREA)
        gx, gy = sobel(blur(lum(small), 1.5))
        pts = jittered_seeds(hh, ww, s * f, np.random.default_rng(12), np.hypot(gx, gy) + 1e-4, 0.45)
        yy, xx = np.mgrid[0:hh, 0:ww]
        _, lab = cKDTree(pts).query(np.c_[xx.ravel(), yy.ravel()])
        lab = cv2.resize(lab.reshape(hh, ww).astype(np.float32), (w, h), interpolation=cv2.INTER_NEAREST).astype(np.int32)
        b = (lab != np.roll(lab, 1, 0)) | (lab != np.roll(lab, 1, 1))
        th = max(2, round(s * 0.08))
        lead = cv2.dilate(b.astype(np.uint8) * 255, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (th, th)))
        p.state.update(glass_key=key, glass_lab=lab, glass_n=len(pts),
                       glass_lead=blur(lead.astype(np.float32) / 255, 0.7),
                       glass_tex=0.86 + 0.24 * low_noise(h, w, s * 0.6, 13))
    lab, n = p.state["glass_lab"], p.state["glass_n"]
    flat = lab.ravel()
    cnt = np.maximum(np.bincount(flat, minlength=n), 1)
    means = np.stack([np.bincount(flat, weights=rgb[..., c].ravel(), minlength=n) / cnt for c in range(3)], 1)
    col = np.clip(saturate(means, 1.9) * 1.35 + 0.05, 0, 1)        # lit glass
    img = col[lab].astype(np.float32) * p.state["glass_tex"][..., None]
    lead = p.state["glass_lead"][..., None]
    return img * (1 - lead) + hex_rgb("#1C1C1E") * lead


def fx_lowpoly(rgb, p):
    from scipy.spatial import Delaunay
    h, w = rgb.shape[:2]
    s = p.cellsize(30, w)
    key = ("poly", h, w, s)
    if p.state.get("poly_key") != key:
        gray = to_u8(lum(rgb))
        n = int(w * h / (s * s))
        corners = cv2.goodFeaturesToTrack(gray, maxCorners=max(10, n), qualityLevel=0.01, minDistance=s * 0.45)
        corners = corners.reshape(-1, 2) if corners is not None else np.zeros((0, 2))
        rng = np.random.default_rng(14)
        grid = jittered_seeds(h, w, s * 1.6, rng)
        edge = np.arange(0, max(w, h) + s, s)
        border = np.r_[np.c_[np.clip(edge, 0, w - 1), np.zeros_like(edge)], np.c_[np.clip(edge, 0, w - 1), np.full_like(edge, h - 1)],
                       np.c_[np.zeros_like(edge), np.clip(edge, 0, h - 1)], np.c_[np.full_like(edge, w - 1), np.clip(edge, 0, h - 1)]]
        pts = np.unique(np.r_[corners, grid, border, [[0, 0], [w - 1, 0], [0, h - 1], [w - 1, h - 1]]].round(), axis=0)
        p.state.update(poly_key=key, poly_pts=pts, poly_tri=Delaunay(pts).simplices,
                       poly_jit=np.random.default_rng(15).normal(1, 0.035, len(Delaunay(pts).simplices)))
    pts, tri, jit = p.state["poly_pts"], p.state["poly_tri"], p.state["poly_jit"]
    src = blur(rgb, 1.5)
    cen = pts[tri].mean(axis=1)
    cols = to_u8(np.clip(src[cen[:, 1].astype(int), cen[:, 0].astype(int)] * jit[:, None], 0, 1))
    canvas = np.zeros((h, w, 3), np.uint8)
    polys = pts[tri].astype(np.int32)
    for poly, c in zip(polys, cols):
        cv2.fillConvexPoly(canvas, poly, c.tolist())
    return canvas.astype(np.float32) / 255


def tile_grid(rgb, cs):
    h, w = rgb.shape[:2]
    rows, cols = h // cs, w // cs
    oy, ox = (h - rows * cs) // 2, (w - cols * cs) // 2
    cell = cv2.resize(rgb[oy:oy + rows * cs, ox:ox + cols * cs], (cols, rows), interpolation=cv2.INTER_AREA)
    return cell, rows, cols, oy, ox


def paint_tiles(h, w, cell, cs, oy, ox, mask, shade, bg):
    rows, cols = cell.shape[:2]
    tiled_mask = np.tile(mask, (rows, cols))[..., None]
    tiled_shade = np.tile(shade, (rows, cols))[..., None]
    colr = np.repeat(np.repeat(cell, cs, 0), cs, 1)
    out = np.ones((h, w, 3), np.float32) * bg
    reg = out[oy:oy + rows * cs, ox:ox + cols * cs]
    out[oy:oy + rows * cs, ox:ox + cols * cs] = reg * (1 - tiled_mask) + np.clip(colr * tiled_shade, 0, 1) * tiled_mask
    return out


def fx_mosaic(rgb, p):
    h, w = rgb.shape[:2]
    cs = max(4, round(p.cellsize(14, w)))
    cell, rows, cols, oy, ox = tile_grid(rgb, cs)
    cell = saturate(cell * np.random.default_rng(16).normal(1, 0.06, (rows, cols, 1)), 1.3)
    cell = cell * cell * (3 - 2 * cell) * 0.5 + cell * 0.5
    gap = max(1, round(cs * 0.12))
    yy, xx = np.mgrid[0:cs, 0:cs].astype(np.float32) + 0.5
    inside = np.minimum(np.minimum(xx - gap / 2, cs - gap / 2 - xx), np.minimum(yy - gap / 2, cs - gap / 2 - yy))
    mask = np.clip(inside, 0, 1)
    shade = 1 + 0.14 * (1 - (xx + yy) / cs)                           # bevel: lit from the top-left
    return paint_tiles(h, w, np.clip(cell, 0, 1), cs, oy, ox, mask, shade, hex_rgb("#7D776C"))


LEGO = ["#F4F4F4", "#A0A5A9", "#6C6E68", "#1B2A34", "#C91A09", "#720E0F", "#FE8A18", "#F2CD37", "#E4CD9E",
        "#958A73", "#583927", "#BBE90B", "#237841", "#184632", "#A0BCAC", "#5A93DB", "#0055BF", "#0A3463",
        "#36AEBF", "#FC97AC", "#923978", "#E1D5ED"]


def fx_lego(rgb, p):
    h, w = rgb.shape[:2]
    cs = max(6, round(p.cellsize(16, w)))
    cell, rows, cols, oy, ox = tile_grid(rgb, cs)
    pal = np.stack([hex_rgb(c) for c in (p.colors or LEGO)])
    cell = pal[nearest_palette(cell, pal)]
    yy, xx = np.mgrid[0:cs, 0:cs].astype(np.float32) + 0.5
    edge = np.minimum(np.minimum(xx, cs - xx), np.minimum(yy, cs - yy))
    shade = np.where(edge < 1.0, 0.72, 1.0)                            # seam between bricks
    r = np.hypot(xx - cs / 2, yy - cs / 2)
    rs = cs * 0.3
    stud = np.clip(rs - r + 0.5, 0, 1)
    light = ((cs / 2 - xx) + (cs / 2 - yy)) / (rs * 2)                 # lit from top-left
    ring = np.clip(1 - np.abs(r - rs) / 1.2, 0, 1)
    shade = shade * (1 + stud * 0.08 * light) * (1 + ring * 0.35 * np.sign(light) * np.minimum(np.abs(light), 1))
    sh = blur(np.clip(rs + 1.5 - np.hypot(xx - cs / 2 - cs * 0.06, yy - cs / 2 - cs * 0.06), 0, 1), 1.0)
    shade = shade * (1 - 0.25 * sh * (1 - stud))                       # stud drop shadow
    return paint_tiles(h, w, cell, cs, oy, ox, np.ones((cs, cs), np.float32), shade, hex_rgb("#222222"))


def fx_crossstitch(rgb, p):
    h, w = rgb.shape[:2]
    cs = max(5, round(p.cellsize(10, w)))
    cell, rows, cols, oy, ox = tile_grid(rgb, cs)
    pal = kmeans_palette(saturate(rgb, 1.35), p.levels or 12, p)
    cell = pal[nearest_palette(saturate(cell, 1.35), pal)]
    fabric = hex_rgb("#EEE8DA")
    S = cs * 4
    im = Image.new("L", (S, S), 0)
    d = ImageDraw.Draw(im)
    lw = max(2, int(S * 0.4))
    d.line([(S * .04, S * .04), (S * .96, S * .96)], fill=255, width=lw)
    d.line([(S * .96, S * .04), (S * .04, S * .96)], fill=255, width=lw)
    mask = np.asarray(im.resize((cs, cs), Image.LANCZOS), np.float32) / 255
    yy, xx = np.mgrid[0:cs, 0:cs].astype(np.float32) + 0.5
    shade = 0.85 + 0.3 * np.abs(np.sin((xx + yy) / cs * np.pi * 3))   # twisted-thread sheen
    cloth = np.ones((h, w, 3), np.float32) * fabric
    gy, gx = np.mgrid[0:h, 0:w]
    holes = ((gx % cs < 1) | (gy % cs < 1)).astype(np.float32)
    cloth *= (1 - 0.08 * holes)[..., None]
    empty = (lum(cell) > 0.86) & ((cell.max(2) - cell.min(2)) < 0.12)  # leave pale cells unstitched
    m_cells = np.repeat(np.repeat((~empty).astype(np.float32), cs, 0), cs, 1)
    out = paint_tiles(h, w, cell, cs, oy, ox, mask, shade, fabric)
    full_mask = np.zeros((h, w), np.float32)
    full_mask[oy:oy + rows * cs, ox:ox + cols * cs] = np.tile(mask, (rows, cols)) * m_cells
    return cloth * (1 - full_mask[..., None]) + out * full_mask[..., None]


def fx_blueprint(rgb, p):
    h, w = rgb.shape[:2]
    s = p.cellsize(6, w)
    g = lightness(rgb).astype(np.float32)
    dodge = np.clip(g / np.maximum(1 - blur(1 - g, s), 1e-3), 0, 1)
    sketch = 1 - np.clip((dodge - 0.6) / 0.4, 0, 1) ** 1.5
    e = cv2.Canny(to_u8(blur(lum(rgb), 1.5)), 40, 110).astype(np.float32) / 255
    line = np.clip(sketch * 1.2 + e * 0.7, 0, 1)
    bg = np.ones((h, w, 3), np.float32) * hex_rgb("#1D4E89")
    step = max(8, round(s * 4))
    yy, xx = np.mgrid[0:h, 0:w]
    fine = ((xx % step == 0) | (yy % step == 0)).astype(np.float32) * 0.12
    bold = ((xx % (step * 5) == 0) | (yy % (step * 5) == 0)).astype(np.float32) * 0.2
    bg = bg + (np.maximum(fine, bold))[..., None] * (1 - bg)
    ink = hex_rgb("#E8F1FA")
    return bg * (1 - line[..., None] * 0.95) + ink * line[..., None] * 0.95


def fx_topo(rgb, p):
    h, w = rgb.shape[:2]
    s = p.cellsize(6, w)
    gb = blur(prep_tone(rgb, p), s * 1.2)
    n = p.levels or 24
    phase = gb * n
    d = np.abs(((phase + 0.5) % 1) - 0.5)
    gx, gy = sobel(phase)
    dpx = d / np.maximum(np.hypot(gx, gy), 1e-4)
    bold = (np.round(phase).astype(int) % 5 == 0)
    width = np.where(bold, 1.6, 0.7)
    line = np.clip(width - dpx + 0.5, 0, 1)
    stops = [hex_rgb(c) for c in ("#5B7F5A", "#A9C08F", "#E7DDB0", "#D9A86C", "#A0674B", "#F4F1EC")]
    tint = gradient_map(gb, stops) * 0.35 + hex_rgb("#F4F0E6") * 0.65
    return tint * (1 - line[..., None]) + hex_rgb("#6B4A2B") * line[..., None]


def fx_woodcut(rgb, p):
    h, w = rgb.shape[:2]
    s = p.cellsize(7, w)
    g = prep_tone(rgb, p)
    gb = blur(g, s * 1.2)
    u, _ = rotated_uv(h, w, s, p.angle if p.angle != 45 else 20)
    phase = u * 0.5 + gb * 9                                           # gouges follow the forms
    d = np.abs(((phase + 0.5) % 1) - 0.5) * 2
    rough = (low_noise(h, w, s * 0.7, 9) - 0.5) * 0.25
    gouge = np.clip((g - 0.18) / 0.62, 0, 1)
    white = np.clip((gouge + rough - d) / 0.08 + 0.5, 0, 1)
    white = np.where(g > 0.86, 1.0, white)
    v = white + grain((h, w), p.grain)
    cols, _ = p.pal()
    return gradient_map(v, [cols[0], cols[-1]])


WARHOL = [["#151515", "#E8318A", "#FFE14D"], ["#151515", "#2BB3E6", "#F7931E"],
          ["#151515", "#7AC943", "#FF4F4F"], ["#151515", "#9B5DE5", "#00F5D4"]]


def fx_screenprint(rgb, p):
    h, w = rgb.shape[:2]
    hw, hh = max(1, w // 2), max(1, h // 2)
    small = cv2.resize(rgb, (hw, hh), interpolation=cv2.INTER_AREA)
    gs = blur(prep_tone(small, p), 1.5)
    panels = []
    for i, cols in enumerate(WARHOL):
        c = [hex_rgb(x) for x in cols]
        idx = (gs > 0.33).astype(int) + (gs > 0.62).astype(int)
        pane = np.stack(c)[idx]
        key = blur((gs < 0.3).astype(np.float32), 0.8)
        key = shift(key, 3 + i, 2)                                     # keyline off register
        pane = pane * (1 - 0.85 * key[..., None]) + c[0] * 0.85 * key[..., None]
        panels.append(pane)
    top = np.concatenate(panels[:2], 1)
    bottom = np.concatenate(panels[2:], 1)
    return cv2.resize(np.concatenate([top, bottom], 0), (w, h), interpolation=cv2.INTER_AREA)


# ------------------------------------------------------------------ photo / colour

def fx_neon(rgb, p):
    h, w = rgb.shape[:2]
    s = p.cellsize(3, w)
    sm = bilateral(rgb, 2)
    gx, gy = sobel(blur(lum(sm), s * 0.5))
    mag = np.hypot(gx, gy)
    line = np.clip((mag / (np.percentile(mag, 98) + 1e-6) - 0.25) / 0.35, 0, 1)
    hsv = hsv_from(sm)
    hue = hsv[..., 0]
    grey = hsv[..., 1] < 0.18
    alt = (np.degrees(np.arctan2(gy, gx)) % 180) * 2                   # greys take a hue from edge angle
    hue = np.where(grey, 180 + alt / 360 * 120, hue)
    col = rgb_from_hsv(np.stack([hue, np.ones_like(hue), np.ones_like(hue)], -1))
    glow = line[..., None] * col
    return 0.015 + glow + blur(glow, s * 2) * 1.1 + blur(glow, s * 7) * 0.9 + sm * 0.05


IRONBOW = ["#000014", "#1E0F5A", "#6A0F8E", "#B3216B", "#E8452B", "#F99D1C", "#FFE66D", "#FFFFFF"]


def fx_thermal(rgb, p):
    h, w = rgb.shape[:2]
    g = prep_tone(rgb, p)
    g = blur(g, p.cellsize(2.5, w))
    stops = [hex_rgb(c) for c in (p.colors or IRONBOW)]
    out = gradient_map(g + np.random.default_rng(p.frame).normal(0, 0.012, g.shape).astype(np.float32), stops)
    return out * vignette(h, w, 0.25)


def fx_infrared(rgb, p):
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    veg = np.clip(g - np.maximum(r, b) * 0.6, 0, 1) * 2.2             # foliage glows red, like Aerochrome
    out = np.stack([np.clip(r * 0.35 + g * 0.75 + veg * 0.6, 0, 1),
                    np.clip(r * 0.55 + b * 0.25 - veg * 0.2, 0, 1),
                    np.clip(b * 0.95 + g * 0.1 - veg * 0.25, 0, 1)], -1)
    out = out * out * (3 - 2 * out) * 0.5 + out * 0.5
    return out + grain(rgb.shape[:2], p.grain * 0.5)[..., None]


def fx_film(rgb, p):
    h, w = rgb.shape[:2]
    l = lum(rgb)
    x = rgb * rgb * (3 - 2 * rgb) * 0.6 + rgb * 0.4
    x = 0.04 + 0.92 * x                                                # faded blacks
    x = x + (1 - l)[..., None] * np.array([-0.02, 0.01, 0.03], np.float32) + l[..., None] * np.array([0.03, 0.01, -0.03], np.float32)
    hal = blur(np.clip((l - 0.7) / 0.3, 0, 1), w * 0.01)              # halation round highlights
    x = 1 - (1 - x) * (1 - hal[..., None] * np.array([0.55, 0.15, 0.05], np.float32))
    rng = np.random.default_rng(100 + p.frame)                         # real film grain moves
    gr = blur(rng.normal(0, 1, (h, w)).astype(np.float32), 0.7)
    amt = (p.grain or 0.03) * 1.6 * np.clip(1 - np.abs(l - 0.5) * 1.2, 0.2, 1)
    return (x + (gr * amt)[..., None]) * vignette(h, w, 0.3)


def fx_tiltshift(rgb, p):
    h, w = rgb.shape[:2]
    smax = p.cellsize(10, w)
    b1, b2 = blur(rgb, smax * 0.4), blur(rgb, smax)
    y = np.arange(h, dtype=np.float32)[:, None, None] / h
    wgt = np.clip((np.abs(y - 0.62) - 0.08) / 0.25, 0, 1)
    out = np.where(wgt < 0.5, rgb + (b1 - rgb) * wgt * 2, b1 + (b2 - b1) * (wgt - 0.5) * 2)
    out = saturate(out, 1.4)
    return out * out * (3 - 2 * out) * 0.4 + out * 0.6


def fx_kaleido(rgb, p):
    h, w = rgb.shape[:2]
    n = p.levels or 8
    cx, cy = w / 2, h / 2
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r = np.hypot(xx - cx, yy - cy)
    th = np.arctan2(yy - cy, xx - cx) + np.radians(p.frame * 0.4)
    seg = 2 * np.pi / n
    t = np.mod(th, seg)
    t = np.where(t > seg / 2, seg - t, t)
    return cv2.remap(rgb, (cx + r * np.cos(t)).astype(np.float32), (cy + r * np.sin(t)).astype(np.float32),
                     cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def fx_vhs(rgb, p):
    h, w = rgb.shape[:2]
    rng = np.random.default_rng(500 + p.frame)
    k = max(3, round(p.cellsize(10, w)))
    ycc = cv2.cvtColor(rgb, cv2.COLOR_RGB2YCrCb)
    y, cr, cb = ycc[..., 0], ycc[..., 1], ycc[..., 2]
    cr = np.roll(cv2.blur(cr, (k, 1)), k // 2, axis=1)                 # smeared, late chroma
    cb = np.roll(cv2.blur(cb, (k, 1)), k // 2, axis=1)
    y = y + 0.6 * (y - blur(y, 2))                                     # ringing sharpness
    y = y + rng.normal(0, 0.025, y.shape).astype(np.float32)
    out = cv2.cvtColor(np.stack([y, cr, cb], -1).astype(np.float32), cv2.COLOR_YCrCb2RGB)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    jitter = rng.normal(0, 0.6, (h, 1)).astype(np.float32)
    band_c = (p.frame * 9 + h * 0.8) % h
    band = np.exp(-((yy[:, :1] - band_c) / (h * 0.025)) ** 2)
    off = jitter + band * (np.sin(yy[:, :1] * 0.3) * k * 1.5)
    bottom = (yy[:, :1] > h * 0.965) * rng.uniform(k, 3 * k)          # head-switching noise
    out = cv2.remap(out, (xx + off + bottom).astype(np.float32), yy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    out = out + band[..., None] * 0.12
    out = saturate(out, 0.85) * (0.94 + 0.06 * (np.arange(h) % 2 == 0))[:, None, None]
    return out * vignette(h, w, 0.2)


def fx_pixelsort(rgb, p):
    vertical = abs(p.angle - 90) < 1
    a = np.ascontiguousarray(rgb.transpose(1, 0, 2)) if vertical else rgb
    l = lum(a)
    lo, hi = 0.25, 0.85
    mask = (l > lo) & (l < hi)
    out = a.copy()
    for y in range(a.shape[0]):
        m = np.concatenate([[0], mask[y].astype(np.int8), [0]])
        edges = np.flatnonzero(np.diff(m))
        for s0, e0 in zip(edges[::2], edges[1::2]):
            if e0 - s0 > 2:
                out[y, s0:e0] = a[y, s0:e0][np.argsort(l[y, s0:e0], kind="stable")]
    return out.transpose(1, 0, 2) if vertical else out


# ------------------------------------------------------------------ video-only (use previous frames)

def fx_trails(rgb, p):
    prev = p.state.get("trail")
    if prev is None:
        out = rgb
    elif p.mode == "light":
        out = np.maximum(rgb, prev * p.decay)                          # light painting
    else:
        out = rgb * (1 - p.decay) + prev * p.decay                     # ghost echo
    p.state["trail"] = out
    return out


def fx_longexposure(rgb, p):
    n = p.state.get("lx_n", 0) + 1
    acc = p.state.get("lx_acc", rgb)
    acc = acc + (rgb - acc) / n
    p.state.update(lx_n=n, lx_acc=acc)
    return acc


def fx_slitscan(rgb, p):
    from collections import deque
    h = rgb.shape[0]
    n = p.levels or 48
    buf = p.state.setdefault("slit", deque(maxlen=n))
    buf.append(to_u8(rgb))
    stack = np.stack(buf)
    k = len(buf)
    rows = np.arange(h)
    idx = (k - 1) - np.round(rows / max(1, h - 1) * (k - 1)).astype(int)   # top = now, bottom = older
    return stack[idx, rows].astype(np.float32) / 255


def fx_flowmosh(rgb, p):
    h, w = rgb.shape[:2]
    gray = to_u8(lum(rgb))
    f = 0.25
    small = cv2.resize(gray, (max(8, int(w * f)), max(8, int(h * f))), interpolation=cv2.INTER_AREA)
    prev = p.state.get("mosh_prev")
    out = p.state.get("mosh_out")
    if prev is None or (p.levels and p.frame % p.levels == 0):
        out = rgb                                                      # keyframe
    else:
        flow = cv2.calcOpticalFlowFarneback(prev, small, None, 0.5, 3, 15, 3, 5, 1.2, 0)
        flow = cv2.resize(flow, (w, h), interpolation=cv2.INTER_LINEAR) / f
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        warped = cv2.remap(out, xx - flow[..., 0], yy - flow[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        out = warped * 0.96 + rgb * 0.04                               # old pixels ride the new motion
    p.state.update(mosh_prev=small, mosh_out=out)
    return out


EFFECTS = {
    # print
    "halftone": (fx_halftone, "AM dot screen via Hard Mix (the Photoshop pattern method). --shape dot|square|diamond|line|cross, --angle"),
    "cmyk": (fx_cmyk, "Four-colour process print: C/M/Y/K screens at 15/75/0/45 degrees on paper"),
    "riso": (fx_riso, "Two-ink risograph: shadows in ink A, mids/colour in ink B, misregistration and mottle"),
    "engrave": (fx_engrave, "Banknote engraving: line screen whose lines bend and thicken with tone"),
    "crosshatch": (fx_crosshatch, "Pen crosshatching: line layers switch on as tone darkens"),
    "stipple": (fx_stipple, "Blue-noise stippling: random-looking dots with even spacing"),
    "woodcut": (fx_woodcut, "Woodcut / linocut: black block with white gouges that follow the forms"),
    "screenprint": (fx_screenprint, "Warhol-style 2x2 screenprint panels in four bold colourways"),
    # glyph
    "ascii": (fx_ascii, "Shape-matched ASCII: characters chosen by shape and tone, shaded. --color for source colours"),
    "symbols": (fx_symbols, "Shape-matched geometric symbols (dots, squares, diamonds, bars, slashes)"),
    # paint
    "oil": (fx_oil, "Oil painting: Kuwahara brush patches with paint relief and canvas weave"),
    "watercolor": (fx_watercolor, "Watercolour: transparent washes, bleeding, edge pooling, granulation, paper"),
    "pointillism": (fx_pointillism, "Seurat-style pointillism: jittered dots of saturated colour on canvas"),
    "brush": (fx_brush, "Impressionist strokes that follow the image's edge directions"),
    "sketch": (fx_sketch, "Pencil sketch via colour-dodge of the blurred negative"),
    # graphic
    "comic": (fx_comic, "Pop-art comic: flat colours, Ben-Day dots in mid-tones, black ink outlines"),
    "toon": (fx_toon, "Cel shading: banded light, punchy colour, outlines. --levels = bands"),
    "papercut": (fx_papercut, "Layered cut paper with cast shadows. --levels = layers, --colors = sheets"),
    "stainedglass": (fx_stainedglass, "Stained glass: detail-adaptive cells, glowing glass, lead lines"),
    "lowpoly": (fx_lowpoly, "Low-poly facets: Delaunay triangles on the image's corners"),
    "mosaic": (fx_mosaic, "Tile mosaic with bevelled tesserae and grout"),
    "lego": (fx_lego, "LEGO bricks in the classic colour palette, with studs"),
    "crossstitch": (fx_crossstitch, "Cross-stitch embroidery on aida cloth. --levels = thread colours"),
    "blueprint": (fx_blueprint, "Blueprint: white line drawing on blue drafting grid"),
    "topo": (fx_topo, "Topographic map: contour lines of brightness with tinted elevations"),
    # retro
    "dither": (fx_dither, "1-bit / palette dither. --mode bayer2|bayer4|bayer8|floyd|atkinson"),
    "pixel": (fx_pixel, "Pixel art: block downsample + palette (adaptive, --palette gameboy|pico8 or --colors)"),
    "led": (fx_led, "LED / dot-matrix board: glowing round cells in the source colours"),
    "crt": (fx_crt, "CRT monitor: scanlines, RGB aperture mask, bloom, vignette"),
    "vhs": (fx_vhs, "VHS tape: smeared chroma, ringing, noise, tracking band, head-switching"),
    "glitch": (fx_glitch, "Digital glitch: RGB split and torn slices (changes every video frame)"),
    "pixelsort": (fx_pixelsort, "Pixel sorting: mid-tone runs sorted by brightness. --angle 90 for vertical"),
    # photo
    "duotone": (fx_duotone, "Gradient map through the palette stops, with grain"),
    "film": (fx_film, "Film emulation: faded S-curve, teal/orange split, halation, moving grain"),
    "infrared": (fx_infrared, "Infrared (Aerochrome-like): foliage turns red/pink"),
    "thermal": (fx_thermal, "Thermal camera false colour (ironbow), brightness as heat"),
    "neon": (fx_neon, "Neon: glowing edges in the image's own hues on black"),
    "tiltshift": (fx_tiltshift, "Tilt-shift miniature: focus band, graded blur, toy saturation"),
    "kaleido": (fx_kaleido, "Kaleidoscope mirror. --levels = segments; rotates over video"),
    # video-only
    "trails": (fx_trails, "VIDEO: motion echo trails. --decay 0..1, --mode light for light painting"),
    "slitscan": (fx_slitscan, "VIDEO: slit-scan time warp, each row from a different moment. --levels = frames"),
    "flowmosh": (fx_flowmosh, "VIDEO: datamosh look, old pixels dragged by optical flow. --levels = keyframe gap"),
    "longexposure": (fx_longexposure, "VIDEO: long exposure, running average of all frames"),
}

GROUPS = {
    "print": ["halftone", "cmyk", "riso", "engrave", "crosshatch", "stipple", "woodcut", "screenprint"],
    "glyph": ["ascii", "symbols"],
    "paint": ["oil", "watercolor", "pointillism", "brush", "sketch"],
    "graphic": ["comic", "toon", "papercut", "stainedglass", "lowpoly", "mosaic", "lego", "crossstitch", "blueprint", "topo"],
    "retro": ["dither", "pixel", "led", "crt", "vhs", "glitch", "pixelsort"],
    "photo": ["duotone", "film", "infrared", "thermal", "neon", "tiltshift", "kaleido"],
    "video": ["trails", "slitscan", "flowmosh", "longexposure"],
}
VIDEO_ONLY = set(GROUPS["video"])


def apply(effect: str, rgb_u8: np.ndarray, p: Params) -> np.ndarray:
    fn = EFFECTS[effect][0]
    h, w = rgb_u8.shape[:2]
    p.state["area_scale"] = float(np.sqrt(h * w / (1920 * 1080)))
    return to_u8(fn(rgb_u8.astype(np.float32) / 255, p))


# ------------------------------------------------------------------ I/O

def load_image(path: Path, width: int | None) -> np.ndarray:
    im = Image.open(path).convert("RGB")
    if width and im.width != width:
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    return np.asarray(im)


def probe(path: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height,r_frame_rate", "-of", "json", str(path)],
                       capture_output=True, text=True, check=True)
    s = json.loads(r.stdout)["streams"][0]
    num, den = s["r_frame_rate"].split("/")
    return {"width": int(s["width"]), "height": int(s["height"]), "fps": float(num) / float(den or 1)}


def process_video(src: Path, dst: Path, effect: str, p: Params, width: int | None,
                  start: float | None, duration: float | None, crf: int) -> int:
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        print("ffmpeg/ffprobe not found on PATH (see docs/DEPENDENCIES.md, id ffmpeg)", file=sys.stderr)
        return 3
    info = probe(src)
    w = width or info["width"]
    h = round(info["height"] * w / info["width"])
    w, h = w - w % 2, h - h % 2
    seek = (["-ss", str(start)] if start else []) + (["-t", str(duration)] if duration else [])
    dec = subprocess.Popen(["ffmpeg", "-v", "error", *seek, "-i", str(src), "-vf", f"scale={w}:{h}:flags=lanczos",
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    if dst.suffix.lower() == ".gif":
        enc_args = ["-vf", "split[a][b];[a]palettegen=max_colors=128[p];[b][p]paletteuse=dither=bayer", str(dst)]
        audio = []
    else:
        enc_args = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", str(crf), "-preset", "medium",
                    "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(dst)]
        audio = [*seek, "-i", str(src), "-map", "0:v", "-map", "1:a?"]
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
                            "-r", f"{info['fps']:.6f}", "-i", "-", *audio, *enc_args], stdin=subprocess.PIPE)
    size = w * h * 3
    n = 0
    try:
        while True:
            buf = dec.stdout.read(size)
            if len(buf) < size:
                break
            p.frame = n
            frame = np.frombuffer(buf, np.uint8).reshape(h, w, 3)
            enc.stdin.write(apply(effect, frame, p).tobytes())
            n += 1
            if n % 25 == 0:
                print(f"  {n} frames", file=sys.stderr, flush=True)
    finally:
        enc.stdin.close()
        dec.wait()
        enc.wait()
    if enc.returncode != 0 or n == 0:
        print(f"video encode failed after {n} frames", file=sys.stderr)
        return 1
    print(f"wrote {dst} ({n} frames, {w}x{h}, {info['fps']:.2f} fps)")
    return 0


def contact_sheet(rgb: np.ndarray, base: Params, effects: list[str], tile_w: int = 960) -> np.ndarray:
    """Each effect is rendered at 1920 px wide (how it looks at 1080p), then shrunk to a tile."""
    th = round(rgb.shape[0] * tile_w / rgb.shape[1])
    work_w = 1920
    small = np.asarray(Image.fromarray(rgb).resize((work_w, round(rgb.shape[0] * work_w / rgb.shape[1])), Image.LANCZOS))
    cols = 4
    rows = -(-len(effects) // cols)
    label_h = 44
    sheet = Image.new("RGB", (cols * tile_w, rows * (th + label_h)), (18, 18, 18))
    d = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(26)
    for i, name in enumerate(effects):
        p = Params(**{**base.__dict__, "state": {}})
        if name in ("cmyk", "riso") and base.palette not in ("cmyk", "riso"):
            p.palette = name
        if name == "pixel" and not base.colors:
            p.palette = "pico8"
        tile = np.asarray(Image.fromarray(apply(name, small, p)).resize((tile_w, th), Image.LANCZOS))
        x, y = (i % cols) * tile_w, (i // cols) * (th + label_h)
        sheet.paste(Image.fromarray(tile), (x, y + label_h))
        d.text((x + 14, y + 8), name, font=font, fill=(235, 235, 235))
    return np.asarray(sheet)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", nargs="?", type=Path)
    ap.add_argument("-o", "--output", type=Path)
    ap.add_argument("--effect", choices=sorted(EFFECTS), default="halftone")
    ap.add_argument("--list", action="store_true", help="list effects and palettes")
    ap.add_argument("--sheet", action="store_true", help="render every effect (or --effects) into one contact sheet")
    ap.add_argument("--effects", help="comma list of effects and/or groups for --sheet (default: all image effects)")
    ap.add_argument("--palette", choices=sorted(PALETTES), default="paper")
    ap.add_argument("--colors", help="custom palette, comma hex dark->light, e.g. '#101010,#F0E8D8'")
    ap.add_argument("--bg", choices=["light", "dark"], help="background end of the palette for ink effects")
    ap.add_argument("--cell", type=float, help="cell / dot / character size in output pixels (default scales with width)")
    ap.add_argument("--angle", type=float, default=45.0)
    ap.add_argument("--shape", choices=["dot", "square", "diamond", "line", "cross"], default="dot")
    ap.add_argument("--mode", default="bayer8", help="dither mode: bayer2|bayer4|bayer8|floyd|atkinson")
    ap.add_argument("--levels", type=int, default=0, help="pixel: adaptive palette size (default 16)")
    ap.add_argument("--contrast", type=float, default=0.6, help="local contrast boost before the effect")
    ap.add_argument("--grain", type=float, default=0.03)
    ap.add_argument("--chars", help="ascii: characters to choose from (default: all printable ASCII)")
    ap.add_argument("--font", help="ascii: monospace font file (default: system monospace)")
    ap.add_argument("--color", action="store_true", help="ascii/symbols: glyphs in source colours on black")
    ap.add_argument("--width", type=int, help="resize input to this width first")
    ap.add_argument("--start", type=float, help="video: start time in seconds")
    ap.add_argument("--duration", type=float, help="video: length in seconds")
    ap.add_argument("--crf", type=int, default=18)
    ap.add_argument("--decay", type=float, default=0.8, help="trails: how long echoes last, 0..1")
    ap.add_argument("--force", action="store_true", help="overwrite an existing output")
    a = ap.parse_args(argv)

    if a.list:
        for group, names in GROUPS.items():
            print(f"[{group}]")
            for k in names:
                print(f"  {k:13s} {EFFECTS[k][1]}")
        print("\npalettes:", ", ".join(f"{k} ({v['bg']} bg)" for k, v in PALETTES.items()))
        return 0
    if not a.input or not a.output:
        ap.error("input and --output are required (or use --list)")
    if not a.input.is_file():
        print(f"input not found: {a.input}", file=sys.stderr)
        return 2
    if a.output.exists() and not a.force:
        print(f"output exists: {a.output} (use --force to overwrite)", file=sys.stderr)
        return 2
    a.output.parent.mkdir(parents=True, exist_ok=True)

    p = Params(cell=a.cell, angle=a.angle, shape=a.shape, palette=a.palette,
               colors=[c for c in a.colors.split(",") if c] if a.colors else None, bg=a.bg,
               contrast=a.contrast, grain=a.grain, chars=a.chars, font=a.font, color=a.color,
               mode=a.mode, levels=a.levels, decay=a.decay)
    is_video = a.input.suffix.lower() in VIDEO_EXT
    if a.sheet:
        rgb = load_image(a.input, None) if not is_video else first_frame(a.input, a.start)
        names = []
        for tok in (a.effects.split(",") if a.effects else list(GROUPS)):
            names += GROUPS.get(tok, [tok])
        names = [n for n in dict.fromkeys(names) if n in EFFECTS and n not in VIDEO_ONLY]
        Image.fromarray(contact_sheet(rgb, p, names)).save(a.output)
        print(f"wrote {a.output}")
        return 0
    if a.effect in VIDEO_ONLY and not is_video:
        print(f"{a.effect} needs a video input (it uses earlier frames)", file=sys.stderr)
        return 2
    if is_video:
        return process_video(a.input, a.output, a.effect, p, a.width, a.start, a.duration, a.crf)
    rgb = load_image(a.input, a.width)
    Image.fromarray(apply(a.effect, rgb, p)).save(a.output)
    print(f"wrote {a.output} ({rgb.shape[1]}x{rgb.shape[0]}, {a.effect})")
    return 0


def first_frame(path: Path, start: float | None) -> np.ndarray:
    info = probe(path)
    r = subprocess.run(["ffmpeg", "-v", "error", *(["-ss", str(start)] if start else []), "-i", str(path),
                        "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.uint8).reshape(info["height"], info["width"], 3)


if __name__ == "__main__":
    sys.exit(main())
