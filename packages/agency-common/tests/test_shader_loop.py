"""Checks for scripts/shader_loop.py (GLSL Studies plates) and the wiring that lets agents find it."""
from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "shader_loop.py"


@pytest.fixture(scope="module")
def sl():
    spec = importlib.util.spec_from_file_location("shader_loop", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["shader_loop"] = mod
    spec.loader.exec_module(mod)
    return mod


def blob(path, sha="0" * 40):
    return {"path": path, "type": "blob", "sha": sha}


def test_select_studies_takes_one_runnable_file_per_study(sl):
    tree = [blob("fur/lib/01_zebra_flank.glsl"), blob("fur/lib/00_common.glsl"),
            blob("volumes/lib/01_backlit_cumulus.glsl"), blob("volumes/animated/01_backlit_cumulus.glsl"),
            blob("showcases/noise/01_value.glsl"), blob("common/wind.glsl"), blob("fur/README.md"),
            blob("terrain/lib/03_bedded_canyon.glsl")]
    assert [x["path"] for x in sl.select_studies(tree)] == [
        "fur/lib/01_zebra_flank.glsl", "terrain/lib/03_bedded_canyon.glsl",
        "volumes/animated/01_backlit_cumulus.glsl"]


def test_git_blob_hash_matches_git(sl):
    assert sl.git_blob_sha(b"hello\n") == "ce013625030ba8dba906f756967f9e9ca394464a"  # git hash-object


def test_describe_keeps_the_scene_and_drops_credits(sl):
    src = ("#version 300 es\n// Credits: https://example.com\n// Hash functions adapted from David Hoskins (MIT).\n"
           "precision highp float;\n// Differential erosion: a bedded sandstone canyon.\n"
           "uniform vec2 uResolution;\nuniform float uTime;\nvoid main(){}\n")
    d = sl.describe("terrain/lib/03_bedded_canyon.glsl", src)
    assert d["id"] == "terrain/03" and d["name"] == "Bedded canyon"
    assert d["summary"] == "Differential erosion: a bedded sandstone canyon."
    assert d["uniforms"] == ["uResolution", "uTime"] and d["runnable"]


def test_search_uses_names_summaries_and_collection_words(sl):
    studies = [
        {"id": "volumes/23", "collection": "volumes", "name": "Range gated fog", "summary": ""},
        {"id": "terrain/02", "collection": "terrain", "name": "Dune sea", "summary": "Sweeping barchan dunes."},
        {"id": "metals/01", "collection": "metals", "name": "Radial turned brushed aluminum", "summary": ""},
        {"id": "volumes/01", "collection": "volumes", "name": "Backlit cumulus", "summary": ""},
    ]
    assert sl.search(studies, ["fog"])[0]["id"] == "volumes/23"
    assert sl.search(studies, ["dunes"])[0]["id"] == "terrain/02"       # plural folded
    assert sl.search(studies, ["metal"])[0]["id"] == "metals/01"        # collection word
    assert {s["id"] for s in sl.search(studies, ["cloud"])} == {"volumes/23", "volumes/01"}
    assert sl.search(studies, ["zebra"]) == []


def test_find_accepts_short_ids_and_rejects_unknown(sl):
    studies = [{"id": "volumes/03", "path": "volumes/animated/03_moving_oculus.glsl"}]
    assert sl.find(studies, "volumes/3")["id"] == "volumes/03"
    assert sl.find(studies, "03_moving_oculus")["id"] == "volumes/03"
    with pytest.raises(SystemExit):
        sl.find(studies, "volumes/99")


def test_size_and_set_parsing(sl):
    assert sl.parse_size("1080x1920") == (1080, 1920)
    with pytest.raises(Exception):
        sl.parse_size("big")
    assert sl.parse_sets(["uCamMode=1", "uEye=0,1,2"]) == {"uCamMode": 1.0, "uEye": [0.0, 1.0, 2.0]}


def test_pin_agrees_with_dependency_manifest(sl):
    try:
        import tomllib
    except ModuleNotFoundError:  # Python 3.10
        import tomli as tomllib
    deps = tomllib.loads((ROOT / "dependencies.toml").read_text(encoding="utf-8"))["dependency"]
    dep = next(d for d in deps if d["id"] == "glsl-studies")
    assert dep["pin"] == sl.COMMIT and re.fullmatch(r"[0-9a-f]{64}", sl.SET_DIGEST)


def test_agents_can_discover_the_tool():
    """The router sees only the first sentence of a skill description, so the trigger words live there."""
    motion = (ROOT / "skills/agency-motion-design/SKILL.md").read_text(encoding="utf-8")
    description = re.search(r"^description: (.+)$", motion, re.M).group(1)
    first_sentence = re.split(r"(?<=[.!?])\s", description, maxsplit=1)[0]
    for word in ("procedural background plates", "loops", "fog", "sky", "terrain", "shader"):
        assert word in first_sentence, word
    for skill in ("agency-motion-design", "image-compositing-repair", "agency-storyboard"):
        assert "scripts/shader_loop.py" in (ROOT / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
    assert (ROOT / "skills/agency-motion-design/references/shader-plates.md").is_file()
    assert re.search(r"^shader-loop:", (ROOT / "Makefile").read_text(encoding="utf-8"), re.M)


def test_headless_render_is_upright(sl):
    """A real WebGL2 draw through the page harness: the top half is red, so a missing flip would fail."""
    pytest.importorskip("playwright")
    src = ("#version 300 es\nprecision highp float;\nuniform vec2 uResolution;\nout vec4 fragColor;\n"
           "void main(){fragColor = gl_FragCoord.y > uResolution.y*0.5 ? vec4(1,0,0,1) : vec4(0,0,1,1);}\n")
    try:
        r = sl.Renderer("cpu")
    except Exception as e:  # browser not installed on this machine
        pytest.skip(f"Chromium unavailable: {e}")
    try:
        r.load(src, (32, 24), {})
        img = sl.rgba_to_image(r.frame(0.0, bands=2), (32, 24))
    finally:
        r.close()
    assert img.getpixel((16, 2)) == (255, 0, 0) and img.getpixel((16, 21)) == (0, 0, 255)


def test_modules_bring_what_they_need_in_numeric_order(sl):
    """Upstream assembly rule: the collection's common layer, then needed modules, in numeric order."""
    texts = {
        "sculpt/lib/00_common.glsl": "float hash1(float x) { return x; }\n",
        "sculpt/lib/12_facetnoise.glsl": "float facetNoise(vec2 p) { return hash1(p.x); }\n",
        "sculpt/lib/13_chiseledge.glsl": "struct ChiselSpec { float a; };\nfloat chisel(vec2 p) { return facetNoise(p); }\n",
        "sculpt/lib/23_profile_engrave.glsl": "float profileEngrave(float s) { return s; }\n",
    }
    modules = sl.describe_modules(texts)
    by_id = {m["id"]: m for m in modules}
    assert by_id["sculpt/lib/13"]["needs"] == ["sculpt/lib/12_facetnoise.glsl"]
    assert by_id["sculpt/lib/13"]["structs"] == ["ChiselSpec"]
    order = sl.module_order(modules, [by_id["sculpt/lib/23"], by_id["sculpt/lib/13"]])
    assert [m["num"] for m in order] == ["00", "12", "13", "23"]  # 00_common added although 23 calls nothing


def test_showcases_that_read_buffers_are_marked(sl):
    single = sl.describe_part("showcases/sdf3d/fn-073-sdSphere.glsl",
                              "#version 300 es\n// float sdSphere(vec3 p, float r) | Shader Skills, MIT\nvoid main(){}\n",
                              "showcase")
    multi = sl.describe_part("showcases/multipass/mp-01-blur.glsl",
                             "#version 300 es\n// blur\nvoid main(){ vec4 c = texture(iChannel0, vec2(0)); }\n",
                             "showcase")
    assert single["runnable"] and single["name"] == "sdSphere" and single["summary"].startswith("float sdSphere")
    assert multi["buffers"] and not multi["runnable"]


class _FailingPlaywright:
    """sync_playwright().start() stand-in whose Chromium will not launch."""

    class Chromium:
        def launch(self, **_kwargs):
            raise RuntimeError("Executable doesn't exist")

    def __init__(self):
        self.stopped = False
        self.chromium = self.Chromium()

    def start(self):
        return self

    def stop(self):
        self.stopped = True


def test_renderer_stops_playwright_when_chromium_will_not_launch(sl, monkeypatch):
    """Left running, Playwright's event loop breaks every later Playwright use in the thread ("Sync API inside
    the asyncio loop"): this is what failed an unrelated screenshot test on CI, where Chromium is not installed."""
    fake = _FailingPlaywright()
    monkeypatch.setattr("playwright.sync_api.sync_playwright", lambda: fake)
    with pytest.raises(RuntimeError, match="Executable"):
        sl.Renderer()
    assert fake.stopped


def test_source_install_says_plainly_when_github_refuses(sl, monkeypatch, tmp_path, capsys):
    import types
    import urllib.error

    def refused(url, timeout=60):
        raise urllib.error.HTTPError(url, 403, "rate limit exceeded", {}, None)

    monkeypatch.setattr(sl, "fetch", refused)
    monkeypatch.setattr(sl, "cache_dir", lambda: tmp_path)
    assert sl.cmd_source(types.SimpleNamespace(action="install")) == 1
    err = capsys.readouterr().err
    assert "HTTP 403 rate limit exceeded" in err and "GITHUB_TOKEN" in err
