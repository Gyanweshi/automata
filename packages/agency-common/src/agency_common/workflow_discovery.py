"""Read-only discovery of repo skills, shared by runtimes."""
from __future__ import annotations

import json
from pathlib import Path

import frontmatter
import yaml


def repo_root() -> Path:
    for origin in (Path(__file__).resolve(), Path.cwd()):
        for parent in (origin, *origin.parents):
            if (parent / "AGENTS.md").is_file() and (parent / "skills").is_dir():
                return parent
    raise FileNotFoundError("Automata repo not found; run from a checkout with AGENTS.md and skills/.")


def skill_roots(root: Path) -> list[Path]:
    return [root / "skills", root / ".agents/skills", root / ".claude/skills"]


def workflow_catalog(root: Path | None = None) -> dict:
    root = root or repo_root()
    skills = {}
    errors = []
    for directory in skill_roots(root):
        for path in sorted(directory.glob("*/SKILL.md")):
            try:
                note = frontmatter.load(path)
                name = note.get("name", path.parent.name)
                skills.setdefault(name, {"name": name, "description": note.get("description", ""),
                                         "path": str(path.resolve())})
            except (OSError, ValueError, yaml.YAMLError) as exc:
                errors.append({"path": str(path), "error": str(exc)})
    return {"policy": str(root / "AGENTS.md"), "skills": list(skills.values()), "errors": errors,
            "note": "Also consult the session's installed skill/tool catalog."}


def discover_workflows() -> str:
    try:
        return json.dumps(workflow_catalog(), ensure_ascii=False, indent=2)
    except (OSError, ValueError) as exc:
        return f"Workflow discovery unavailable: {exc}"


def search_capabilities(request: str, limit: int = 8) -> str:
    """Tool parts that match a request, from the repo's capability cards (docs/capabilities/)."""
    try:
        import importlib.util
        root = repo_root()
        spec = importlib.util.spec_from_file_location("automata_capabilities", root / "scripts" / "capabilities.py")
        if spec is None or spec.loader is None:
            return "Capability search unavailable: scripts/capabilities.py is missing."
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        index = module.load_index()
        hits = module.search(request, limit=int(limit), index=index)
        if not hits:
            return "No matching tool parts. Try other words, or read docs/capabilities/README.md."
        cards = sorted({index["cards"][h["card"]]["path"] for h in hits})
        return (module.format_hits(hits, index) + "\n\nRead a card with read_workflow: " + ", ".join(cards)
                + "\nMap every part of the request to a tool part before saying it can or cannot be done.")
    except (OSError, ValueError, KeyError) as exc:
        return f"Capability search unavailable: {exc}"


def read_workflow(path: str) -> str:
    """Read instructions/references, never arbitrary project secrets or binaries."""
    try:
        root = repo_root()
        target = (root / path).resolve()
        allowed_dirs = [p.resolve() for p in skill_roots(root)] + [(root / "mcp/agents").resolve(),
                                                                   (root / "docs/capabilities").resolve()]
        allowed_files = {root / "AGENTS.md"}
        if target not in allowed_files and not any(target.is_relative_to(p) for p in allowed_dirs):
            return "Workflow read denied: choose an instruction or reference path from discovery."
        if target.suffix.lower() not in {".md", ".json", ".yaml", ".yml", ".txt"}:
            return "Workflow read denied: only text instructions and reference data are supported."
        return target.read_text(encoding="utf-8")
    except (OSError, ValueError) as exc:
        return f"Workflow read failed: {exc}"
