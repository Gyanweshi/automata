#!/usr/bin/env python3
"""Lay a real texture (paper, print grain, cloth, dust, creases) over artwork: image or video.

The method, in the order the tool applies it:
  1. blend mode  picked by what should disappear. Light texture -> multiply (its white goes), dark texture ->
                 screen (its black goes), mid-grey texture -> overlay (its grey goes).
  2. normalise   desaturate, then set the texture's neutral tone for that mode, so it adds surface and not a tint.
  3. scale       tile it at a believable size: --tile in pixels, or --art-inches with --texture-inches.

Examples:
    python scripts/texture.py art.png -t paper.jpg -o workspace/x/art-paper.png
    python scripts/texture.py art.png -t paper.jpg -o workspace/x/sheet.png --sheet
    python scripts/texture.py art.png -t paper.jpg -o workspace/x/poster.png --art-inches 18 --texture-inches 8 --coin
    python scripts/texture.py clip.mp4 -t grain.jpg -o workspace/x/clip.mp4 --blend soft-light --strength 0.6

Existing outputs are never overwritten unless --force is given.
Guide: skills/image-compositing-repair/references/texture-overlay.md
"""
from __future__ import annotations

import argparse
import shutil
import subprocess  # nosec B404 - ffmpeg/ffprobe with argument lists
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageOps

VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".webm"}
FAMILY = {"multiply": "darken", "screen": "lighten",
          "overlay": "contrast", "soft-light": "contrast", "hard-light": "contrast", "linear-light": "contrast"}
QUARTER_INCHES = 0.955
VISIBLE_SPREAD = 0.08  # standard deviation a texture needs to read as surface at normal viewing size
LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)


def blend(base: np.ndarray, tex: np.ndarray, mode: str) -> np.ndarray:
    """Standard blend formulas on 0..1 values as stored (the way Photoshop and After Effects do by default)."""
    if mode == "multiply":
        return base * tex
    if mode == "screen":
        return 1 - (1 - base) * (1 - tex)
    if mode == "overlay":
        return np.where(base <= 0.5, 2 * base * tex, 1 - 2 * (1 - base) * (1 - tex))
    if mode == "hard-light":
        return np.where(tex <= 0.5, 2 * base * tex, 1 - 2 * (1 - base) * (1 - tex))
    if mode == "soft-light":
        d = np.where(base <= 0.25, ((16 * base - 12) * base + 4) * base, np.sqrt(base))
        return np.where(tex <= 0.5, base - (1 - 2 * tex) * base * (1 - base), base + (2 * tex - 1) * (d - base))
    if mode == "linear-light":
        return np.clip(base + 2 * tex - 1, 0, 1)
    raise ValueError(f"unknown blend mode {mode!r}")


def pick_blend(tex_grey: np.ndarray, art_grey: np.ndarray) -> tuple[str, str]:
    """(mode, reason). Contrast modes do nothing on pure white or black, so such artwork overrides the texture."""
    tone = float(np.median(tex_grey))
    if tone > 0.7:
        return "multiply", f"light texture (median {tone:.2f}): its white disappears"
    if tone < 0.3:
        return "screen", f"dark texture (median {tone:.2f}): its black disappears"
    if (art_grey > 0.95).mean() > 0.5:
        return "multiply", "mostly white artwork: a contrast mode would not show on it"
    if (art_grey < 0.05).mean() > 0.5:
        return "screen", "mostly black artwork: a contrast mode would not show on it"
    return "overlay", f"mid-grey texture (median {tone:.2f}): its grey disappears"


def normalise(grey: np.ndarray, mode: str, contrast: float = 1.0) -> np.ndarray:
    """Move the texture's resting tone to the value the blend mode ignores: white, black or 50% grey."""
    family = FAMILY[mode]
    if family == "darken":
        out = 1 - (1 - grey / max(float(np.percentile(grey, 90)), 1e-3)) * contrast
    elif family == "lighten":
        black = min(float(np.percentile(grey, 10)), 0.999)
        out = (grey - black) / (1 - black) * contrast
    else:
        median = float(np.clip(np.median(grey), 0.01, 0.99))
        out = 0.5 + (np.clip(grey, 0, 1) ** (np.log(0.5) / np.log(median)) - 0.5) * contrast
    return np.clip(out, 0, 1).astype(np.float32)


def auto_contrast(grey: np.ndarray, mode: str) -> float:
    """Real scans are often too gentle to show: the gain that makes them visible (never below 1, never above 6)."""
    spread = float(normalise(grey, mode).std())
    return float(np.clip(VISIBLE_SPREAD / max(spread, 1e-3), 1, 6))


def level_light(grey: np.ndarray) -> np.ndarray:
    """Remove a scan's uneven lighting (a smooth quadratic fit): repeated, it would show as light and dark bands."""
    y, x = (np.linspace(-1, 1, n, dtype=np.float32) for n in grey.shape)

    def terms(ys, xs):
        yy, xx = np.meshgrid(ys, xs, indexing="ij")
        return np.stack([np.ones_like(xx), xx, yy, xx * yy, xx * xx, yy * yy], axis=-1)

    sy, sx = (max(1, n // 200) for n in grey.shape)
    fit = np.linalg.lstsq(terms(y[::sy], x[::sx]).reshape(-1, 6), grey[::sy, ::sx].ravel(), rcond=None)[0]
    light = terms(y, x) @ fit.astype(np.float32)
    return np.clip(grey - light + float(light.mean()), 0, 1)


def make_seamless(grey: np.ndarray, margin: float = 0.15) -> np.ndarray:
    """Crossfade opposite edges so the tile repeats without a line. The tile gets smaller by the margin."""
    for axis in (0, 1):
        a = np.moveaxis(grey, axis, 0)
        m = max(1, int(a.shape[0] * margin))
        t = (np.arange(m, dtype=np.float32) + 0.5)[:, None] / m
        t = t * t * (3 - 2 * t)
        mean = float(a.mean())
        # Square-root weights keep the grain as strong inside the crossfade as outside it.
        head = mean + (a[:m] - mean) * np.sqrt(t) + (a[-m:] - mean) * np.sqrt(1 - t)
        grey = np.moveaxis(np.concatenate([head, a[m:-m]]), 0, axis)
    return np.clip(grey, 0, 1)


def tile_to(grey: np.ndarray, height: int, width: int, tile_w: int, seamless: bool) -> np.ndarray:
    """Resize the texture to tile_w wide and repeat it over the canvas."""
    size = (tile_w, max(1, round(grey.shape[0] * tile_w / grey.shape[1])))
    tile = np.asarray(Image.fromarray(grey.astype(np.float32)).resize(size, Image.LANCZOS))
    if (tile.shape[0] < height or tile.shape[1] < width) and not seamless:
        tile = make_seamless(level_light(tile))
    reps = (-(-height // tile.shape[0]), -(-width // tile.shape[1]))
    return np.clip(np.tile(tile, reps)[:height, :width], 0, 1)


def composite(art: np.ndarray, layer: np.ndarray, mode: str, strength: float,
              mask: np.ndarray | None = None) -> np.ndarray:
    """art: uint8 RGB. layer: normalised texture, same size. mask: 0..1, where the texture applies."""
    base = art.astype(np.float32) / 255
    amount = strength if mask is None else strength * mask[..., None]
    out = base + (blend(base, layer[..., None], mode) - base) * amount
    return (np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)


def grey_of(rgb: np.ndarray) -> np.ndarray:
    return rgb[..., :3].astype(np.float32) @ LUMA / 255


def open_grey(path: Path) -> np.ndarray:
    im = ImageOps.exif_transpose(Image.open(path))
    if im.mode.startswith("I"):  # 16-bit greyscale scans
        return np.asarray(im).astype(np.float32) / 65535
    return grey_of(np.asarray(im.convert("RGB")))


def with_coin(rgb: np.ndarray, px_per_inch: float) -> np.ndarray:
    """A US quarter drawn at real size: if the grain looks wrong beside it, the texture scale is wrong."""
    im = Image.fromarray(rgb)
    d = max(4, round(QUARTER_INCHES * px_per_inch))
    x, y = im.width - d - d // 3, im.height - d - d // 3
    draw = ImageDraw.Draw(im)
    draw.ellipse([x, y, x + d, y + d], fill=(176, 178, 180), outline=(70, 72, 74), width=max(1, d // 40))
    draw.text((x + d / 2, y + d / 2), "25c", fill=(60, 62, 64), anchor="mm", font_size=max(8, d // 4))
    return np.asarray(im)


def sheet(art: np.ndarray, grey: np.ndarray, contrast: float | None, strength: float) -> np.ndarray:
    """Untouched artwork, then each blend mode with the texture normalised for it."""
    h, w = art.shape[:2]
    bar = max(24, w // 24)
    cells = [("original", art)] + [(m, composite(art, normalise(grey, m, contrast or auto_contrast(grey, m)), m,
                                                 strength))
                                   for m in ("multiply", "screen", "overlay", "soft-light", "linear-light")]
    out = Image.new("RGB", (w * 3, (h + bar) * 2), (24, 24, 24))
    draw = ImageDraw.Draw(out)
    for i, (name, im) in enumerate(cells):
        x, y = (i % 3) * w, (i // 3) * (h + bar)
        out.paste(Image.fromarray(im), (x, y + bar))
        draw.text((x + bar // 3, y + bar / 2), name, fill="white", anchor="lm", font_size=bar * 0.6)
    return np.asarray(out)


def first_frame(path: Path) -> np.ndarray:
    size = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",  # nosec B603 B607
                           "stream=width,height", "-of", "csv=p=0:s=x", str(path)],
                          capture_output=True, text=True, check=True).stdout.strip().strip("x")
    w, h = (int(v) for v in size.split("x")[:2])
    raw = subprocess.run(["ffmpeg", "-v", "error", "-noautorotate", "-i", str(path), "-frames:v", "1",  # nosec
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw[:w * h * 3], np.uint8).reshape(h, w, 3)


def run_video(src: Path, dst: Path, shape: tuple[int, int], fn, crf: int) -> int:
    """Texture every frame; the texture holds still and the audio is copied."""
    h, w = shape
    fps = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",  # nosec B603 B607
                          "stream=r_frame_rate", "-of", "csv=p=0", str(src)],
                         capture_output=True, text=True, check=True).stdout.strip().strip(",")
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-noautorotate", "-i", str(src), "-r", fps,  # nosec B603 B607
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",  # nosec B603 B607
                            "-s", f"{w}x{h}", "-r", fps, "-i", "-", "-i", str(src), "-map", "0:v", "-map", "1:a?",
                            "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                            "-crf", str(crf), "-c:a", "copy", "-movflags", "+faststart", str(dst)],
                           stdin=subprocess.PIPE)
    frames, size = 0, w * h * 3
    try:
        while len(buf := dec.stdout.read(size)) == size:
            enc.stdin.write(fn(np.frombuffer(buf, np.uint8).reshape(h, w, 3)).tobytes())
            frames += 1
    finally:
        enc.stdin.close()
        dec.wait()
        enc.wait()
    if dec.returncode or enc.returncode or not frames:
        print(f"video failed after {frames} frames", file=sys.stderr)
        return 1
    print(f"wrote {dst} ({frames} frames, {w}x{h})")
    return 0


def parse_args(argv=None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", type=Path, help="artwork: image or video")
    ap.add_argument("-t", "--texture", type=Path, required=True, help="texture image, ideally a flat, evenly lit scan")
    ap.add_argument("-o", "--output", type=Path, required=True)
    ap.add_argument("--blend", choices=["auto", *FAMILY], default="auto")
    ap.add_argument("--strength", type=float, default=0.8, help="layer opacity, 0 to 1")
    ap.add_argument("--contrast", type=float, help="texture contrast around its neutral tone (default: automatic)")
    ap.add_argument("--tile", type=int, help="texture width in artwork pixels (default: its own pixel size)")
    ap.add_argument("--art-inches", type=float, help="width of the artwork as a real object")
    ap.add_argument("--texture-inches", type=float, help="width of the real surface in the texture file")
    ap.add_argument("--seamless", action="store_true", help="the texture already repeats: skip the edge crossfade")
    ap.add_argument("--mask", type=Path, help="white = textured, black = left alone (logos, faces, small type)")
    ap.add_argument("--coin", action="store_true", help="also write OUTPUT-coin.png with a real-size quarter on it")
    ap.add_argument("--sheet", action="store_true", help="write a comparison of the blend modes instead")
    ap.add_argument("--crf", type=int, default=16)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args(argv)
    if bool(args.art_inches) != bool(args.texture_inches):
        ap.error("--art-inches and --texture-inches go together")
    if args.art_inches and args.tile:
        ap.error("use --tile or the inches pair, not both")
    if args.coin and not args.art_inches:
        ap.error("--coin needs --art-inches and --texture-inches")
    if not 0 <= args.strength <= 1:
        ap.error("--strength is 0 to 1")
    if any(v is not None and v <= 0 for v in (args.tile, args.art_inches, args.texture_inches, args.contrast)):
        ap.error("sizes and --contrast must be above 0")
    return args


def main(argv=None) -> int:
    args = parse_args(argv)
    is_video = args.input.suffix.lower() in VIDEO_EXT
    coin_path = args.output.with_name(f"{args.output.stem}-coin.png")
    for path in (args.input, args.texture, *([args.mask] if args.mask else [])):
        if not path.is_file():
            print(f"not found: {path}", file=sys.stderr)
            return 2
    if args.output.resolve() in (args.input.resolve(), args.texture.resolve()):
        print("the output must not replace the artwork or the texture", file=sys.stderr)
        return 2
    for path in (args.output, *([coin_path] if args.coin else [])):
        if path.exists() and not args.force:
            print(f"{path} exists; add --force to replace it", file=sys.stderr)
            return 2
    if is_video and not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        print("ffmpeg/ffprobe not found on PATH (see docs/DEPENDENCIES.md, id ffmpeg)", file=sys.stderr)
        return 3

    alpha, save = None, {}
    if is_video:
        art = first_frame(args.input)
    else:
        im = ImageOps.exif_transpose(Image.open(args.input))
        if im.mode in ("RGB", "RGBA") and im.info.get("icc_profile"):
            save["icc_profile"] = im.info["icc_profile"]
        if im.info.get("dpi"):
            save["dpi"] = im.info["dpi"]
        if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info:
            im = im.convert("RGBA")
            alpha = im.getchannel("A")
        art = np.asarray(im.convert("RGB"))
    h, w = art.shape[:2]

    raw = open_grey(args.texture)
    tile_w = args.tile or raw.shape[1]
    if args.art_inches:
        tile_w = max(1, round(w * args.texture_inches / args.art_inches))
    if tile_w > raw.shape[1] * 1.25:
        print(f"warning: texture enlarged {tile_w / raw.shape[1]:.1f}x, so its grain will look soft and too large; "
              "use a bigger scan or a smaller tile", file=sys.stderr)
    grey = tile_to(raw, h, w, tile_w, args.seamless)
    auto, reason = pick_blend(raw, grey_of(art))

    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.sheet:
        Image.fromarray(sheet(art, grey, args.contrast, args.strength)).save(args.output)
        print(f"wrote {args.output} (auto would pick {auto}: {reason})")
        return 0

    mode, why = (auto, reason) if args.blend == "auto" else (args.blend, "chosen")
    contrast = args.contrast or auto_contrast(grey, mode)
    layer = normalise(grey, mode, contrast)
    mask = None
    if args.mask:
        mask = np.asarray(Image.open(args.mask).convert("L").resize((w, h), Image.LANCZOS), np.float32) / 255
    out = composite(art, layer, mode, args.strength, mask)
    before, after = grey_of(art), grey_of(out)
    change = float(np.abs(after - before).mean()) * 100
    print(f"blend {mode} ({why}); tile {tile_w}px on {w}px artwork; contrast {contrast:.1f}; "
          f"overall brightness {float(after.mean() - before.mean()) * 100:+.1f}%, average pixel change {change:.1f}%")
    if change < 0.5:
        print("warning: the texture barely shows; raise --contrast or try another --blend", file=sys.stderr)
    if args.coin:
        Image.fromarray(with_coin(out, w / args.art_inches)).save(coin_path)
        print(f"wrote {coin_path} (scale check only, not for delivery)")
    if is_video:
        return run_video(args.input, args.output, (h, w),
                         lambda frame: composite(frame, layer, mode, args.strength, mask), args.crf)
    result = Image.fromarray(out)
    if args.output.suffix.lower() in (".jpg", ".jpeg"):
        save.update(quality=95, subsampling=0)
        if alpha is not None:
            print("warning: JPEG has no transparency; use PNG to keep it", file=sys.stderr)
    elif alpha is not None:
        result.putalpha(alpha)
    result.save(args.output, **save)
    print(f"wrote {args.output} ({w}x{h})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
