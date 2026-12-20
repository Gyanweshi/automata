#!/usr/bin/env python3
"""Install and check the Blender agent skills at pinned commits (Linux, macOS, Windows).

Two MIT skill sets, each pinned to a reviewed commit and checked against a digest of its files:

- el4cteo: EL4CTEO/blender-skills. raea ships a `blender` skill whose `pack/` is an older copy of it, and
  `python scripts/deps.py install raea` copies that into ~/.claude/skills. This replaces `pack/` with the pinned
  release and rewrites the router table to match. deps.py runs it again after every raea install.
- scenario: the scenario-blender-* skills from scenario-labs/skills, into ~/.agents/skills (Codex) and
  ~/.claude/skills (Claude Code).

    python scripts/blender_skills.py install [el4cteo|scenario]   # both when none named; downloads are cached
    python scripts/blender_skills.py check [el4cteo|scenario]     # installed files match the pins; Blender >= 5.2
    python scripts/blender_skills.py digest el4cteo|scenario FOLDER   # COUNT and DIGEST for a new pin

Standard library only.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import os
import re
import shutil
import subprocess  # nosec B404 - runs `blender --version` only
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

EL4CTEO_COMMIT = "164b01d081a3a45920402b527c0dddb4b02a3b14"  # EL4CTEO v2.1.1; move with dependencies.toml (id blender-skills)
SCENARIO_COMMIT = "ba5474f9524b504f77834029e88bc6eac863325d"  # move with dependencies.toml (id scenario-blender-skills)
SOURCES = {
    "el4cteo": {"repo": "EL4CTEO/blender-skills", "commit": EL4CTEO_COMMIT, "release": "v2.1.1", "prefix": "blender-",
                "count": 28, "digest": "b2c9c8070e2aceb8f19c024af9678b91c3770f4af9bdac89ecca1dc954789f4e"},
    "scenario": {"repo": "scenario-labs/skills", "commit": SCENARIO_COMMIT, "release": SCENARIO_COMMIT[:12],
                 "prefix": "scenario-blender-",
                 "count": 16, "digest": "6423d9120626c33a7a624d5d77a80e2f956e35fa45e3f5eb95c117a73566460a"},
}
MIN_BLENDER = (5, 2)
UA = {"User-Agent": "automata-deps"}
MERGED = ("blender-workflow-recipes is now in blender-core, blender-texturing in blender-pbr-materials, "
          "blender-time-of-day in blender-weather-fx, and interchange QA in blender-export-pipelines.")


def claude_skills() -> Path:
    return Path.home() / ".claude" / "skills"


def agents_skills() -> Path:
    return Path.home() / ".agents" / "skills"


def cache_dir(name: str) -> Path:
    env = os.environ.get("AUTOMATA_CACHE_DIR")
    base = Path(env) if env else Path.home() / ".cache" / "automata"
    return base / "blender-skills" / f"{name}-{SOURCES[name]['commit'][:12]}"


def skill_folders(root: Path, prefix: str) -> list[Path]:
    return sorted(p for p in root.iterdir() if p.is_dir() and p.name.startswith(prefix)) if root.is_dir() else []


def digest(root: Path, prefix: str, names: list[str] | None = None) -> tuple[int, str]:
    """Count of skill folders and one hash over every file in them (relative path + content hash)."""
    folders = [p for p in skill_folders(root, prefix) if names is None or p.name in names]
    h = hashlib.sha256()
    for folder in folders:
        for f in sorted(folder.rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts:
                rel = f.relative_to(root).as_posix()
                h.update(rel.encode() + b"\0" + hashlib.sha256(f.read_bytes()).hexdigest().encode() + b"\n")
    return len(folders), h.hexdigest()


def pinned(name: str) -> tuple[int, str]:
    return SOURCES[name]["count"], SOURCES[name]["digest"]


def fetch(name: str) -> Path:
    """The pinned commit's skill folders, flat in one cached folder (downloaded once)."""
    src, cache = SOURCES[name], cache_dir(name)
    if digest(cache, src["prefix"]) == pinned(name):
        return cache
    url = f"https://codeload.github.com/{src['repo']}/tar.gz/{src['commit']}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180) as r:  # nosec B310 - fixed host
        data = r.read()
    cache.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache.parent) as tmp:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
            members = [m for m in tar.getmembers() if "/skills/" in m.name or m.name.endswith("/LICENSE")]
            tar.extractall(tmp, members=members, filter="data")
        top = next(Path(tmp).iterdir())
        staged = Path(tmp) / "staged"
        staged.mkdir()
        # a skill is a folder with its own SKILL.md, anywhere under skills/ (scenario nests some under dcc/blender)
        for skill_md in sorted((top / "skills").rglob("SKILL.md")):
            folder = skill_md.parent
            if folder.name.startswith(src["prefix"]) and not (staged / folder.name).exists():
                shutil.copytree(folder, staged / folder.name)
        if (top / "LICENSE").is_file():
            shutil.copy2(top / "LICENSE", staged / "LICENSE")
        got = digest(staged, src["prefix"])
        if got != pinned(name):
            raise SystemExit(f"blender-skills: {name} download does not match the pin ({got[0]} skills, {got[1][:12]})")
        shutil.rmtree(cache, ignore_errors=True)
        staged.rename(cache)
    return cache


def description(skill_md: Path) -> str:
    m = re.search(r'^description:\s*"?(.*?)"?\s*$', skill_md.read_text(encoding="utf-8"), re.M)
    text = (m.group(1) if m else "").replace("|", "/")
    return text if len(text) <= 170 else text[:167].rsplit(" ", 1)[0] + " …"


def rewrite_router(dest: Path) -> None:
    router = dest / "SKILL.md"
    text = router.read_text(encoding="utf-8")
    head = text.split("| Skill | What it covers |")[0]
    head = re.sub(r"\[pack/blender-workflow-recipes/SKILL\.md\]\(pack/blender-workflow-recipes/SKILL\.md\)",
                  "[pack/blender-core/references/workflows.md](pack/blender-core/references/workflows.md)", head)
    if "run_in_blender.py" not in head:
        head = head.rstrip("\n") + (
            "\n\nThe headless runner is `pack/blender-core/scripts/run_in_blender.py`: `--list` shows its tools, "
            "`--tool NAME -- --help` one tool's arguments, and `--require-pass` fails the run when a check does not pass.\n\n")
    rows = [f"| [{d.name}](pack/{d.name}/SKILL.md) | {description(d / 'SKILL.md')} |"
            for d in skill_folders(dest / "pack", "blender-")]
    router.write_text(head + "| Skill | What it covers |\n|---|---|\n" + "\n".join(rows)
                      + f"\n\nRenamed in v2.1.0 (old names still work in the runner): {MERGED}\n", encoding="utf-8")
    upstream = dest / "UPSTREAM.md"
    if upstream.is_file():
        u = re.sub(r"- Commit: `[0-9a-f]{40}`[^\n]*",
                   f"- Commit: `{EL4CTEO_COMMIT}` (release {SOURCES['el4cteo']['release']}), installed by automata's "
                   "scripts/blender_skills.py over the copy raea ships.", upstream.read_text(encoding="utf-8"))
        upstream.write_text(u, encoding="utf-8")


def install_el4cteo() -> int:
    dest = claude_skills() / "blender"
    bundled = Path.home() / ".raea" / "share" / "raea" / "skills" / "blender"  # where deps.py installs raea
    if not (dest / "SKILL.md").is_file() and (bundled / "SKILL.md").is_file():
        shutil.copytree(bundled, dest, dirs_exist_ok=True)
    if not (dest / "SKILL.md").is_file():
        print("blender-skills: no ~/.claude/skills/blender router yet; install raea first (python scripts/deps.py install raea)")
        return 1
    source = fetch("el4cteo")
    shutil.rmtree(dest / "pack", ignore_errors=True)
    shutil.copytree(source, dest / "pack", ignore=shutil.ignore_patterns("__pycache__", "LICENSE"))
    if (source / "LICENSE").is_file():
        shutil.copy2(source / "LICENSE", dest / "LICENSE")
    rewrite_router(dest)
    print(f"blender-skills: el4cteo {SOURCES['el4cteo']['count']} skills at {SOURCES['el4cteo']['release']} in {dest / 'pack'}")
    return 0


def _replace(target: Path, source: Path) -> None:
    if target.is_symlink() or target.is_file():
        target.unlink()
    elif target.is_dir():
        shutil.rmtree(target)
    shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__"))


def install_scenario() -> int:
    source = fetch("scenario")
    agents, claude = agents_skills(), claude_skills()
    agents.mkdir(parents=True, exist_ok=True)
    claude.mkdir(parents=True, exist_ok=True)
    for folder in skill_folders(source, "scenario-blender-"):
        _replace(agents / folder.name, folder)
        link = claude / folder.name
        # keep a link the skills CLI made to the copy just written; replace anything else with a real copy
        if not (link.is_symlink() and link.resolve() == (agents / folder.name).resolve()):
            _replace(link, folder)
    print(f"blender-skills: scenario {SOURCES['scenario']['count']} skills at {SCENARIO_COMMIT[:12]} in {agents} and {claude}")
    return 0


def blender_version() -> tuple[int, ...] | None:
    exe = shutil.which("blender")
    if not exe:
        return None
    out = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=120, check=False).stdout  # nosec B603
    m = re.search(r"Blender (\d+)\.(\d+)", out)
    return tuple(int(x) for x in m.groups()) if m else None


def check(names: list[str]) -> int:
    problems = []
    if "el4cteo" in names:
        got = digest(claude_skills() / "blender" / "pack", "blender-")
        if got != pinned("el4cteo"):
            problems.append(f"el4cteo pack is not {SOURCES['el4cteo']['release']} ({got[0]} skills, {got[1][:12]})")
    if "scenario" in names:
        wanted = skill_folders(cache_dir("scenario"), "scenario-blender-")
        names_pinned = [p.name for p in wanted] or None
        for root in (agents_skills(), claude_skills()):
            got = digest(root, "scenario-blender-", names_pinned)
            if got != pinned("scenario"):
                problems.append(f"scenario skills in {root} are not at {SCENARIO_COMMIT[:12]} ({got[0]} skills, {got[1][:12]})")
    version = blender_version()
    if version is None:
        print("blender-skills: blender not on PATH (headless runs need it)")
    elif version < MIN_BLENDER:
        problems.append(f"Blender {'.'.join(map(str, version))} is older than 5.2, which the skills need")
    for p in problems:
        print("blender-skills:", p, "(run: python scripts/blender_skills.py install)")
    if not problems:
        shown = "not found" if version is None else ".".join(map(str, version))
        print(f"blender-skills: ok ({', '.join(names)}; Blender {shown})")
    return 1 if problems else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for cmd in ("install", "check"):
        p = sub.add_parser(cmd)
        p.add_argument("which", nargs="?", choices=sorted(SOURCES), help="one skill set (default: both)")
    d = sub.add_parser("digest")
    d.add_argument("which", choices=sorted(SOURCES))
    d.add_argument("folder", help="a flat folder of the set's skill folders")
    a = ap.parse_args(argv)
    if a.cmd == "digest":
        count, value = digest(Path(a.folder), SOURCES[a.which]["prefix"])
        print(f'count {count}\ndigest "{value}"')
        return 0
    names = [a.which] if a.which else sorted(SOURCES)
    if a.cmd == "check":
        return check(names)
    status = 0
    if "scenario" in names:
        status |= install_scenario()
    if "el4cteo" in names:
        status |= install_el4cteo()
    return status


if __name__ == "__main__":
    sys.exit(main())
