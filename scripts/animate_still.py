#!/usr/bin/env python3
"""Bring a still image to life as a cut-out parallax animation (vertical and/or horizontal video).

The subject is cut out, the background behind it is rebuilt, the background is split into depth
slices for parallax, the subject can be rigged at joints (limbs, polygon parts), and a camera moves
through the scene: wide, close-ups, pull back, and an optional exit where the subject leaves the frame.
Everything is local and free. Two optional open models make it work on any image:
ISNet (subject cut-out) and Depth Anything V2 Small (depth), both run with onnxruntime.

    python scripts/animate_still.py models install            # once per machine (~280 MB)
    python scripts/animate_still.py setup IMAGE --out workspace/<project>/animate/<run>
    #  -> edit <run>/scene.json using <run>/guide.png (coordinates, parts, pivots, camera targets)
    python scripts/animate_still.py render <run> --orient both --preview          # fast check
    python scripts/animate_still.py render <run> --orient both                    # final, motion blur

Guide: skills/animate-still/SKILL.md
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import multiprocessing as mp
import os
import shutil
import subprocess  # nosec B404 - ffmpeg only, argument lists
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _rerun_in_venv() -> None:
    """Started by a Python without OpenCV (e.g. the system one): rerun under the repo venv Python."""
    venv = ROOT / ".venv"
    venv_python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if os.environ.get("ANIMATE_STILL_IN_VENV") or not venv_python.is_file() or \
            Path(sys.prefix).resolve() == venv.resolve():
        raise SystemExit("animate_still needs opencv-python and numpy: run it with the repo venv Python "
                         "(.venv/Scripts/python.exe on Windows, .venv/bin/python elsewhere)")
    env = dict(os.environ, ANIMATE_STILL_IN_VENV="1")
    raise SystemExit(subprocess.call([str(venv_python), str(Path(__file__).resolve()), *sys.argv[1:]], env=env))  # nosec B603


try:
    import cv2
    import numpy as np
except ImportError:
    _rerun_in_venv()

cv2.setNumThreads(1)

# ------------------------------------------------------------------ models
MODELS = {
    "isnet": {
        "file": "isnet-general-use.onnx",
        "url": "https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx",
        "sha256": "60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a",
        "purpose": "subject cut-out (ISNet general use, Apache-2.0)",
    },
    "depth": {
        "file": "depth-anything-v2-small.onnx",
        "url": "https://huggingface.co/onnx-community/depth-anything-v2-small/resolve/main/onnx/model.onnx",
        "sha256": "afb6a5c28f3b6bf1618c6e43f02073ef9dfdc70e937502d51603e57b0a1df10c",
        "purpose": "depth for parallax (Depth Anything V2 Small, Apache-2.0)",
    },
}


def model_dir() -> Path:
    env = os.environ.get("AUTOMATA_MODEL_DIR")
    return Path(env) if env else Path.home() / ".cache" / "automata" / "animate-still"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def model_path(key: str) -> Path | None:
    p = model_dir() / MODELS[key]["file"]
    return p if p.is_file() else None


def cmd_models(args) -> int:
    d = model_dir()
    if args.action == "install":
        d.mkdir(parents=True, exist_ok=True)
        for key, m in MODELS.items():
            p = d / m["file"]
            if p.is_file() and sha256(p) == m["sha256"]:
                print(f"ok      {key}: {p}")
                continue
            print(f"fetch   {key}: {m['url']}")
            tmp = p.with_suffix(".part")
            req = urllib.request.Request(m["url"], headers={"User-Agent": "automata-animate-still"})
            with urllib.request.urlopen(req) as r, open(tmp, "wb") as f:  # nosec B310 - pinned https URLs
                shutil.copyfileobj(r, f)
            if sha256(tmp) != m["sha256"]:
                tmp.unlink()
                print(f"FAILED  {key}: checksum mismatch", file=sys.stderr)
                return 1
            tmp.replace(p)
            print(f"ok      {key}: {p}")
        return 0
    bad = 0
    for key, m in MODELS.items():
        p = d / m["file"]
        state = "ok" if p.is_file() and (args.quick or sha256(p) == m["sha256"]) else "missing"
        bad += state != "ok"
        print(f"{state:8}{key}: {m['purpose']} ({p})")
    try:
        import onnxruntime  # noqa: F401
    except ImportError:
        print("missing onnxruntime (repo .venv)"); bad += 1
    if bad:
        print("Without the models, setup falls back to GrabCut and a bottom-is-near depth ramp. "
              "Install: python scripts/animate_still.py models install")
    return 1 if bad else 0


def ort_session(key: str):
    p = model_path(key)
    if p is None:
        return None
    try:
        import onnxruntime as ort
    except ImportError:
        return None
    return ort.InferenceSession(str(p), providers=["CPUExecutionProvider"])


def segment_isnet(rgb: np.ndarray) -> np.ndarray | None:
    s = ort_session("isnet")
    if s is None:
        return None
    h, w = rgb.shape[:2]
    x = cv2.resize(rgb, (1024, 1024), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0 - 0.5
    out = s.run(None, {s.get_inputs()[0].name: x.transpose(2, 0, 1)[None]})[0][0, 0]
    out = (out - out.min()) / max(out.max() - out.min(), 1e-6)
    return cv2.resize(out, (w, h), interpolation=cv2.INTER_LINEAR)


def depth_model(rgb: np.ndarray) -> np.ndarray | None:
    s = ort_session("depth")
    if s is None:
        return None
    h, w = rgb.shape[:2]
    sc = 518 / min(h, w)
    th, tw = max(14, round(h * sc / 14) * 14), max(14, round(w * sc / 14) * 14)
    x = cv2.resize(rgb, (tw, th), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
    x = (x - np.array([0.485, 0.456, 0.406], np.float32)) / np.array([0.229, 0.224, 0.225], np.float32)
    d = s.run(None, {s.get_inputs()[0].name: x.transpose(2, 0, 1)[None]})[0][0]
    d = cv2.resize(d.astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
    lo, hi = np.percentile(d, 2), np.percentile(d, 98)
    return np.clip((d - lo) / max(hi - lo, 1e-6), 0, 1)          # 1 = near


# ------------------------------------------------------------------ setup
def grabcut_mask(bgr: np.ndarray, box) -> np.ndarray:
    h, w = bgr.shape[:2]
    sc = min(1.0, 1200 / max(h, w))
    small = cv2.resize(bgr, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA)
    if box is None:
        box = (int(w * 0.12), int(h * 0.08), int(w * 0.88), int(h * 0.95))
    r = tuple(int(v * sc) for v in (box[0], box[1], box[2] - box[0], box[3] - box[1]))
    m = np.zeros(small.shape[:2], np.uint8)
    cv2.grabCut(small, m, r, np.zeros((1, 65)), np.zeros((1, 65)), 6, cv2.GC_INIT_WITH_RECT)
    fg = np.isin(m, (cv2.GC_FGD, cv2.GC_PR_FGD)).astype(np.float32)
    return cv2.resize(fg, (w, h), interpolation=cv2.INTER_LINEAR)


def clean_alpha(a: np.ndarray, box=None) -> np.ndarray:
    """Keep the main subject: components that are large or inside the box; fill holes."""
    hard = (a > 0.5).astype(np.uint8)
    n, lbl, st, _ = cv2.connectedComponentsWithStats(hard)
    if n <= 1:
        return a
    keep = np.zeros_like(hard)
    big = st[1:, 4].max()
    for i in range(1, n):
        x, y, w, h, area = st[i]
        inside = box is not None and x >= box[0] and y >= box[1] and x + w <= box[2] and y + h <= box[3]
        if area >= 0.12 * big or (inside and area > 0.01 * big):
            keep[lbl == i] = 1
    ff = keep.copy() * 255
    cv2.floodFill(ff, np.zeros((ff.shape[0] + 2, ff.shape[1] + 2), np.uint8), (0, 0), 255)
    holes = (ff == 0)
    zone = cv2.dilate(keep, np.ones((5, 5), np.uint8)) > 0
    out = np.where(zone, a, 0).astype(np.float32)
    out[holes] = np.maximum(out[holes], 1.0)
    out[keep > 0] = np.maximum(out[keep > 0], np.clip(a[keep > 0] * 1.4, 0, 1))
    return out


def rebuild_plate(bgr: np.ndarray, hole: np.ndarray) -> np.ndarray:
    """Fill the area behind the subject: low-res Telea inpaint for structure + the image's own grain."""
    h, w = bgr.shape[:2]
    sc = min(1.0, 700 / max(h, w))
    small = cv2.resize(bgr, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA)
    hs = cv2.resize(hole.astype(np.uint8) * 255, (small.shape[1], small.shape[0])) > 0
    hs = cv2.dilate(hs.astype(np.uint8), np.ones((3, 3), np.uint8))
    filled = cv2.inpaint(small, hs, max(3, int(12 * sc * max(h, w) / 700)), cv2.INPAINT_TELEA)
    filled = cv2.GaussianBlur(filled, (0, 0), 1.2)
    big = cv2.resize(filled, (w, h), interpolation=cv2.INTER_CUBIC).astype(np.float32)
    f = bgr.astype(np.float32)
    hp = f - cv2.GaussianBlur(f, (0, 0), 3)
    known = ~hole
    ys, xs = np.where(known[::32, ::32])
    rng = np.random.default_rng(3)
    t = 256
    patch = None
    for _ in range(400):
        i = rng.integers(len(ys)); y, x = ys[i] * 32, xs[i] * 32
        if y + t < h and x + t < w and known[y:y + t, x:x + t].all():
            patch = hp[y:y + t, x:x + t]; break
    if patch is not None:
        p2 = np.concatenate([patch, patch[:, ::-1]], 1); p2 = np.concatenate([p2, p2[::-1]], 0)
        big += np.tile(p2, (h // (2 * t) + 1, w // (2 * t) + 1, 1))[:h, :w] * 0.8
    soft = cv2.GaussianBlur(hole.astype(np.float32), (0, 0), 2.0)[..., None]
    return np.clip(f * (1 - soft) + big * soft, 0, 255).astype(np.uint8)


def default_scene(W, H, bbox, have_depth) -> dict:
    x0, y0, x1, y1 = bbox
    return {
        "version": 1,
        "duration": 12.0,
        "fps": 30,
        "subject": {
            "bbox": [x0, y0, x1, y1],
            "pivot": [round((x0 + x1) / 2), y1],
            "bob": [0.006, 0.009],
            "sway_deg": 0.9,
            "flutter": None,
        },
        "parts": [],
        "camera": [
            {"t": 0.0, "target": "wide", "zoom": 1.0},
            {"t": 1.6, "target": "wide", "zoom": 1.05},
            {"t": 2.9, "target": "subject_top", "zoom": 1.0},
            {"t": 4.0, "target": "subject_top", "zoom": 1.06},
            {"t": 5.2, "target": "subject_bottom", "zoom": 1.0},
            {"t": 6.0, "target": "subject_bottom", "zoom": 1.04},
            {"t": 7.2, "target": "wide", "zoom": 1.0},
            {"t": 12.0, "target": "wide", "zoom": 1.05},
        ],
        "exit": None,
        "background": {"depth": "model" if have_depth else "ramp", "slices": 6, "parallax": [0.12, 0.8],
                       "edge_trim": 0.02},
        "extras": {"particles": "none", "particle_count": 70, "particle_color": [236, 228, 214], "clouds": []},
        "_help": {
            "units": "Points are image pixels in layers/source.png (see guide.png). bob is a fraction of subject "
                     "height. parallax = [far, near] movement factor of the background relative to the subject (1.0). "
                     "edge_trim drops this fraction of each edge (scan borders) before the frame is widened by mirroring.",
            "camera.target": "wide | subject | subject_top | subject_bottom | [x, y, frame_height_px]; "
                             "offset [dx, dy] px optional; keys ease in and out",
            "parts": "limb: {name, pivot, tip, width, swing_deg, cycles, phase, flutter, z: front|back, "
                     "parent: body|root} or polygon part: {name, pivot, polygon: [[x,y],...], ...}",
            "subject.flutter": "{y_range: [y0, y1], amp: px, wavelength: px, cycles} waves the body sideways",
            "exit": "{at: s, duration: s, direction: left|right|up|down|[dx,dy], drop: 0..1, tilt_deg} "
                    "the subject leaves the frame; speed adapts to each frame shape",
            "extras.particles": "none | snow | dust; clouds: [{start, end, y (0..1), size (0..1), alpha}]",
        },
    }


def cmd_setup(args) -> int:
    src = Path(args.image)
    out = Path(args.out)
    if (out / "scene.json").exists() and not args.force:
        print(f"{out}/scene.json exists; pass --force to rebuild the layers (scene.json is kept).")
        return 1
    (out / "layers").mkdir(parents=True, exist_ok=True)
    bgr = cv2.imread(str(src), cv2.IMREAD_COLOR)
    if bgr is None:
        print(f"Cannot read {src}", file=sys.stderr); return 1
    sc = min(1.0, args.max_side / max(bgr.shape[:2]))
    if sc < 1:
        bgr = cv2.resize(bgr, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA)
    H, W = bgr.shape[:2]
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    box = [int(float(v) * sc) for v in args.subject_box.split(",")] if args.subject_box else None
    # subject
    if args.mask:
        m = cv2.imread(args.mask, cv2.IMREAD_UNCHANGED)
        m = m[..., 3] if m.ndim == 3 and m.shape[2] == 4 else (cv2.cvtColor(m, cv2.COLOR_BGR2GRAY) if m.ndim == 3 else m)
        alpha = cv2.resize(m, (W, H)).astype(np.float32) / 255.0; how = "supplied mask"
    else:
        alpha = segment_isnet(rgb); how = "ISNet"
        if alpha is None:
            alpha = grabcut_mask(bgr, box); how = "GrabCut (install the models for better cut-outs)"
        if box is not None:
            keep = np.zeros_like(alpha); keep[box[1]:box[3], box[0]:box[2]] = 1
            alpha = alpha * cv2.GaussianBlur(keep, (0, 0), 8)
    for eb in args.exclude_box or []:
        x0, y0, x1, y1 = [int(float(v) * sc) for v in eb.split(",")]
        drop = np.zeros_like(alpha); drop[y0:y1, x0:x1] = 1
        alpha = alpha * (1 - cv2.GaussianBlur(drop, (0, 0), 3))
    alpha = clean_alpha(alpha, box)
    ys, xs = np.where(alpha > 0.5)
    if len(xs) < 0.005 * W * H:
        cv2.imwrite(str(out / "layers/source.png"), bgr)
        print("No clear main subject found (busy scene or no foreground figure). Pass --subject-box x0,y0,x1,y1 "
              "around the figure, or --mask with a cut-out.", file=sys.stderr)
        return 1
    bbox = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
    # background
    hole = cv2.dilate((alpha > 0.08).astype(np.uint8), np.ones((15, 15), np.uint8)) > 0
    if args.plate:
        plate = cv2.resize(cv2.imread(args.plate, cv2.IMREAD_COLOR), (W, H)); phow = "supplied plate"
    else:
        plate = rebuild_plate(bgr, hole); phow = "rebuilt (Telea + grain)"
    d = depth_model(cv2.cvtColor(plate, cv2.COLOR_BGR2RGB)); dhow = "Depth Anything V2"
    if d is None:
        d = np.tile(np.linspace(0, 1, H, dtype=np.float32)[:, None], (1, W)); dhow = "ramp (bottom = near)"
    cv2.imwrite(str(out / "layers/source.png"), bgr)
    cv2.imwrite(str(out / "layers/plate.png"), plate)
    cv2.imwrite(str(out / "layers/subject.png"), np.dstack([bgr, (alpha * 255).astype(np.uint8)]))
    cv2.imwrite(str(out / "layers/depth.png"), (d * 65535).astype(np.uint16))
    sp = out / "scene.json"
    if not sp.exists():
        scene = default_scene(W, H, bbox, dhow != "ramp (bottom = near)")
    else:                       # keep the user's edits; refresh what the new cut-out decides
        scene = json.loads(sp.read_text(encoding="utf-8"))
        old = scene["subject"]["bbox"]
        if scene["subject"].get("pivot") == [round((old[0] + old[2]) / 2), old[3]]:
            scene["subject"]["pivot"] = [round((bbox[0] + bbox[2]) / 2), bbox[3]]
        scene["subject"]["bbox"] = bbox
    scene["source"] = {"image": str(src), "work_size": [W, H], "scale_from_source": sc}
    sp.write_text(json.dumps(scene, indent=1), encoding="utf-8")
    draw_guide(out)
    print(f"subject: {how}; bbox {bbox}\nbackground: {phow}\ndepth: {dhow}\n"
          f"wrote {out}/layers, {sp}, {out}/guide.png")
    return 0


def draw_guide(run: Path):
    scene = json.loads((run / "scene.json").read_text(encoding="utf-8"))
    bgr = cv2.imread(str(run / "layers/source.png"))
    sub = cv2.imread(str(run / "layers/subject.png"), cv2.IMREAD_UNCHANGED)
    H, W = bgr.shape[:2]
    g = (bgr.astype(np.float32) * 0.55 + 255 * 0.45).astype(np.uint8)
    a = sub[..., 3:4].astype(np.float32) / 255
    g = (g * (1 - a) + bgr * a).astype(np.uint8)
    lw = max(1, round(max(W, H) / 900)); fs = max(W, H) / 2200
    step = next(v for v in (25, 50, 100, 200, 250, 500, 1000, 2000, 5000) if max(W, H) / v <= 14)
    for x in range(0, W, step):
        cv2.line(g, (x, 0), (x, H), (200, 200, 200), lw)
        cv2.putText(g, str(x), (x + 4, int(30 * fs * 2)), 0, fs * 1.2, (60, 60, 60), lw, cv2.LINE_AA)
    for y in range(0, H, step):
        cv2.line(g, (0, y), (W, y), (200, 200, 200), lw)
        cv2.putText(g, str(y), (4, y - 6), 0, fs * 1.2, (60, 60, 60), lw, cv2.LINE_AA)
    cs, _ = cv2.findContours((a[..., 0] > 0.5).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(g, cs, -1, (40, 40, 230), lw * 2)
    x0, y0, x1, y1 = scene["subject"]["bbox"]
    cv2.rectangle(g, (x0, y0), (x1, y1), (230, 120, 40), lw)
    cv2.circle(g, tuple(map(int, scene["subject"]["pivot"])), lw * 8, (0, 200, 255), -1)
    for p in scene.get("parts", []):
        m = part_region(p, (H, W)).astype(np.uint8)
        cc, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(g, cc, -1, (30, 170, 30), lw * 2)
        cv2.circle(g, tuple(map(int, p["pivot"])), lw * 7, (30, 170, 30), -1)
        cv2.putText(g, p["name"], (int(p["pivot"][0]) + 10, int(p["pivot"][1]) - 10), 0, fs * 1.3,
                    (20, 120, 20), lw * 2, cv2.LINE_AA)
    cv2.imwrite(str(run / "guide.png"), g)


# ------------------------------------------------------------------ rig helpers
def part_region(p: dict, shape) -> np.ndarray:
    H, W = shape
    if "polygon" in p:
        m = np.zeros((H, W), np.uint8)
        cv2.fillPoly(m, [np.array(p["polygon"], np.int32)], 1)
        return m > 0
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    pv = np.array(p["pivot"], np.float32); d = np.array(p["tip"], np.float32) - pv
    ln = float(np.linalg.norm(d)); d /= ln
    proj = (xx - pv[0]) * d[0] + (yy - pv[1]) * d[1]
    perp = np.abs(-(xx - pv[0]) * d[1] + (yy - pv[1]) * d[0])
    return (proj > 0) & (perp < p.get("width", 0.06 * max(H, W)) / 2) & (proj < ln * 1.25)


def build_pieces(run: Path, scene: dict):
    sub = cv2.imread(str(run / "layers/subject.png"), cv2.IMREAD_UNCHANGED)
    H, W = sub.shape[:2]
    a = sub[..., 3].astype(np.float32) / 255
    ov = max(6, round(0.012 * (scene["subject"]["bbox"][3] - scene["subject"]["bbox"][1])))
    body = a.copy()
    pieces = []
    for p in scene.get("parts", []):
        reg = part_region(p, (H, W))
        grow = cv2.dilate(reg.astype(np.uint8), np.ones((2 * ov + 1,) * 2, np.uint8)) > 0
        shrink = cv2.erode(reg.astype(np.uint8), np.ones((2 * ov + 1,) * 2, np.uint8)) > 0
        pa = a * cv2.GaussianBlur(grow.astype(np.float32), (0, 0), 0.8)
        body = body * (1 - cv2.GaussianBlur(shrink.astype(np.float32), (0, 0), 0.8))
        pieces.append((p, pa))
    out = []
    for p, pa in [({"name": "body", "pivot": scene["subject"]["pivot"]}, body)] + pieces:
        ys, xs = np.where(pa > 0.01)
        if len(xs) == 0:
            continue
        x0, y0 = max(0, xs.min() - 8), max(0, ys.min() - 8)
        x1, y1 = min(W, xs.max() + 9), min(H, ys.max() + 9)
        rgba = np.dstack([sub[y0:y1, x0:x1, :3], (pa[y0:y1, x0:x1] * 255).astype(np.uint8)])
        out.append({"spec": p, "img": rgba, "origin": (int(x0), int(y0))})
    return out


# ------------------------------------------------------------------ rendering
class Layer:
    """Premultiplied RGBA uint8 pyramid."""
    def __init__(self, rgba, origin=(0, 0)):
        f = rgba.astype(np.float32)
        f[..., :3] *= f[..., 3:4] / 255.0
        lv = [np.clip(f + 0.5, 0, 255).astype(np.uint8)]
        while min(lv[-1].shape[:2]) > 192 and len(lv) < 6:
            lv.append(cv2.pyrDown(lv[-1]))
        self.levels, self.origin = lv, origin


def warp(layer: Layer, M: np.ndarray, size) -> np.ndarray:
    M = M.copy(); M[:, 2] += M[:, :2] @ np.array(layer.origin, np.float32)
    scale = math.sqrt(abs(np.linalg.det(M[:, :2])))
    lv = max(0.0, -math.log2(max(scale, 1e-6)) - 0.3)
    l0 = min(int(lv), len(layer.levels) - 1); l1 = min(l0 + 1, len(layer.levels) - 1)
    fr = lv - int(lv) if l1 != l0 else 0.0
    def at(l):
        k = 2 ** l; Ml = M.copy(); Ml[:, :2] *= k
        Ml[:, 2] += M[:, :2] @ np.array([(k - 1) / 2, (k - 1) / 2])
        return cv2.warpAffine(layer.levels[l], Ml, size, flags=cv2.INTER_LINEAR,
                              borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0)).astype(np.float32) / 255
    a = at(l0)
    return a * (1 - fr) + at(l1) * fr if fr > 0.02 else a


def over(dst, src):
    return src + dst * (1 - src[..., 3:4])


def affine(scale, deg, pivot, dest):
    r = math.radians(deg); c, s = math.cos(r) * scale, math.sin(r) * scale
    return np.array([[c, -s, dest[0] - c * pivot[0] + s * pivot[1]],
                     [s, c, dest[1] - s * pivot[0] - c * pivot[1]]], np.float32)


def compose(A, B):
    return (np.vstack([A, [0, 0, 1]]) @ np.vstack([B, [0, 0, 1]]))[:2].astype(np.float32)


def smoother(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * x * (x * (6 * x - 15) + 10)


def make_cloud(seed, w, h):
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), np.float32)
    for k, amp in [(4, 1.0), (8, 0.5), (16, 0.28), (32, 0.14), (64, 0.07)]:
        acc += amp * cv2.resize(rng.random((max(2, h * k // w), k)).astype(np.float32), (w, h),
                                interpolation=cv2.INTER_CUBIC)
    acc = (acc - acc.min()) / (acc.max() - acc.min())
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    ell = np.clip(1 - (((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2), 0, 1)
    a = cv2.GaussianBlur(np.clip((acc * ell ** 0.6 - 0.30) * 8.0, 0, 1), (0, 0), max(1.0, w / 300))
    rgb = np.broadcast_to(np.array([214, 228, 236], np.float32), (h, w, 3)) * (0.94 + 0.06 * acc[..., None])
    return np.dstack([rgb, a[..., None] * 255]).clip(0, 255).astype(np.uint8)


ORIENTS = {"vertical": (1080, 1920), "horizontal": (1920, 1080)}


class Scene:
    def __init__(self, run: Path, orient: str):
        self.run = run
        self.cfg = json.loads((run / "scene.json").read_text(encoding="utf-8"))
        self.orient = orient
        self.Wo, self.Ho = ORIENTS[orient]
        plate = cv2.imread(str(run / "layers/plate.png"))
        depth = cv2.imread(str(run / "layers/depth.png"), cv2.IMREAD_UNCHANGED).astype(np.float32) / 65535
        H, W = plate.shape[:2]
        self.W, self.H = W, H
        s = self.cfg["subject"]
        x0, y0, x1, y1 = s["bbox"]
        self.sh = y1 - y0
        self.scx, self.scy = (x0 + x1) / 2, (y0 + y1) / 2
        # wide frame: largest frame of this aspect inside the image, centred on the subject, holding it
        asp = self.Wo / self.Ho
        fh = min(H, W / asp)
        need = max((y1 - y0) * 1.18, (x1 - x0) * 1.12 / asp)
        fh = max(fh, need) * 0.98
        self.fh = fh
        fw = fh * asp
        ax = min(max(self.scx, fw / 2), W - fw / 2) if fw <= W else W / 2
        ay = min(max(self.scy, fh / 2), H - fh / 2) if fh <= H else H / 2
        self.anchor = (ax, ay)
        self.s0 = self.Ho / fh
        # pad the plate (mirror) so wide frames and camera moves stay covered
        bgc = self.cfg["background"]
        et = int(round(bgc.get("edge_trim", 0.02) * min(W, H)))    # scans and photos often carry a border
        pad = int(max(fw - W, fh - H, 0) / 2 + 0.25 * max(W, H))
        plate = cv2.copyMakeBorder(plate[et:H - et, et:W - et], pad + et, pad + et, pad + et, pad + et,
                                   cv2.BORDER_REFLECT)
        depth = cv2.copyMakeBorder(depth[et:H - et, et:W - et], pad + et, pad + et, pad + et, pad + et,
                                   cv2.BORDER_REFLECT)
        n = int(bgc.get("slices", 6)); far, near = bgc.get("parallax", [0.12, 0.8])
        self.slices = []
        for k in range(n):
            t = k / n
            alpha = np.ones(depth.shape, np.float32) if k == 0 else \
                np.clip((depth - t) / 0.04 + 0.5, 0, 1)
            alpha = cv2.GaussianBlur(alpha, (0, 0), 1.5) if k else alpha
            f = far + (near - far) * (t + 0.5 / n)
            self.slices.append((f, Layer(np.dstack([plate, (alpha * 255).astype(np.uint8)]), (-pad, -pad))))
        self.pieces = [(pc["spec"], pc["img"], pc["origin"]) for pc in build_pieces(run, self.cfg)]
        sa = cv2.imread(str(run / "layers/subject.png"), cv2.IMREAD_UNCHANGED)[..., 3].astype(np.float32)
        def centre_x(r0, r1):                       # where the subject is in these rows (heads lean, feet splay)
            band = sa[int(r0):int(r1)]; w = band.sum(0)
            return float((w * np.arange(band.shape[1])).sum() / w.sum()) if w.sum() > 0 else self.scx
        self.top_x = centre_x(y0, y0 + self.sh * 0.35)
        self.bottom_x = centre_x(y1 - self.sh * 0.35, y1 + 1)
        self.static = {pc[0]["name"]: Layer(pc[1], pc[2]) for pc in self.pieces}
        self.clouds = [Layer(make_cloud(5 + i, 1800, 1000 if i % 2 == 0 else 700))
                       for i in range(len(self.cfg["extras"].get("clouds", [])))]
        self.fps = self.cfg.get("fps", 30); self.dur = float(self.cfg.get("duration", 12))
        self.nf = int(round(self.fps * self.dur))
        self.exit_dist = self._exit_distance()

    # ---- camera
    def target(self, k):
        tg = k.get("target", "wide"); z = float(k.get("zoom", 1.0)); off = k.get("offset", [0, 0])
        x0, y0, x1, y1 = self.cfg["subject"]["bbox"]
        if tg == "wide":
            x, y, fh = *self.anchor, self.fh
        elif tg == "subject":
            x, y, fh = self.scx, self.scy, self.sh * 1.15
        elif tg == "subject_top":
            x, y, fh = self.top_x, y0 + self.sh * 0.2, self.sh * 0.55
        elif tg == "subject_bottom":
            x, y, fh = self.bottom_x, y1 - self.sh * 0.2, self.sh * 0.6
        else:
            x, y, fh = tg
        if tg != "wide":                       # close-ups: keep the frame width sensible on wide outputs
            fh = max(fh, self.sh * 0.35)
        return x + off[0], y + off[1], math.log(self.Ho / fh * z)

    def camera(self, t):
        keys = self.cfg["camera"]
        t = min(max(t, keys[0]["t"]), keys[-1]["t"])
        for a, b in zip(keys, keys[1:]):
            if a["t"] <= t <= b["t"]:
                break
        A, B = self.target(a), self.target(b)
        u = smoother((t - a["t"]) / max(b["t"] - a["t"], 1e-6))
        return A[0] + (B[0] - A[0]) * u, A[1] + (B[1] - A[1]) * u, math.exp(A[2] + (B[2] - A[2]) * u)

    def layer_matrix(self, f, cx, cy, s):
        sl = self.s0 * (1 + (s / self.s0 - 1) * f)
        ax, ay = self.anchor
        lx, ly = ax + (cx - ax) * f, ay + (cy - ay) * f
        return np.array([[sl, 0, self.Wo / 2 - sl * lx], [0, sl, self.Ho / 2 - sl * ly]], np.float32)

    # ---- exit
    def _exit_dir(self):
        e = self.cfg.get("exit") or {}
        d = e.get("direction", "left")
        v = {"left": (-1, 0), "right": (1, 0), "up": (0, -1), "down": (0, 1)}.get(d, d) if isinstance(d, str) else d
        v = np.array(v, np.float32); return v / max(np.linalg.norm(v), 1e-6)

    def _exit_distance(self):
        if not self.cfg.get("exit"):
            return 0.0
        x0, y0, x1, y1 = self.cfg["subject"]["bbox"]
        ax, ay = self.anchor; fw, fh = self.fh * self.Wo / self.Ho, self.fh
        v = self._exit_dir()
        # distance until the whole bbox is past the frame edge in the travel direction (plus margin)
        dx = (ax + fw / 2 - x0) if v[0] > 0 else (x1 - (ax - fw / 2)) if v[0] < 0 else 1e9
        dy = (ay + fh / 2 - y0) if v[1] > 0 else (y1 - (ay - fh / 2)) if v[1] < 0 else 1e9
        dist = min(dx / max(abs(v[0]), 1e-6), dy / max(abs(v[1]), 1e-6))
        return dist * 1.08

    def exit_offset(self, t):
        e = self.cfg.get("exit")
        if not e:
            return np.zeros(2, np.float32), 0.0, True
        u = (t - e["at"]) / e.get("duration", 1.2)
        if u <= 0:
            return np.zeros(2, np.float32), 0.0, True
        v = self._exit_dir(); D = self.exit_dist
        drop = e.get("drop", 0.3)
        uu = min(u, 1.6)
        travel = D * (0.55 * uu + 0.45 * uu * uu)
        off = v * travel + np.array([0, 1], np.float32) * drop * D * uu * uu
        # a horizontal exit with drop must still clear the frame bottom-or-side: keep going after u=1
        tilt = e.get("tilt_deg", 0.0) * min(u, 1.0) ** 1.5
        return off.astype(np.float32), tilt, u < 1.35

    # ---- frame
    def render(self, t):
        Wo, Ho = self.Wo, self.Ho
        cx, cy, s = self.camera(t)
        frame = np.zeros((Ho, Wo, 4), np.float32)
        for f, lay in self.slices:
            frame = over(frame, warp(lay, self.layer_matrix(f, cx, cy, s), (Wo, Ho)))
        Mw = self.layer_matrix(1.0, cx, cy, s)
        sc = self.cfg["subject"]
        T = self.dur
        Wv = lambda k, ph=0.0: math.sin(2 * math.pi * k * t / T + ph)
        bob = np.array([sc["bob"][0] * self.sh * (Wv(1, 0.7) * 0.7 + Wv(3, 0.2) * 0.3),
                        sc["bob"][1] * self.sh * Wv(2)], np.float32)
        off, tilt, visible = self.exit_offset(t)
        root = Mw.copy(); root[:, 2] += Mw[:, :2] @ (bob + off)
        pv = sc["pivot"]
        th_body = sc.get("sway_deg", 0.9) * (Wv(2, 0.4) * 0.75 + Wv(5, 1.1) * 0.25) + tilt
        M_body = compose(root, affine(1, th_body, pv, pv))
        if visible:
            back, front = [], []
            for spec, img, origin in self.pieces:
                if spec["name"] == "body":
                    continue
                ph = spec.get("phase", 0.0); cyc = spec.get("cycles", 3)
                deg = spec.get("swing_deg", 3.0) * (Wv(cyc, ph) * 0.75 + Wv(cyc * 2 + 1, ph * 0.5) * 0.25)
                parent = root if spec.get("parent", "body") == "root" else M_body
                extra_tilt = tilt * 0.2 if spec.get("parent") == "root" else 0.0
                M = compose(parent, affine(1, deg + extra_tilt, spec["pivot"], spec["pivot"]))
                lay = self.flutter_layer(spec, img, origin, t)
                (back if spec.get("z", "front") == "back" else front).append((lay, M))
            for lay, M in back:
                frame = over(frame, warp(lay, M, (Wo, Ho)))
            body = next(pc for pc in self.pieces if pc[0]["name"] == "body")
            frame = over(frame, warp(self.flutter_layer({"name": "body", **({"flutter_body": sc["flutter"]}
                                                                              if sc.get("flutter") else {})},
                                                        body[1], body[2], t), M_body, (Wo, Ho)))
            for lay, M in front:
                frame = over(frame, warp(lay, M, (Wo, Ho)))
        frame = self.extras(frame, t, cx, cy, s)
        out = frame[..., :3] + (1 - frame[..., 3:4]) * 0.5
        return np.clip(out * 255 + 0.5, 0, 255).astype(np.uint8)

    def flutter_layer(self, spec, img, origin, t):
        T = self.dur
        if "flutter_body" in spec:
            fb = spec["flutter_body"]; h, w = img.shape[:2]
            yy, xx = np.mgrid[0:h, 0:w].astype(np.float32); wy = yy + origin[1]
            y0, y1 = fb["y_range"]; mid = (y0 + y1) / 2
            amp = np.interp(wy, [y0, mid, y1 - (y1 - y0) * 0.1, y1], [0, fb["amp"] * 0.6, fb["amp"], 0]).astype(np.float32)
            dx = amp * np.sin(2 * math.pi * wy / fb.get("wavelength", 340) - 2 * math.pi * fb.get("cycles", 24) * t / T)
            img = cv2.remap(img, xx - dx, yy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        elif spec.get("flutter") and "tip" in spec:
            h, w = img.shape[:2]
            yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
            p = np.array(spec["pivot"], np.float32) - origin; tip = np.array(spec["tip"], np.float32) - origin
            d = tip - p; ln = float(np.linalg.norm(d)); d /= ln
            u = np.clip(((xx - p[0]) * d[0] + (yy - p[1]) * d[1]) / ln, 0, 1)
            amp = spec["flutter"] * np.sin(np.pi * np.clip(u / 0.85, 0, 1))
            o = amp * np.sin(2 * math.pi * u * 2.2 - 2 * math.pi * spec.get("flutter_cycles", 30) * t / T)
            img = cv2.remap(img, (xx + o * d[1]).astype(np.float32), (yy - o * d[0]).astype(np.float32),
                            cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        else:
            return self.static[spec["name"]]
        return Layer(img, origin)

    def extras(self, frame, t, cx, cy, s):
        ex = self.cfg["extras"]; Wo, Ho = self.Wo, self.Ho; T = self.dur
        kind = ex.get("particles", "none")
        if kind in ("snow", "dust"):
            rng = np.random.default_rng(11); n = int(ex.get("particle_count", 70))
            wx, wy = Wo + 400, Ho + 400
            x0 = rng.random(n) * wx; y0 = rng.random(n) * wy
            z = rng.uniform(0.5, 1.8, n); laps = rng.integers(2, 6, n)
            ax, ay = self.anchor; zk = (s / self.s0) ** 0.5
            fl = np.zeros((Ho, Wo), np.float32)
            for i in range(n):
                px = (x0[i] - laps[i] * wx * t / T - (cx - ax) * s * z[i] * 0.6) % wx - 200
                drift = 40 * math.sin(t * 2 * math.pi * laps[i] / T + i)
                fall = (wy * t / T * (1 if kind == "dust" else 0))
                py = (y0[i] + drift + fall - (cy - ay) * s * z[i] * 0.6) % wy - 200
                r = max(1, round(2.2 * z[i] * zk * max(Wo, Ho) / 1920 * (1.0 if Ho > Wo else 1.0)))
                L = 9 * z[i] * laps[i] / 3 if kind == "snow" else 0
                cv2.line(fl, (int(px), int(py)), (int(px + L) + 1, int(py - L * 0.12)), 0.85, r, cv2.LINE_AA)
            fl = cv2.GaussianBlur(fl, (0, 0), 1.2)
            col = np.array(ex.get("particle_color", [236, 228, 214])[::-1], np.float32) / 255
            frame = over(frame, np.dstack([fl[..., None] * col, fl]))
        for i, c in enumerate(ex.get("clouds", [])):
            t0, t1 = c["start"], c["end"]
            if not (t0 <= t <= t1):
                continue
            u = smoother((t - t0) / (t1 - t0)) * 0.4 + (t - t0) / (t1 - t0) * 0.6
            lay = self.clouds[i]; ch, cw = lay.levels[0].shape[:2]
            sc = c.get("size", 0.6) * max(Wo, Ho) / cw
            direction = -1 if c.get("direction", "left") == "left" else 1
            cxs = (Wo + cw * sc / 2 - u * (Wo + cw * sc)) if direction < 0 else (-cw * sc / 2 + u * (Wo + cw * sc))
            M = np.array([[sc, 0, cxs - cw * sc / 2], [0, sc, Ho * c.get("y", 0.5) - ch * sc / 2]], np.float32)
            frame = over(frame, warp(lay, M, (Wo, Ho)) * c.get("alpha", 0.9))
        return frame

    def speed(self, i):
        a = self.camera(i / self.fps); b = self.camera((i + 1) / self.fps)
        move = math.hypot(b[0] - a[0], b[1] - a[1]) * a[2] + abs(math.log(b[2] / a[2])) * max(self.Wo, self.Ho) / 2
        oa, _, va = self.exit_offset(i / self.fps); ob, _, _ = self.exit_offset((i + 1) / self.fps)
        return move + (float(np.linalg.norm(ob - oa)) * a[2] if va else 0.0)


SCENE: Scene | None = None


def _frame(job):
    i, sub = job
    sc = SCENE
    if sub <= 1:
        return sc.render(i / sc.fps)
    acc = np.zeros((sc.Ho, sc.Wo, 3), np.float32)
    for k in range(sub):
        acc += sc.render((i + (k / sub - 0.5) * 0.5) / sc.fps)
    return (acc / sub + 0.5).astype(np.uint8)


def render_one(run: Path, orient: str, args) -> Path:
    global SCENE
    SCENE = Scene(run, orient)
    sc = SCENE
    outdir = run / "out"; outdir.mkdir(exist_ok=True)
    tag = "preview_" if args.preview else ""
    W, H = ORIENTS[orient]
    part = f"_{args.start:g}-{args.end:g}s" if args.end else ""
    out = outdir / f"{tag}{run.name}_{orient}_{W}x{H}{part}.mp4"
    if out.exists() and not args.force:
        raise SystemExit(f"{out} exists; pass --force to replace it.")
    i0 = round(args.start * sc.fps); i1 = round(args.end * sc.fps) if args.end else sc.nf
    jobs = [(i, 1 if args.preview else (4 if sc.speed(i) > 6 else 1)) for i in range(i0, i1)]
    if args.stills:
        for tt in args.stills.split(","):
            p = outdir / f"still_{orient}_{float(tt):05.2f}.png"
            cv2.imwrite(str(p), _frame((round(float(tt) * sc.fps), 1)))
            print("still ->", p)
        return outdir
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise SystemExit("ffmpeg not found: python scripts/deps.py install ffmpeg")
    ff = subprocess.Popen([ffmpeg, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",  # nosec B603
                           "-r", str(sc.fps), "-i", "-", "-c:v", "libx264", "-preset", "medium" if args.preview else "slow",
                           "-crf", "20" if args.preview else "16", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                           str(out)], stdin=subprocess.PIPE)
    ctx = mp.get_context("fork") if "fork" in mp.get_all_start_methods() else None
    if ctx and args.workers > 1:
        with ctx.Pool(args.workers) as pool:
            for fr in pool.imap(_frame, jobs, chunksize=2):
                ff.stdin.write(fr.tobytes())
    else:                                            # Windows: spawn would reload layers per worker
        for j in jobs:
            ff.stdin.write(_frame(j).tobytes())
    ff.stdin.close(); ff.wait()
    print(f"{orient}: {out} ({len(jobs)} frames, {sum(j[1] > 1 for j in jobs)} motion-blurred)")
    return out


def cmd_render(args) -> int:
    run = Path(args.run)
    if not (run / "scene.json").is_file():
        print(f"No scene.json in {run}; run setup first.", file=sys.stderr); return 1
    if args.guide:
        draw_guide(run); print(f"guide -> {run / 'guide.png'}"); return 0
    orients = ["vertical", "horizontal"] if args.orient == "both" else [args.orient]
    for o in orients:                                 # one at a time: each loads its own layers
        render_one(run, o, args)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    m = sp.add_parser("models", help="install or check the optional ONNX models")
    m.add_argument("action", choices=["install", "check"]); m.add_argument("--quick", action="store_true",
                                                                          help="check presence only, skip checksums")
    s = sp.add_parser("setup", help="cut out the subject, rebuild the background, estimate depth, write scene.json")
    s.add_argument("image"); s.add_argument("--out", required=True)
    s.add_argument("--subject-box", help="x0,y0,x1,y1 in source pixels: limits the subject to this box")
    s.add_argument("--exclude-box", action="append", help="x0,y0,x1,y1 to remove from the subject "
                   "(things touching the figure); repeat for several")
    s.add_argument("--mask", help="use this subject mask (white = subject, or PNG alpha)")
    s.add_argument("--plate", help="use this clean background plate instead of rebuilding one")
    s.add_argument("--max-side", type=int, default=3600, help="working resolution (long side)")
    s.add_argument("--force", action="store_true")
    r = sp.add_parser("render", help="render vertical and/or horizontal video from a setup folder")
    r.add_argument("run"); r.add_argument("--orient", choices=["vertical", "horizontal", "both"], default="both")
    r.add_argument("--preview", action="store_true", help="no motion blur, quicker encode")
    r.add_argument("--start", type=float, default=0.0); r.add_argument("--end", type=float, default=0.0)
    r.add_argument("--stills", help="comma-separated times: write PNG stills instead of a video")
    r.add_argument("--guide", action="store_true", help="redraw guide.png after editing scene.json")
    r.add_argument("--workers", type=int, default=max(1, min(6, (os.cpu_count() or 2) - 2)))
    r.add_argument("--force", action="store_true")
    args = ap.parse_args(argv)
    return {"models": cmd_models, "setup": cmd_setup, "render": cmd_render}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
