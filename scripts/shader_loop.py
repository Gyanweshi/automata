#!/usr/bin/env python3
"""Free procedural plates and loops from GLSL Studies: sky, clouds, fog, light beams, water, terrain, fur,
fabric, metal, fire, smoke and more, rendered locally on the GPU at no cost.

GLSL Studies (MIT, gokayfem/glsl-studies) is a library of 546 self-contained WebGL2 fragment shaders. Each
one draws a single photoreal or stylized scene from code alone and loops every 3 seconds. This tool pins one
upstream commit, downloads only the shader files (about 10 MB, each checked against its git hash), finds a
study by words, shows a contact sheet, and renders a study to a still or a looping video at any size.

    python scripts/shader_loop.py source install                 # once per machine (~10 MB)
    python scripts/shader_loop.py search fog light beam          # find a study by words
    python scripts/shader_loop.py sheet volumes                  # contact sheet of one collection
    python scripts/shader_loop.py sheet volumes/23 terrain/03    # or of chosen studies
    python scripts/shader_loop.py render volumes/23 --size 1080x1920 --preview         # fast check
    python scripts/shader_loop.py render volumes/23 --size 1080x1920 --seconds 9 --output workspace/<project>/motion/fog.mp4

Use plates as backgrounds, texture plates and atmosphere layers. They are invented scenes: never use one as
a real place, product or landmark. Guide: skills/agency-motion-design/references/shader-plates.md
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess  # nosec B404 - ffmpeg with argument lists only
import sys
import tempfile
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = "gokayfem/glsl-studies"
COMMIT = "7ceba53a22c1a285f1c0860cda59af45d3c054f4"  # pinned; move with dependencies.toml (id glsl-studies)
STUDY_COUNT = 546
# sha256 of the sorted "path blob-sha" lines of the selected studies at COMMIT: proves the file list.
SET_DIGEST = "d1830a1578501ba8f30b9503eefebee8064def1a2fbb24b0a9352c124393ffb5"
# The same proof for the parts used to combine: modules, example hosts, operators, showcases (select_extras).
EXTRA_COUNT = 471
EXTRA_DIGEST = "1a6e3fc1c0774d1778af4742ebb4485270ce2f837b54c6fa0ea01660fae5ac5f"
PREVIEW_URL = f"https://github.com/{REPO}/releases/download/readme-previews-v1/{{collection}}-{{num}}.webp"
LOOP_SECONDS = 3.0  # upstream convention: uTime = elapsed seconds modulo three, seamless with uLoop = 1
STILL_TIME = 1.2    # upstream preview time
UA = {"User-Agent": "automata-shader-loop"}

# Collections whose complete fragments live in animated/ (lib/ holds modules that cannot run alone).
ANIMATED_DIR = {"interfaces", "materials", "sculpt", "volumes"}
# Extra search words per collection, so "fog" finds volumes and "sand" finds granular and terrain.
ALIASES = {
    "volumes": "fog mist haze cloud clouds smoke steam light beam beams god rays shaft atmosphere volumetric sky",
    "terrain": "landscape mountain mountains desert dunes canyon valley river aerial land rock cliff",
    "liquids": "water splash drop droplet ripple fluid pour liquid wave",
    "thermal": "fire flame flames plasma heat ember embers glow combustion",
    "vfx_realistic": "explosion smoke fire muzzle spark sparks vfx",
    "vfx_stylized": "cartoon stylized game vfx magic energy",
    "vfx_palette": "game vfx palette flat retro",
    "vfx_animated": "game vfx choreographed animated",
    "ice": "snow frost glacier frozen winter crystal",
    "fur": "animal fur hair pelt coat fluffy",
    "fibres": "fibre fiber strand thread silk hair",
    "textiles": "fabric cloth knit knitted weave woven wool yarn denim",
    "materials": "material texture surface",
    "metals": "metal metallic steel copper gold brass brushed chrome",
    "minerals": "crystal gem stone rock marble mineral",
    "urban": "concrete pavement paving brick street city architecture",
    "construction": "wood timber joinery masonry brick stone wall",
    "plants": "plant flower foliage nature botanical",
    "leaves": "leaf leaves foliage autumn nature",
    "optics": "lens glass prism optical caustics refraction",
    "ceramics": "ceramic glaze porcelain glass pottery",
    "print": "paper ink print pigment",
    "food": "food culinary",
    "skin": "skin tissue organic",
    "electronics": "circuit chip display screen pcb tech",
    "fungi_marine": "moss coral fungi mushroom marine sea biofilm",
    "mechanical": "gear gears machine mechanical spring bearing",
    "foams": "foam bubble bubbles sponge porous",
    "granular": "sand powder soil dust grain",
    "wear": "rust dirt patina weathered aged grime",
    "animal": "animal scales feather feathers shell",
    "sculpt": "relief carved engraved sculpt",
    "interfaces": "interface boundary",
    "deformation": "dent crease deformation",
}


# ---------------------------------------------------------------- source

def cache_dir() -> Path:
    env = os.environ.get("AUTOMATA_CACHE_DIR")
    base = Path(env) if env else Path.home() / ".cache" / "automata"
    return base / "glsl-studies" / COMMIT[:12]


def fetch(url: str, timeout: int = 60) -> bytes:
    headers = dict(UA)
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token and url.startswith("https://api.github.com/"):
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:  # nosec B310 - fixed https hosts
        return r.read()


def git_blob_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


def select_studies(tree: list[dict]) -> list[dict]:
    """The runnable studies: complete fragments, one per numbered study."""
    out = []
    for item in tree:
        m = re.match(r"^([a-z_]+)/(lib|animated)/(\d\d)_([a-z0-9_]+)\.glsl$", item["path"])
        if not m or item.get("type") != "blob":
            continue
        collection, folder, num, _ = m.groups()
        if num == "00" or (folder == "animated") != (collection in ANIMATED_DIR):
            continue
        out.append(item)
    return sorted(out, key=lambda x: x["path"])


def select_extras(tree: list[dict]) -> list[dict]:
    """Parts for combining: function modules, the example hosts and operators that call them, shared code,
    and the Shader Skills showcases (one function or technique per runnable fragment)."""
    out = []
    for item in tree:
        p = item["path"]
        if item.get("type") != "blob" or not p.endswith(".glsl"):
            continue
        m = re.match(r"^([a-z_]+)/(lib|examples|operators|checks)/", p)
        if (m and (m.group(2) != "lib" or m.group(1) in ANIMATED_DIR)) or p.startswith(("showcases/", "common/")):
            out.append(item)
    return sorted(out, key=lambda x: x["path"])


def set_digest(items: list[dict]) -> str:
    lines = "".join(f"{x['path']} {x['sha']}\n" for x in items)
    return hashlib.sha256(lines.encode()).hexdigest()


def describe(path: str, text: str) -> dict:
    collection, _, fname = path.split("/")
    num, _, stem = Path(fname).stem.partition("_")
    # Credit and licence lines say who wrote the helpers, not what the study shows.
    noise = re.compile(r"credit|hash|hoskins|quilez|narkowicz|aces|filmic|licen[cs]e|copyright|spdx|http|"
                       r"third_party|adapted|^see |^-{3,}|uresolution|world coordinates|scene coordinates|light direction points", re.I)
    notes = []
    for line in text.splitlines()[1:40]:
        s = line.strip()
        if s.startswith("//"):
            body = s.lstrip("/").strip()
            if body and not noise.search(body):
                notes.append(body)
        elif s and not s.startswith(("precision", "#")) and notes:
            break
    uniforms = sorted(set(re.findall(r"uniform\s+\w+\s+(u\w+)", text)))
    return {"id": f"{collection}/{num}", "collection": collection, "num": num, "path": path,
            "name": stem.replace("_", " ").capitalize(), "summary": " ".join(notes)[:300],
            "uniforms": uniforms, "runnable": "#version 300 es" in text and "void main" in text}


FUNC_RE = re.compile(r"^(?:[A-Z]\w*|float|vec[234]|mat[234]|int|bool|void)\s+([a-zA-Z_]\w*)\s*\(([^)]*)\)\s*\{?",
                     re.M)
STRUCT_RE = re.compile(r"^struct\s+(\w+)", re.M)


def header_notes(text: str) -> str:
    noise = re.compile(r"credit|hoskins|quilez|narkowicz|licen[cs]e|copyright|spdx|http|third_party|adapted|"
                       r"^see |^-{3,}|library code", re.I)
    notes = []
    for line in text.splitlines()[:30]:
        s = line.strip()
        if s.startswith("//"):
            body = s.lstrip("/").strip()
            if body and not noise.search(body):
                notes.append(body)
        elif s and not s.startswith(("precision", "#", "uniform", "out ")) and notes:
            break
    return " ".join(notes)[:300]


def describe_part(path: str, text: str, kind: str) -> dict:
    stem = Path(path).stem
    if kind == "showcase":
        _, group, _ = path.split("/")
        first = text.splitlines()[1] if text.count("\n") > 1 else ""
        title = first.lstrip("/ ").split(" | ")[0].strip()
        name = re.sub(r"^(fn|example|mp|world)-(\d+-)?", "", stem).replace("-", " ")
        uses_buffers = bool(re.search(r"texture(?:Lod|Fetch)?\s*\(\s*iChannel", text))
        return {"id": f"showcases/{group}/{stem}", "kind": "showcase", "group": group, "path": path,
                "name": name, "summary": title, "buffers": uses_buffers,
                "runnable": "void main" in text and not uses_buffers}
    return {"id": path[:-5], "kind": "host", "path": path, "name": stem.replace("_", " "),
            "summary": header_notes(text), "functions": sorted({f for f, _ in FUNC_RE.findall(text)})[:40]}


def describe_modules(texts: dict[str, str]) -> list[dict]:
    """Function modules with their public API and the modules each one needs, in assembly order."""
    defined: dict[str, dict[str, str]] = {}
    for path, text in texts.items():
        coll = path.split("/")[0]
        for name, _ in FUNC_RE.findall(text):
            defined.setdefault(coll, {}).setdefault(name, path)
        for name in STRUCT_RE.findall(text):
            defined.setdefault(coll, {}).setdefault(name, path)
    out = []
    for path, text in sorted(texts.items()):
        coll, _, fname = path.split("/")
        num, _, stem = Path(fname).stem.partition("_")
        own = {n for n, _ in FUNC_RE.findall(text)} | set(STRUCT_RE.findall(text))
        body = re.sub(r"//.*", "", text)
        needs = sorted({src for name, src in defined.get(coll, {}).items()
                        if src != path and name not in own and re.search(rf"\b{re.escape(name)}\b", body)})
        out.append({"id": f"{coll}/lib/{num}" + ("_" + stem if num == "00" else ""), "kind": "module",
                    "collection": coll, "num": num, "path": path, "name": stem.replace("_", " "),
                    "summary": header_notes(text), "needs": needs,
                    "api": [f"{n}({a.strip()[:80]})" for n, a in FUNC_RE.findall(text) if not n.startswith("_")][-12:],
                    "structs": STRUCT_RE.findall(text)})
    return out


def module_order(modules: list[dict], chosen: list[dict]) -> list[dict]:
    """Chosen modules plus everything they need, each once, in numeric order (the upstream assembly rule)."""
    by_path = {m["path"]: m for m in modules}
    seen: dict[str, dict] = {}

    def add(m: dict) -> None:
        if m["path"] in seen:
            return
        seen[m["path"]] = m
        for need in m["needs"]:
            add(by_path[need])
    for m in chosen:
        # Upstream rule: every module sits on its collection's 00_common, whether or not it calls it.
        common = by_path.get(f"{m['collection']}/lib/00_common.glsl")
        if common:
            add(common)
        add(m)
    return sorted(seen.values(), key=lambda m: (m["collection"], m["num"], m["path"]))


def cmd_source(args) -> int:
    d = cache_dir()
    index_path = d / "index.json"
    if args.action in ("install", "digest"):
        url = f"https://api.github.com/repos/{REPO}/git/trees/{COMMIT}?recursive=1"
        try:
            tree = json.loads(fetch(url))
        except urllib.error.HTTPError as e:
            hint = (" GitHub limits unsigned requests to 60 an hour per address: set GITHUB_TOKEN (or GH_TOKEN) "
                    "and run it again." if e.code in (403, 429) else "")
            print(f"FAILED  listing {REPO}@{COMMIT[:12]}: HTTP {e.code} {e.reason}.{hint}", file=sys.stderr)
            return 1
        if tree.get("truncated"):
            print("FAILED  upstream tree listing was truncated", file=sys.stderr)
            return 1
        items = select_studies(tree["tree"])
        parts = select_extras(tree["tree"])
        digest, extra_digest = set_digest(items), set_digest(parts)
        if args.action == "digest":  # for moving the pin: paste these lines above
            print(f"STUDY_COUNT = {len(items)}\nSET_DIGEST = \"{digest}\"\n"
                  f"EXTRA_COUNT = {len(parts)}\nEXTRA_DIGEST = \"{extra_digest}\"")
            return 0
        if len(items) != STUDY_COUNT or digest != SET_DIGEST:
            print(f"FAILED  study list does not match the pin ({len(items)} studies, digest {digest})",
                  file=sys.stderr)
            return 1
        if len(parts) != EXTRA_COUNT or extra_digest != EXTRA_DIGEST:
            print(f"FAILED  module list does not match the pin ({len(parts)} files, digest {extra_digest})",
                  file=sys.stderr)
            return 1
        extras = [x for x in tree["tree"] if x["path"] in ("LICENSE", "credit.md", "THIRD_PARTY_NOTICES.md")]

        def get(item: dict) -> tuple[dict, str | None]:
            dest = d / item["path"]
            if dest.is_file() and git_blob_sha(dest.read_bytes()) == item["sha"]:
                return item, None
            try:
                data = fetch(f"https://raw.githubusercontent.com/{REPO}/{COMMIT}/{item['path']}")
            except (urllib.error.URLError, TimeoutError) as e:
                return item, f"download failed: {e}"
            if git_blob_sha(data) != item["sha"]:
                return item, "checksum mismatch"
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            return item, None

        print(f"fetch   {len(items)} studies and {len(parts)} modules, hosts and showcases "
              f"from {REPO}@{COMMIT[:12]} into {d}")
        with ThreadPoolExecutor(8) as pool:
            errors = [(i["path"], e) for i, e in pool.map(get, items + parts + extras) if e]
        for path, err in errors:
            print(f"FAILED  {path}: {err}", file=sys.stderr)
        if errors:
            return 1
        studies = [describe(x["path"], (d / x["path"]).read_text(encoding="utf-8")) for x in items]
        texts = {x["path"]: (d / x["path"]).read_text(encoding="utf-8") for x in parts}
        modules = describe_modules({p: t for p, t in texts.items() if "/lib/" in p})
        hosts = [describe_part(p, t, "host") for p, t in texts.items()
                 if not p.startswith("showcases/") and "/lib/" not in p]
        showcases = [describe_part(p, t, "showcase") for p, t in texts.items() if p.startswith("showcases/")]
        index_path.write_text(json.dumps({"repo": REPO, "commit": COMMIT, "digest": digest,
                                          "extra_digest": extra_digest, "studies": studies, "modules": modules,
                                          "hosts": hosts, "showcases": showcases}, indent=1), encoding="utf-8")
        bad = [s["id"] for s in studies if not s["runnable"]]
        print(f"ok      {len(studies)} studies, {len(modules)} modules, {len(hosts)} hosts, "
              f"{len(showcases)} showcases indexed ({index_path})"
              + (f"; not self-contained: {', '.join(bad)}" if bad else ""))
        return 0
    # check
    if not index_path.is_file():
        print(f"missing glsl-studies source ({d}). Install: python scripts/shader_loop.py source install")
        return 1
    index = json.loads(index_path.read_text(encoding="utf-8"))
    missing = [s["id"] for s in index["studies"] if not (d / s["path"]).is_file()]
    missing += [m["path"] for m in index.get("modules", []) + index.get("showcases", [])
                if not (d / m["path"]).is_file()]
    if (index.get("commit") != COMMIT or missing or len(index["studies"]) != STUDY_COUNT
            or index.get("extra_digest") != EXTRA_DIGEST):
        print(f"stale or incomplete glsl-studies source ({len(missing)} missing). "
              "Re-run: python scripts/shader_loop.py source install")
        return 1
    print(f"ok      glsl-studies {COMMIT[:12]}: {len(index['studies'])} studies, {len(index['modules'])} modules, "
          f"{len(index['showcases'])} showcases ({d})")
    return 0


def load_full_index() -> dict:
    p = cache_dir() / "index.json"
    if not p.is_file():
        sys.exit("glsl-studies is not installed. Run: python scripts/shader_loop.py source install")
    data = json.loads(p.read_text(encoding="utf-8"))
    if "modules" not in data:
        sys.exit("the installed index predates modules and showcases. Run: python scripts/shader_loop.py source install")
    return data


def load_index() -> list[dict]:
    return load_full_index()["studies"]


def find_part(data: dict, key: str, kinds=("module", "showcase", "host")) -> dict:
    """A module (sculpt/23 or sculpt/lib/23), a showcase (showcases/sdf3d/fn-073-sdSphere or sdSphere) or a host
    (sculpt/examples/curved_finish)."""
    key = key.strip().strip("/").removesuffix(".glsl")
    pools = {"module": data["modules"], "showcase": data["showcases"], "host": data["hosts"]}
    m = re.match(r"^([a-z_]+)/(?:lib/)?(\d{1,2})$", key)
    for kind in kinds:
        for part in pools[kind]:
            if m and kind == "module" and part["collection"] == m.group(1) and part["num"] == f"{int(m.group(2)):02d}" \
                    and not part["id"].startswith(f"{m.group(1)}/lib/00"):
                return part
            if key in (part["id"], part["path"][:-5], Path(part["path"]).stem) or (
                    kind == "showcase" and key.lower() == part["name"].replace(" ", "").lower()):
                return part
    sys.exit(f"unknown part {key!r}. Find one with: python scripts/shader_loop.py modules WORDS")


def find(studies: list[dict], key: str) -> dict:
    key = key.strip().strip("/")
    m = re.match(r"^([a-z_]+)/(\d{1,2})$", key)
    if m:
        key = f"{m.group(1)}/{int(m.group(2)):02d}"
    for s in studies:
        if key in (s["id"], s["path"], Path(s["path"]).stem):
            return s
    sys.exit(f"unknown study {key!r}. Find one with: python scripts/shader_loop.py search WORDS")


# ---------------------------------------------------------------- search

def _stem(word: str) -> str:
    word = word.lower()
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def score(study: dict, words: list[str]) -> int:
    name = {_stem(w) for w in re.findall(r"[a-z0-9]+", study["name"].lower())}
    summary = {_stem(w) for w in re.findall(r"[a-z0-9]+", study["summary"].lower())}
    group = {_stem(w) for w in (study["collection"].replace("_", " ") + " "
                                + ALIASES.get(study["collection"], "")).split()}
    total = 0
    for w in map(_stem, words):
        hit = 3 * (w in name) + 2 * (w in summary) + 2 * (w in group)
        if not hit:
            hit = 1 * any(w in t for t in name | summary) if len(w) > 3 else 0
        total += hit
    return total


def search(studies: list[dict], words: list[str], collection: str | None = None, limit: int = 15) -> list[dict]:
    pool = [s for s in studies if not collection or s["collection"] == collection]
    ranked = sorted(((score(s, words), s["id"], s) for s in pool), key=lambda x: (-x[0], x[1]))
    return [s for sc, _, s in ranked if sc > 0][:limit]


def part_score(part: dict, words: list[str]) -> int:
    hay = " ".join([part["name"], part.get("summary", ""), part.get("group", part.get("collection", "")),
                    " ".join(part.get("api", []) or part.get("functions", []))]).lower()
    toks = {_stem(w) for w in re.findall(r"[a-z0-9]+", hay)}
    return sum(3 * (_stem(w) in toks) or (1 if len(w) > 3 and w.lower() in hay else 0) for w in words)


def cmd_modules(args) -> int:
    data = load_full_index()
    pools = {"module": data["modules"], "showcase": data["showcases"], "host": data["hosts"]}
    kinds = [args.kind] if args.kind else ["module", "host", "showcase"]
    if not args.words:
        for kind in kinds:
            groups: dict[str, int] = {}
            for p in pools[kind]:
                g = p.get("collection") or p.get("group") or p["id"].split("/")[0]
                groups[g] = groups.get(g, 0) + 1
            print(f"{kind}s: " + ", ".join(f"{g} {n}" for g, n in sorted(groups.items())))
        return 0
    ranked = sorted(((part_score(p, args.words), p["id"], p) for k in kinds for p in pools[k]),
                    key=lambda x: (-x[0], x[1]))
    hits = [p for sc, _, p in ranked if sc > 0][: args.limit]
    if not hits:
        print("no match; run 'modules' with no words to list the groups")
        return 1
    for p in hits:
        extra = ""
        if p["kind"] == "module":
            extra = f" | needs {', '.join(Path(n).stem for n in p['needs']) or '-'} | {'; '.join(p['api'][-3:])}"
        elif p["kind"] == "showcase" and p["buffers"]:
            extra = " | multipass: needs buffers, not runnable here"
        print(f"{p['kind']:8} {p['id']:44} {p['name']} - {p.get('summary', '')[:90]}{extra}")
    return 0


def cmd_assemble(args) -> int:
    """Concatenate modules (with what they need, in numeric order) and a host into one runnable fragment."""
    data = load_full_index()
    d = cache_dir()
    chosen = [find_part(data, k, ("module",)) for k in args.modules]
    ordered = module_order(data["modules"], chosen)
    pieces = ["#version 300 es", "precision highp float;", "precision highp int;"]
    pieces += [f"#define {x.replace('=', ' ', 1)}" for x in args.define or []]
    for m in ordered:
        pieces.append(f"// ---- {m['path']} (glsl-studies {COMMIT[:12]}, MIT)\n" + (d / m["path"]).read_text(encoding="utf-8"))
    for extra in args.add or []:
        part = find_part(data, extra, ("host",))
        pieces.append(f"// ---- {part['path']}\n" + (d / part["path"]).read_text(encoding="utf-8"))
    host_path = Path(args.host)
    if not host_path.is_file():
        host_path = d / find_part(data, args.host, ("host",))["path"]
    pieces.append(f"// ---- host: {host_path.name}\n" + host_path.read_text(encoding="utf-8"))
    text = "\n".join(p.rstrip() for p in pieces) + "\n"
    text = "#version 300 es\n" + re.sub(r"(?m)^#version 300 es\s*$", "", text).lstrip()
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    added = [Path(x).name for x in args.add or []]
    print(f"wrote   {out}: {' + '.join([Path(m['path']).stem for m in ordered] + added)} + {host_path.name}")
    print(f"next    python scripts/shader_loop.py render {out} --still   (or --preview)")
    return 0


def cmd_search(args) -> int:
    studies = load_index()
    if not args.words:
        for c in sorted({s["collection"] for s in studies}):
            n = sum(s["collection"] == c for s in studies)
            print(f"{c:15} {n:3}  {ALIASES.get(c, '')}")
        return 0
    hits = search(studies, args.words, args.collection, args.limit)
    if not hits:
        print("no match; run 'search' with no words to list collections")
        return 1
    for s in hits:
        print(f"{s['id']:18} {s['name']}" + (f" - {s['summary'][:110]}" if s["summary"] else ""))
    return 0


# ---------------------------------------------------------------- render

HARNESS = """<!doctype html><html><body style="margin:0;background:#000"><canvas id="c"></canvas><script>
let gl, prog, info = {};
window.setup = (src, w, h) => {
  const c = document.getElementById('c'); c.width = w; c.height = h;
  gl = c.getContext('webgl2', {preserveDrawingBuffer: true, antialias: false});
  if (!gl) throw new Error('WebGL2 is not available in this browser');
  const vs = '#version 300 es\\nvoid main(){vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(p*2.-1.,0,1);}';
  const sh = (t, s) => { const o = gl.createShader(t); gl.shaderSource(o, s); gl.compileShader(o);
    if (!gl.getShaderParameter(o, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(o)); return o; };
  prog = gl.createProgram(); gl.attachShader(prog, sh(gl.VERTEX_SHADER, vs));
  gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, src)); gl.linkProgram(prog);
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(prog));
  gl.useProgram(prog);
  const ext = gl.getExtension('WEBGL_debug_renderer_info');
  return ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
};
window.setUniform = (name, value) => {
  const n = gl.getProgramParameter(prog, gl.ACTIVE_UNIFORMS);
  for (let i = 0; i < n; i++) {
    const u = gl.getActiveUniform(prog, i); if (u.name !== name) continue;
    const loc = gl.getUniformLocation(prog, name), v = [].concat(value);
    const T = {[gl.FLOAT]: 'uniform1f', [gl.FLOAT_VEC2]: 'uniform2f', [gl.FLOAT_VEC3]: 'uniform3f',
               [gl.FLOAT_VEC4]: 'uniform4f', [gl.INT]: 'uniform1i', [gl.BOOL]: 'uniform1i',
               [gl.INT_VEC2]: 'uniform2i', [gl.INT_VEC3]: 'uniform3i'}[u.type];
    if (!T) return false;
    const args = T.endsWith('i') ? v.map(Math.round) : v;
    gl[T](loc, ...args); return true;
  }
  return false;
};
window.frame = (t, bands) => {
  const c = gl.canvas, w = c.width, h = c.height;
  setUniform('uTime', t); setUniform('iTime', t); setUniform('iFrame', Math.round(t * 60));
  gl.viewport(0, 0, w, h); gl.enable(gl.SCISSOR_TEST);
  const step = Math.ceil(h / bands);
  for (let y = 0; y < h; y += step) { gl.scissor(0, y, w, Math.min(step, h - y));
    gl.drawArrays(gl.TRIANGLES, 0, 3); gl.finish(); }
  if (gl.isContextLost()) throw new Error('GPU context lost: the frame took too long; use more --bands or a smaller --size');
  const px = new Uint8Array(w * h * 4); gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, px);
  let s = ''; for (let i = 0; i < px.length; i += 0x8000) s += String.fromCharCode.apply(null, px.subarray(i, i + 0x8000));
  return btoa(s);
};
</script></body></html>"""


def browser_launch_options(gpu: str) -> dict:
    """GPU flags for headless Chromium. Linux uses ANGLE on desktop GL and asks PRIME for the NVIDIA card."""
    if gpu == "cpu":
        return {"args": ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"]}
    args = ["--enable-gpu", "--ignore-gpu-blocklist"]
    env = None
    if platform.system() == "Linux":
        args.append("--use-angle=gl")
        if shutil.which("nvidia-smi"):
            env = dict(os.environ, __NV_PRIME_RENDER_OFFLOAD="1", __GLX_VENDOR_LIBRARY_NAME="nvidia")
    opts = {"args": args}
    if env:
        opts["env"] = env
    return opts


def parse_size(text: str) -> tuple[int, int]:
    m = re.match(r"^(\d+)[x:](\d+)$", text.strip().lower())
    if not m:
        raise argparse.ArgumentTypeError("size is WIDTHxHEIGHT, e.g. 1080x1920")
    w, h = int(m.group(1)), int(m.group(2))
    if not (16 <= w <= 8192 and 16 <= h <= 8192):
        raise argparse.ArgumentTypeError("each side must be 16-8192 px")
    return w, h


def parse_sets(pairs: list[str]) -> dict:
    out = {}
    for pair in pairs or []:
        name, _, value = pair.partition("=")
        if not name or not value:
            sys.exit(f"--set expects NAME=VALUE, got {pair!r}")
        nums = [float(v) for v in value.split(",")]
        out[name.strip()] = nums if len(nums) > 1 else nums[0]
    return out


class Renderer:
    """One headless browser page that draws a study and returns raw RGBA frames (bottom row first)."""

    def __init__(self, gpu: str = "auto"):
        from playwright.sync_api import sync_playwright  # repo venv; installed by bootstrap
        self._pw = sync_playwright().start()
        try:
            self._browser = self._pw.chromium.launch(**browser_launch_options(gpu))
        except Exception:
            # stop Playwright, or its event loop stays behind and every later Playwright use in this thread fails
            self._pw.stop()
            raise
        self.page = self._browser.new_page()
        self.page.set_default_timeout(600_000)
        self.page.set_content(HARNESS)
        self.size = (0, 0)

    def load(self, source: str, size: tuple[int, int], uniforms: dict) -> str:
        self.size = size
        renderer = self.page.evaluate("([s, w, h]) => setup(s, w, h)", [source, *size])
        base = {"uResolution": list(size), "iResolution": [*size, 1.0], "uLoop": 1}
        for name, value in {**base, **uniforms}.items():
            ok = self.page.evaluate("([n, v]) => setUniform(n, v)", [name, value])
            if not ok and name in uniforms:
                print(f"note    the study has no uniform {name}; ignored", file=sys.stderr)
        return renderer

    def frame(self, t: float, bands: int = 1) -> bytes:
        return base64.b64decode(self.page.evaluate("([t, b]) => frame(t, b)", [t, bands]))

    def close(self) -> None:
        self._browser.close()
        self._pw.stop()


def rgba_to_image(raw: bytes, size: tuple[int, int]):
    from PIL import Image
    return Image.frombytes("RGBA", size, raw).transpose(Image.Transpose.FLIP_TOP_BOTTOM).convert("RGB")


def default_output(study: dict, suffix: str) -> Path:
    return ROOT / "workspace" / "shader-plates" / f"{study['id'].replace('/', '-')}{suffix}"


def resolve_target(key: str) -> tuple[dict, str, bool]:
    """(entry, source, loops) for a study ID, a showcase, or a fragment file such as an assemble output."""
    path = Path(key)
    if path.suffix in (".glsl", ".frag") and path.is_file():
        return {"id": path.stem, "name": path.name}, path.read_text(encoding="utf-8"), True
    data = load_full_index()
    if key.startswith("showcases/") or not re.match(r"^[a-z_]+/\d{1,2}$", key.strip("/")):
        part = find_part(data, key, ("showcase",))
        if part["buffers"]:
            sys.exit(f"{part['id']} is a multipass showcase: it reads buffers this renderer does not supply")
        return part, (cache_dir() / part["path"]).read_text(encoding="utf-8"), False
    study = find(data["studies"], key)
    return study, (cache_dir() / study["path"]).read_text(encoding="utf-8"), True


def cmd_render(args) -> int:
    study, source, loops = resolve_target(args.study)
    loops = loops and not args.no_loop
    w, h = args.size
    seconds, fps = args.seconds, args.fps
    # A study's 3 s cycle stretched N times: same loop, slower motion. Showcases run on a plain clock.
    period = LOOP_SECONDS * args.slow if loops else seconds
    if args.preview:
        scale = min(1.0, 480 / max(w, h))
        w, h = max(16, round(w * scale / 2) * 2), max(16, round(h * scale / 2) * 2)
        seconds, fps = period, min(fps, 24)
    if not args.still:
        w, h = w - w % 2, h - h % 2  # H.264 4:2:0 needs even sides
    out = Path(args.output) if args.output else default_output(
        study, ".png" if args.still else ("-preview.mp4" if args.preview else ".mp4"))
    out = out if out.is_absolute() else (Path.cwd() / out)
    out.parent.mkdir(parents=True, exist_ok=True)

    r = Renderer(args.gpu)
    try:
        gpu = r.load(source, (w, h), parse_sets(args.set))
        print(f"study   {study['id']} {study['name']} | {w}x{h} | {gpu}")
        if "SwiftShader" in gpu and args.gpu != "cpu":
            print("note    no hardware GPU reached; rendering on the CPU (slow)", file=sys.stderr)
        t0 = time.perf_counter()
        if args.still:
            img = rgba_to_image(r.frame(args.time, args.bands), (w, h))
            img.save(out)
            print(f"wrote   {out} ({time.perf_counter() - t0:.1f}s)")
            return 0
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            sys.exit("ffmpeg is missing. Install: python scripts/deps.py install ffmpeg")
        n = max(1, round(period * fps))
        with tempfile.TemporaryDirectory() as tmp:
            loop = Path(tmp) / "loop.mp4"
            enc = [ffmpeg, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{w}x{h}",
                   "-r", str(fps), "-i", "-", "-vf", "vflip", "-c:v", "libx264", "-preset", "medium",
                   "-crf", str(args.crf), "-pix_fmt", "yuv420p", str(loop)]
            proc = subprocess.Popen(enc, stdin=subprocess.PIPE)  # nosec B603 - fixed argument list
            for i in range(n):
                tf = time.perf_counter()
                t = i * LOOP_SECONDS / n if loops else i / fps / args.slow
                proc.stdin.write(r.frame(t, args.bands))
                if i == 1 or n == 1:  # frame 0 also pays for shader compilation
                    per = time.perf_counter() - tf
                    print(f"frame   {per:.2f}s each; about {per * n:.0f}s for the {n}-frame loop")
            proc.stdin.close()
            if proc.wait() != 0:
                print("FAILED  ffmpeg could not encode the loop", file=sys.stderr)
                return 1
            repeats = max(0, int(-(-seconds // period)) - 1)
            cat = [ffmpeg, "-v", "error", "-y", "-stream_loop", str(repeats), "-i", str(loop),
                   "-t", f"{seconds:.3f}", "-c", "copy", "-movflags", "+faststart", str(out)]
            subprocess.run(cat, check=True)  # nosec B603 - fixed argument list
        print(f"wrote   {out} ({w}x{h}, {seconds:g}s at {fps} fps, "
              + (f"{period:g}s seamless loop; " if loops else "no loop; ") + f"{time.perf_counter() - t0:.0f}s)")
        return 0
    finally:
        r.close()


# ---------------------------------------------------------------- sheet

def preview_image(study: dict, render: "Renderer | None", tile: tuple[int, int]):
    """Upstream preview frame when available, else a local render at tile size."""
    from PIL import Image
    p = cache_dir() / "previews" / f"{study['collection']}-{study['num']}.webp"
    if render is None and not p.is_file():
        try:
            data = fetch(PREVIEW_URL.format(collection=study["collection"], num=study["num"]), timeout=30)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        except (urllib.error.URLError, TimeoutError):
            pass
    if render is None and p.is_file():
        im = Image.open(p)
        im.seek(getattr(im, "n_frames", 1) // 2)
        return im.convert("RGB").resize(tile)
    if render is None:
        return None
    source = (cache_dir() / study["path"]).read_text(encoding="utf-8")
    render.load(source, tile, {})
    return rgba_to_image(render.frame(STILL_TIME), tile)


def cmd_sheet(args) -> int:
    from PIL import Image, ImageDraw
    studies = load_index()
    chosen: list[dict] = []
    for key in args.keys:
        if "/" in key:
            chosen.append(find(studies, key))
        else:
            group = [s for s in studies if s["collection"] == key]
            if not group:
                sys.exit(f"unknown collection {key!r}; run 'search' with no words to list them")
            chosen += group
    chosen = chosen[: args.limit]
    tile, cols = (288, 216), args.cols
    rows = -(-len(chosen) // cols)
    sheet = Image.new("RGB", (cols * tile[0], rows * (tile[1] + 18)), "white")
    draw = ImageDraw.Draw(sheet)
    render = Renderer(args.gpu) if args.render else None
    fallback = None
    try:
        for i, s in enumerate(chosen):
            img = preview_image(s, render, tile)
            if img is None:
                fallback = fallback or Renderer(args.gpu)
                img = preview_image(s, fallback, tile)
            x, y = (i % cols) * tile[0], (i // cols) * (tile[1] + 18)
            sheet.paste(img, (x, y))
            draw.text((x + 4, y + tile[1] + 3), f"{s['id']}  {s['name']}"[:46], fill="black")
    finally:
        for b in (render, fallback):
            if b:
                b.close()
    out = Path(args.output) if args.output else (
        ROOT / "workspace" / "shader-plates" / f"sheet-{'-'.join(k.replace('/', '') for k in args.keys)[:60]}.png")
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    print(f"wrote   {out} ({len(chosen)} studies; labels are study IDs for render)")
    return 0


# ---------------------------------------------------------------- cli

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("source", help="install or check the pinned shader files; digest prints the pin lines for a new COMMIT")
    s.add_argument("action", choices=["install", "check", "digest"])
    s.set_defaults(fn=cmd_source)

    q = sp.add_parser("search", help="find studies by words; no words lists the collections")
    q.add_argument("words", nargs="*")
    q.add_argument("--collection")
    q.add_argument("--limit", type=int, default=15)
    q.set_defaults(fn=cmd_search)

    c = sp.add_parser("sheet", help="contact sheet of collections or study IDs")
    c.add_argument("keys", nargs="+", help="collection names (volumes) or study IDs (volumes/23)")
    c.add_argument("--output")
    c.add_argument("--cols", type=int, default=6)
    c.add_argument("--limit", type=int, default=72)
    c.add_argument("--render", action="store_true", help="render each tile locally instead of upstream previews")
    c.add_argument("--gpu", choices=["auto", "cpu"], default="auto")
    c.set_defaults(fn=cmd_sheet)

    r = sp.add_parser("render", help="render a study to a looping video or a still")
    r.add_argument("study", help="study ID (volumes/23), showcase (showcases/sdf3d/fn-073-sdSphere) or a .glsl file "
                                 "made by assemble")
    r.add_argument("--size", type=parse_size, default=(1920, 1080), help="WIDTHxHEIGHT (default 1920x1080)")
    r.add_argument("--seconds", type=float, default=6.0, help="video length; the study loops every 3 s x --slow")
    r.add_argument("--slow", type=float, default=1.0,
                   help="stretch the 3 s cycle N times (4 = a 12 s loop at quarter speed); clouds, fog and water read as time-lapse at 1")
    r.add_argument("--fps", type=int, default=30)
    r.add_argument("--crf", type=int, default=18)
    r.add_argument("--still", action="store_true", help="write one PNG frame instead of a video")
    r.add_argument("--time", type=float, default=STILL_TIME, help="time of the still frame (default 1.2)")
    r.add_argument("--preview", action="store_true", help="fast check: long side 480 px, one loop, 24 fps")
    r.add_argument("--set", action="append", metavar="NAME=VALUE",
                   help="set a study control, e.g. --set uCamMode=1 (see the shader header)")
    r.add_argument("--bands", type=int, default=1, help="draw each frame in N strips (heavy studies)")
    r.add_argument("--gpu", choices=["auto", "cpu"], default="auto")
    r.add_argument("--no-loop", action="store_true", help="run the clock straight through instead of the 3 s cycle")
    r.add_argument("--output")
    r.set_defaults(fn=cmd_render)

    m = sp.add_parser("modules", help="find function modules, example hosts and showcases to combine")
    m.add_argument("words", nargs="*")
    m.add_argument("--kind", choices=["module", "host", "showcase"])
    m.add_argument("--limit", type=int, default=20)
    m.set_defaults(fn=cmd_modules)

    a = sp.add_parser("assemble", help="combine modules and a host into one fragment for render")
    a.add_argument("modules", nargs="+", help="modules such as sculpt/23 sculpt/16; what they need is added")
    a.add_argument("--host", required=True, help="your main() .glsl, or an upstream host such as sculpt/examples/curved_finish")
    a.add_argument("--add", action="append", help="upstream operator or shared code to insert before the host, "
                                                  "e.g. sculpt/operators/cylinder_coating")
    a.add_argument("--define", action="append", metavar="NAME=VALUE", help="#define before the modules, e.g. TOOL_STUDY=23")
    a.add_argument("--output", required=True)
    a.set_defaults(fn=cmd_assemble)

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
