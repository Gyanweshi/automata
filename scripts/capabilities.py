#!/usr/bin/env python3
"""Capability cards: what every repo tool can really do, so agents judge a request by its parts, not tool names.

Every tool an agent can choose (repo scripts, package CLIs, Node tools, MCP servers, external programs) has a card
in docs/capabilities/<id>.md: its parts (modules, modes, subcommands, MCP tools), what it combines with, what it
has proven, what it cannot do, and a results log. A parts list (inventory) is generated from the tool itself
and the card must cover every part, so a card cannot quietly describe only the surface of a tool.

    python scripts/capabilities.py search "engraved steel ball in a desert"   # parts that match a request
    python scripts/capabilities.py check            # cards complete, parts covered, nothing stale (CI, pre-commit)
    python scripts/capabilities.py build            # rebuild docs/capabilities/index.json after editing cards
    python scripts/capabilities.py refresh [ID ...] # regenerate parts lists from the tools (local; may need network)
    python scripts/capabilities.py inventory-set ID FILE   # parts list for a tool only an agent can list (remote MCP)
    python scripts/capabilities.py eval             # past requests must find their known parts
    python scripts/capabilities.py list             # cards, audit dates and status

Hooks use search (Claude Code and Codex: scripts/hooks/skill_routing_context.py), the routing gate reads the
index for production actions (scripts/hooks/routing_gate.py), and repo agents get search_capabilities.
Standard library only. Guide: docs/capabilities/README.md
"""
from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import json
import math
import re
import shutil
import subprocess  # nosec B404 - runs repo tools with argument lists to list their parts
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CARDS = ROOT / "docs" / "capabilities"
INVENTORY = CARDS / "inventory"
INDEX = CARDS / "index.json"
SCOPE = CARDS / "scope.json"
EVAL = CARDS / "eval.json"
SECTIONS = ["Parts", "Combines with", "Proven", "Cannot or untested", "Log"]
REQUIRED = ["id", "name", "kind", "cost", "covers", "audited", "sources_read", "inventory"]
KINDS = {"script", "cli", "node-tool", "mcp", "app", "library"}
COSTS = {"free", "paid", "mixed"}
STALE_DAYS = 365

# ---------------------------------------------------------------- cards


def parse_card(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    if not m:
        raise ValueError(f"{path.name}: missing frontmatter")
    meta: dict = {}
    for line in m.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, _, value = line.partition(":")
        value = value.strip()
        try:
            meta[key.strip()] = json.loads(value)
        except ValueError:
            meta[key.strip()] = value
    body = m.group(2)
    sections: dict[str, str] = {}
    current = None
    for line in body.splitlines():
        h = re.match(r"^## (.+?)\s*$", line)
        if h:
            current = h.group(1)
            sections[current] = ""
        elif current:
            sections[current] += line + "\n"
    meta["_body"] = body
    meta["_sections"] = sections
    meta["_path"] = path
    return meta


def load_cards() -> list[dict]:
    return [parse_card(p) for p in sorted(CARDS.glob("*.md")) if p.name != "README.md"]


def section_lines(card: dict, section: str) -> list[str]:
    out, item = [], ""
    for line in card["_sections"].get(section, "").splitlines():
        if re.match(r"^\s*[-*] ", line):
            if item:
                out.append(item.strip())
            item = re.sub(r"^\s*[-*] ", "", line)
        elif line.strip() and item:
            item += " " + line.strip()
        elif not line.strip() and item:
            out.append(item.strip())
            item = ""
    if item:
        out.append(item.strip())
    return out


# ---------------------------------------------------------------- universe and scope


def universe() -> set[str]:
    """Every tool an agent can choose, as kind:name keys. Each needs a card or a scope exclusion."""
    keys: set[str] = set()
    for p in sorted((ROOT / "scripts").glob("*")):
        if p.suffix in (".py", ".js", ".mjs") and p.is_file():
            keys.add(f"script:scripts/{p.name}")
    for p in sorted((ROOT / "tools").rglob("*")):
        if p.suffix in (".js", ".mjs", ".py") and p.is_file() and "node_modules" not in p.parts and "scenes" not in p.parts:
            keys.add(f"script:{p.relative_to(ROOT).as_posix()}")
    for pyproject in sorted(ROOT.glob("packages/*/pyproject.toml")):
        text = pyproject.read_text(encoding="utf-8")
        block = re.search(r"\[project\.scripts\]\n(.*?)(?:\n\[|\Z)", text, re.S)
        if block:
            for line in block.group(1).splitlines():
                name = line.split("=", 1)[0].strip()
                if name and not name.startswith("#"):
                    keys.add(f"cli:{name}")
    for config in [ROOT / ".mcp.json", *sorted((ROOT / "mcp" / "agents").glob("*.json"))]:
        for name in json.loads(config.read_text(encoding="utf-8")).get("mcpServers", {}):
            keys.add(f"mcp:{name}")
    for dep_id, dep in dependencies().items():
        keys.add(f"dep:{dep_id}")
    return keys


def dependencies() -> dict[str, dict]:
    """id -> {kind, pin} from dependencies.toml, without a TOML library (hooks run on any Python)."""
    out: dict[str, dict] = {}
    text = (ROOT / "dependencies.toml").read_text(encoding="utf-8")
    for block in re.split(r"^\[\[dependency\]\]\s*$", text, flags=re.M)[1:]:
        dep_id = re.search(r'^id\s*=\s*"([^"]+)"', block, re.M)
        if not dep_id:
            continue
        kind = re.search(r'^kind\s*=\s*"([^"]+)"', block, re.M)
        pin = re.search(r'^pin\s*=\s*"([^"]*)"', block, re.M)
        out[dep_id.group(1)] = {"kind": kind.group(1) if kind else "", "pin": pin.group(1) if pin else ""}
    return out


def load_scope() -> dict[str, str]:
    return json.loads(SCOPE.read_text(encoding="utf-8"))["not_tools"] if SCOPE.is_file() else {}


# ---------------------------------------------------------------- inventory (parts lists)


def inv_path(card_id: str) -> Path:
    return INVENTORY / f"{card_id}.txt"


def read_inventory(card_id: str) -> tuple[dict, list[str]]:
    p = inv_path(card_id)
    if not p.is_file():
        return {}, []
    lines = p.read_text(encoding="utf-8").splitlines()
    header = json.loads(lines[0][2:]) if lines and lines[0].startswith("# ") else {}
    return header, [ln.strip() for ln in lines[1:] if ln.strip() and not ln.startswith("#")]


def write_inventory(card: dict, parts: list[str], source: str) -> None:
    INVENTORY.mkdir(parents=True, exist_ok=True)
    deps = dependencies()
    pins = {d: deps.get(d, {}).get("pin", "") for d in card.get("deps", [])}
    header = {"id": card["id"], "source": source, "refreshed": dt.date.today().isoformat(), "pins": pins}
    unique = sorted(set(p for p in parts if p))
    inv_path(card["id"]).write_text("# " + json.dumps(header) + "\n" + "\n".join(unique) + "\n", encoding="utf-8")


def parts_from_python_source(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    parts = re.findall(r"add_parser\(\s*[\"']([\w-]+)[\"']", text)
    parts += re.findall(r"add_argument\(\s*(?:[\"']-\w[\"']\s*,\s*)?[\"'](--[\w-]+)[\"']", text)
    return [p for p in parts if p not in ("--help",)]


def parts_from_flags(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    return sorted(set(re.findall(r"[\"'`](--[a-z][\w-]+)", text)))


def parts_from_help(cmd: list[str]) -> list[str]:
    """Subcommands from a tool's help: `tool sub ...` usage lines, argparse command lists, and {a,b,c} choices.
    A command that starts with a repo script path runs on this Python."""
    if cmd[0].endswith(".py"):
        argv = [sys.executable, str(ROOT / cmd[0]), *cmd[1:]]
    else:
        exe = shutil.which(cmd[0])
        if not exe:
            raise RuntimeError(f"{cmd[0]} is not installed here")
        argv = [exe, *cmd[1:]]
    out = subprocess.run(argv, capture_output=True, text=True, timeout=120)  # nosec B603
    text = out.stdout + out.stderr
    name = Path(cmd[0]).stem
    parts = set(re.findall(rf"^\s*(?:usage:\s*)?{re.escape(name)} ([a-z][\w-]*)", text, re.M))
    block = re.search(r"(?:positional arguments|commands):?\n(.*?)(?:\n\S|\Z)", text, re.S | re.I)
    if block:
        parts |= set(re.findall(r"^ {4}([a-z][\w-]+)(?:\s{2,}|$)", block.group(1), re.M))
    for group in re.findall(r"\{([a-z][\w,-]+)\}", text):
        parts |= set(group.split(","))
    # click-style sectioned help: a command word at a two-space indent
    parts |= set(re.findall(r"^  ([a-z][\w-]*)(?= |$)", text, re.M))
    if not parts:
        raise RuntimeError(f"no subcommands found in `{' '.join(cmd)}` output")
    return sorted(parts)


def parts_from_cli(cmd: list[str]) -> list[str]:
    """An argparse program's subcommands, choices and long options from its --help (repo venv first)."""
    if cmd[0].endswith(".py"):
        argv = [sys.executable, str(ROOT / cmd[0])]
    else:
        venv = ROOT / ".venv" / ("Scripts" if sys.platform == "win32" else "bin") / cmd[0]
        exe = str(venv) if venv.exists() or venv.with_suffix(".exe").exists() else shutil.which(cmd[0])
        if not exe:
            raise RuntimeError(f"{cmd[0]} is not installed here")
        argv = [exe]
    out = subprocess.run([*argv, *cmd[1:], "--help"], capture_output=True, text=True, timeout=120)  # nosec B603
    text = out.stdout + out.stderr
    parts = set(re.findall(r"(--[a-z][\w-]*\w)\b", text)) - {"--help"}
    for group in re.findall(r"\{([a-z][\w,-]+)\}", text):
        parts |= set(group.split(","))
    if not parts:
        raise RuntimeError(f"no options found in `{cmd[0]} --help`")
    return sorted(parts)


def parts_from_mcp(server: str) -> list[str]:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "tools.txt"
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "mcp-smoke.py"), server, "--save", str(out)],  # nosec B603
                           capture_output=True, text=True, timeout=240)
        if r.returncode or not out.is_file():
            raise RuntimeError(f"mcp-smoke {server} failed: {(r.stdout + r.stderr).strip()[-300:]}")
        return [ln.split()[0] for ln in out.read_text(encoding="utf-8").splitlines() if ln.strip()]


def parts_custom(name: str) -> list[str]:
    if name == "stylize":
        text = (ROOT / "scripts" / "stylize.py").read_text(encoding="utf-8")
        block = text[text.index("EFFECTS = {"):]
        block = block[: block.index("\n}\n")]
        return re.findall(r'^\s*"([\w-]+)"\s*:', block, re.M) + parts_from_python_source(ROOT / "scripts" / "stylize.py")
    if name == "glsl-studies":
        sys.path.insert(0, str(ROOT / "scripts"))
        import shader_loop  # noqa: E402
        index = shader_loop.cache_dir() / "index.json"
        if not index.is_file():
            raise RuntimeError("run: python scripts/shader_loop.py source install")
        data = json.loads(index.read_text(encoding="utf-8"))
        parts = sorted({f"collection:{s['collection']}" for s in data["studies"]})
        parts += sorted({f"module:{Path(m['path']).stem}" for m in data.get("modules", [])})
        parts += sorted({f"showcase-group:{s['group']}" for s in data.get("showcases", [])})
        parts += sorted({f"host:{Path(h['path']).stem}" for h in data.get("hosts", [])})
        return parts + parts_from_python_source(ROOT / "scripts" / "shader_loop.py")
    raise RuntimeError(f"no custom inventory named {name}")


def refresh_card(card: dict) -> list[str]:
    spec = str(card.get("inventory", ""))
    kind, _, arg = spec.partition(":")
    if kind == "python":
        parts = []
        for one in arg.split("+"):
            parts += parts_from_python_source(ROOT / one)
    elif kind == "flags":
        parts = []
        for one in arg.split("+"):
            parts += parts_from_flags(ROOT / one)
    elif kind == "help":
        parts = parts_from_help(arg.split())
    elif kind == "cli":
        parts = []
        for one in arg.split("+"):
            parts += parts_from_cli(one.split())
    elif kind == "mcp":
        parts = parts_from_mcp(arg)
    elif kind == "custom":
        parts = parts_custom(arg)
    elif kind in ("agent-listed", "none"):
        raise RuntimeError(f"{card['id']}: {kind} inventory; set it with inventory-set or explain it in the card")
    else:
        raise RuntimeError(f"{card['id']}: unknown inventory spec {spec!r}")
    write_inventory(card, parts, spec)
    return parts


# ---------------------------------------------------------------- coverage and checks


def covered(token: str, body: str, globs: list[str]) -> bool:
    plain = token.split(":", 1)[-1]
    low = body.lower()
    if plain.lower() in low or token.lower() in low:
        return True
    return any(fnmatch.fnmatchcase(plain, g) or fnmatch.fnmatchcase(token, g) for g in globs)


def card_globs(card: dict) -> list[str]:
    """Wildcards such as `scene3d_*` may cover a family of parts when the card describes that family. A wildcard
    needs four literal characters before its first *, so `*` or `a*` cannot cover a whole tool."""
    return [g for g in re.findall(r"`([^`\s]*\*[^`\s]*)`", card["_body"])
            if len(re.split(r"[*?\[]", g, maxsplit=1)[0]) >= 4]


def check_card(card: dict, deps: dict) -> list[str]:
    problems = []
    cid = card.get("id", card["_path"].stem)
    for key in REQUIRED:
        if key not in card or card[key] in ("", [], None):
            problems.append(f"{cid}: frontmatter needs {key}")
    if card.get("id") != card["_path"].stem:
        problems.append(f"{cid}: id must match the file name {card['_path'].stem}")
    if card.get("kind") not in KINDS:
        problems.append(f"{cid}: kind must be one of {sorted(KINDS)}")
    if card.get("cost") not in COSTS:
        problems.append(f"{cid}: cost must be one of {sorted(COSTS)}")
    for section in SECTIONS:
        if not section_lines(card, section):
            problems.append(f"{cid}: section '## {section}' needs at least one '- ' line")
    try:
        audited = dt.date.fromisoformat(str(card.get("audited")))
        if (dt.date.today() - audited).days > STALE_DAYS:
            problems.append(f"{cid}: audited {audited}, over {STALE_DAYS} days ago; re-audit the tool")
    except ValueError:
        problems.append(f"{cid}: audited must be a date (YYYY-MM-DD)")
    for dep, pin in (card.get("audited_pins") or {}).items():
        current = deps.get(dep, {}).get("pin", "")
        if current != pin:
            problems.append(f"{cid}: audited at {dep} {pin[:12] or '-'} but the pin is now {current[:12] or '-'}; "
                            "re-audit, then update audited_pins")
    for dep in card.get("deps", []):
        if dep not in deps:
            problems.append(f"{cid}: deps names {dep}, which is not in dependencies.toml")
        elif deps[dep]["pin"] and dep not in (card.get("audited_pins") or {}):
            problems.append(f"{cid}: deps {dep} is pinned; record it in audited_pins")
    for key in ("gate", "paid_commands"):
        for pattern in card.get(key, []):
            try:
                re.compile(pattern)
            except re.error as e:
                problems.append(f"{cid}: {key} pattern {pattern!r} is not a valid regex ({e})")
    spec = str(card.get("inventory", ""))
    if spec.startswith("none"):
        if not card.get("inventory_note"):
            problems.append(f"{cid}: inventory none needs inventory_note (why the parts cannot be listed)")
        return problems
    header, parts = read_inventory(cid)
    if not parts:
        problems.append(f"{cid}: no parts list; run: python scripts/capabilities.py refresh {cid}"
                        + (" (or inventory-set for an agent-listed tool)" if spec.startswith("agent-listed") else ""))
        return problems
    for dep, pin in (header.get("pins") or {}).items():
        if deps.get(dep, {}).get("pin", "") != pin:
            problems.append(f"{cid}: parts list was made at {dep} {pin[:12]}; refresh it for the new pin")
    globs = card_globs(card)
    body = card["_body"]
    missing = [t for t in parts if not covered(t, body, globs)]
    if missing:
        problems.append(f"{cid}: {len(missing)} part(s) not described in the card: {', '.join(missing[:12])}"
                        + (" ..." if len(missing) > 12 else ""))
    return problems


def check_scope(cards: list[dict]) -> list[str]:
    problems = []
    claimed: dict[str, str] = {}
    for card in cards:
        for key in card.get("covers", []):
            if key in claimed:
                problems.append(f"{key} is claimed by two cards: {claimed[key]} and {card['id']}")
            claimed[key] = card["id"]
    scope = load_scope()
    every = universe()
    for key in sorted(every):
        if key not in claimed and key not in scope:
            problems.append(f"{key} has no capability card and no exclusion in docs/capabilities/scope.json")
    for key in sorted(set(claimed) | set(scope)):
        if key not in every:
            problems.append(f"{key} is listed in a card or scope.json but no longer exists")
    for key in scope:
        if key in claimed:
            problems.append(f"{key} is both excluded in scope.json and covered by {claimed[key]}")
    return problems


# ---------------------------------------------------------------- index and search

STOP = set("a an the and or of to in on for with by from as at is are be it this that these those into onto "
           "can could would should will make makes made create want need using use some any my our your his her "
           "their i we you me us them like just also very more most okay ok yes no not do does did done dont don "
           "then than so now how what why when where which who about all whole complete again please thanks "
           "let lets get got go going see look think know tell say said one two there here test tests failing error "
           "bug commit push branch merge pr".split())
SYNONYMS = {
    "photo": "image", "picture": "image", "pic": "image", "img": "image", "still": "image", "render": "image",
    "film": "video", "clip": "video", "reel": "video", "footage": "video", "movie": "video", "mp4": "video",
    "sound": "audio", "sfx": "audio", "music": "audio", "voice": "audio", "song": "audio",
    "slides": "deck", "presentation": "deck", "pptx": "deck", "powerpoint": "deck",
    "backdrop": "background", "bg": "background", "plate": "background",
    "mist": "fog", "haze": "fog", "smoke": "fog", "cloud": "fog",
    "animate": "animation", "animated": "animation", "motion": "animation", "moving": "animation",
    "edit": "edit", "retouch": "edit", "fix": "edit", "repair": "edit",
    "insta": "instagram", "ig": "instagram", "scrape": "scraping", "scraper": "scraping",
    "3d": "3d", "model": "3d", "mesh": "3d",
}


def stem(word: str) -> str:
    w = word.lower()
    w = SYNONYMS.get(w, w)
    for suffix in ("ings", "ing", "ies", "ied", "es", "ed", "s"):
        if len(w) > len(suffix) + 2 and w.endswith(suffix):
            w = w[: -len(suffix)] + ("y" if suffix in ("ies", "ied") else "")
            break
    return SYNONYMS.get(w, w)


def tokens(text: str) -> list[str]:
    return [stem(w) for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP and len(w) > 1]


def build_index(cards: list[dict]) -> dict:
    entries = []
    weights = {"Parts": 1.0, "Combines with": 0.7, "Cannot or untested": 0.8, "Proven": 0.6}
    for card in cards:
        head = f"{card['name']} {card['id']} {card.get('summary', '')}"
        entries.append({"card": card["id"], "section": "summary", "text": card.get("summary", card["name"]),
                        "weight": 1.2, "tokens": tokens(head)})
        for section, w in weights.items():
            for line in section_lines(card, section):
                entries.append({"card": card["id"], "section": section, "text": line, "weight": w,
                                "tokens": tokens(f"{line} {card['name']}")})
    gates = []
    for card in cards:
        for key, kind, paid in (("gate", "shell", False), ("paid_commands", "shell", True), ("paid_tools", "mcp", True)):
            for pattern in card.get(key, []):
                gates.append({"card": card["id"], "pattern": pattern, "kind": kind, "paid": paid})
    df: dict[str, int] = {}
    for e in entries:
        for t in set(e["tokens"]):
            df[t] = df.get(t, 0) + 1
    cards_meta = {c["id"]: {"name": c["name"], "cost": c["cost"], "path": c["_path"].relative_to(ROOT).as_posix(),
                            "audited": str(c["audited"]), "summary": c.get("summary", ""),
                            "cannot": section_lines(c, "Cannot or untested")[:4]} for c in cards}
    return {"version": 1, "cards": cards_meta, "entries": entries, "df": df, "gates": gates}


def load_index() -> dict:
    return json.loads(INDEX.read_text(encoding="utf-8"))


def search(query: str, limit: int = 8, index: dict | None = None) -> list[dict]:
    index = index or load_index()
    q = set(tokens(query))
    if not q:
        return []
    n = len(index["entries"]) or 1
    scored = []
    for e in index["entries"]:
        tset = set(e["tokens"])
        hits = q & tset
        if not hits:
            continue
        idf = sum(math.log(1 + n / (1 + index["df"].get(t, 0))) for t in hits)
        score = idf * e["weight"] / math.sqrt(1 + len(tset) / 12)
        scored.append((score, {**e, "matched": len(hits), "terms": sorted(hits)}))
    scored.sort(key=lambda x: -x[0])
    out, per_card = [], {}
    for score, e in scored:
        if per_card.get(e["card"], 0) >= 3:  # keep the list varied across tools
            continue
        per_card[e["card"]] = per_card.get(e["card"], 0) + 1
        out.append({**{k: e[k] for k in ("card", "section", "text", "matched", "terms")}, "score": round(score, 2)})
        if len(out) >= limit:
            break
    # A limit decides yes or no, so each listed tool also shows its best matching "cannot" line.
    shown = {(h["card"], h["text"]) for h in out}
    for card in list(dict.fromkeys(h["card"] for h in out)):
        if any(h["card"] == card and h["section"] == "Cannot or untested" for h in out):
            continue
        best = next((e for sc, e in scored if e["card"] == card and e["section"] == "Cannot or untested"
                     and (card, e["text"]) not in shown), None)
        if best:
            i = max(j for j, h in enumerate(out) if h["card"] == card) + 1
            out.insert(i, {"card": card, "section": best["section"], "text": best["text"], "score": 0.0,
                           "matched": best["matched"], "terms": best["terms"]})
    return out


def prompt_hits(prompt: str, index: dict, limit: int = 8, min_terms: int = 2) -> list[dict]:
    """Hits worth adding to an agent's prompt: tools whose parts match at least two different request words
    (one word alone is usually chat, such as "build" or "check"), with their parts and limits."""
    hits = search(prompt[:4000], limit=limit * 3, index=index)
    terms: dict[str, set] = {}
    for h in hits:
        terms.setdefault(h["card"], set()).update(h.get("terms", []))
    strong = [c for c in dict.fromkeys(h["card"] for h in hits) if len(terms[c]) >= min_terms]
    return [h for h in hits if h["card"] in strong][:limit]


def format_hits(hits: list[dict], index: dict) -> str:
    lines = []
    order = list(dict.fromkeys(h["card"] for h in hits))
    for h in sorted(hits, key=lambda h: order.index(h["card"])):
        meta = index["cards"][h["card"]]
        tag = "" if meta["cost"] == "free" else f" [{meta['cost']}]"
        label = {"Cannot or untested": "cannot", "Combines with": "combines", "summary": "is",
                 "Proven": "proven"}.get(h["section"], "part")
        lines.append(f"- {h['card']}{tag} ({label}): {h['text'][:220]}")
    return "\n".join(lines)


# ---------------------------------------------------------------- eval


def run_eval(index: dict | None = None, verbose: bool = True) -> tuple[int, int]:
    index = index or build_index(load_cards())
    cases = json.loads(EVAL.read_text(encoding="utf-8"))["cases"]
    ok = 0
    for case in cases:
        hits = search(case["request"], limit=case.get("k", 8), index=index)
        found = {h["card"] for h in hits}
        texts = " ".join(h["text"].lower() for h in hits)
        need_cards = set(case.get("cards", []))
        need_text = [t.lower() for t in case.get("parts", [])]
        good = need_cards <= found and all(t in texts for t in need_text)
        ok += good
        if verbose and not good:
            print(f"MISS  {case['request']}\n      want cards {sorted(need_cards - found)} parts "
                  f"{[t for t in need_text if t not in texts]}; got {sorted(found)}")
    if verbose:
        print(f"eval: {ok}/{len(cases)} requests found their known parts")
    return ok, len(cases)


# ---------------------------------------------------------------- commands


def cmd_check(args) -> int:
    cards = load_cards()
    deps = dependencies()
    problems = check_scope(cards)
    for card in cards:
        problems += check_card(card, deps)
    fresh = build_index(cards)
    if not INDEX.is_file() or load_index() != json.loads(json.dumps(fresh)):
        problems.append("docs/capabilities/index.json is out of date; run: python scripts/capabilities.py build")
    ok, total = run_eval(fresh, verbose=False)
    if ok < total:
        problems.append(f"eval: {total - ok} of {total} known requests no longer find their parts "
                        "(python scripts/capabilities.py eval)")
    for p in problems:
        print(f"capabilities: {p}")
    print(f"capabilities: {len(cards)} cards, {len(problems)} problem(s)")
    return 1 if problems else 0


def cmd_build(args) -> int:
    cards = load_cards()
    INDEX.write_text(json.dumps(build_index(cards), indent=0, sort_keys=True) + "\n", encoding="utf-8")
    print(f"capabilities: wrote {INDEX.relative_to(ROOT).as_posix()} ({len(cards)} cards)")
    return 0


def cmd_search(args) -> int:
    index = load_index()
    hits = search(" ".join(args.query), args.limit, index)
    if not hits:
        print("no matching parts; try other words, or read docs/capabilities/README.md")
        return 1
    print(format_hits(hits, index))
    print("\nCards: " + ", ".join(sorted({index['cards'][h['card']]['path'] for h in hits})))
    return 0


def cmd_refresh(args) -> int:
    cards = {c["id"]: c for c in load_cards()}
    ids = args.ids or [c for c, card in cards.items()
                       if not str(card.get("inventory", "")).startswith(("none", "agent-listed"))]
    bad = 0
    for cid in ids:
        if cid not in cards:
            print(f"unknown card {cid}")
            bad += 1
            continue
        try:
            parts = refresh_card(cards[cid])
            print(f"ok      {cid}: {len(parts)} parts")
        except (RuntimeError, OSError, subprocess.SubprocessError, ValueError) as e:
            print(f"skip    {cid}: {e}")
            bad += args.strict
    return 1 if bad else 0


def cmd_inventory_set(args) -> int:
    cards = {c["id"]: c for c in load_cards()}
    if args.id not in cards:
        print(f"unknown card {args.id}")
        return 1
    parts = [ln.strip().split()[0] for ln in Path(args.file).read_text(encoding="utf-8").splitlines() if ln.strip()]
    write_inventory(cards[args.id], parts, f"agent-listed:{args.source}")
    print(f"ok      {args.id}: {len(set(parts))} parts from {args.source}")
    return 0


def cmd_eval(args) -> int:
    ok, total = run_eval(build_index(load_cards()))
    return 0 if ok == total else 1


def cmd_list(args) -> int:
    deps = dependencies()
    for card in load_cards():
        problems = check_card(card, deps)
        _, parts = read_inventory(card["id"])
        print(f"{card['id']:24} {card['kind']:9} {card['cost']:6} audited {card['audited']}  {len(parts):4} parts  "
              f"{'ok' if not problems else str(len(problems)) + ' problem(s)'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("check").set_defaults(fn=cmd_check)
    sp.add_parser("build").set_defaults(fn=cmd_build)
    s = sp.add_parser("search")
    s.add_argument("query", nargs="+")
    s.add_argument("--limit", type=int, default=10)
    s.set_defaults(fn=cmd_search)
    r = sp.add_parser("refresh")
    r.add_argument("ids", nargs="*")
    r.add_argument("--strict", action="store_true", help="fail when a tool cannot be listed here")
    r.set_defaults(fn=cmd_refresh)
    i = sp.add_parser("inventory-set")
    i.add_argument("id")
    i.add_argument("file")
    i.add_argument("--source", default="agent session tool list")
    i.set_defaults(fn=cmd_inventory_set)
    sp.add_parser("eval").set_defaults(fn=cmd_eval)
    sp.add_parser("list").set_defaults(fn=cmd_list)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
