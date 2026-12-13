"""Capability cards: every tool has a complete card, search finds known parts, and the hook adds them."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture(scope="module")
def cap():
    spec = importlib.util.spec_from_file_location("capabilities", ROOT / "scripts" / "capabilities.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["capabilities"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_repo_cards_pass_the_check(cap):
    """No tool without a card, no undescribed part, no stale pin, index current, eval complete."""
    cards = cap.load_cards()
    problems = cap.check_scope(cards)
    deps = cap.dependencies()
    for card in cards:
        problems += cap.check_card(card, deps)
    assert problems == []
    assert cap.load_index() == json.loads(json.dumps(cap.build_index(cards)))
    ok, total = cap.run_eval(verbose=False)
    assert total >= 15 and ok == total


def test_card_must_name_every_part(cap, tmp_path, monkeypatch):
    monkeypatch.setattr(cap, "INVENTORY", tmp_path)
    card_path = tmp_path / "demo.md"
    card_path.write_text(
        "---\nid: demo\nname: Demo\nkind: script\ncost: free\ncovers: [\"script:scripts/demo.py\"]\n"
        "audited: 2099-01-01\nsources_read: [\"demo.py\"]\ninventory: python:scripts/demo.py\n---\n"
        "## Parts\n- render with `--size`; the `scene3d_*` family\n## Combines with\n- x\n## Proven\n- x\n"
        "## Cannot or untested\n- x\n## Log\n- x\n", encoding="utf-8")
    card = cap.parse_card(card_path)
    cap.write_inventory(card, ["render", "--size", "--fps", "scene3d_add", "sc_x"], "test")
    problems = cap.check_card(card, {})
    missing = next(p for p in problems if "not described" in p)
    assert "--fps" in missing and "sc_x" in missing
    assert "render" not in missing.split(":", 2)[-1].split(", ") and "scene3d_add" not in missing


def test_short_wildcards_do_not_cover(cap):
    card = {"_body": "covers `*` and `ab*` and `video_*`"}
    assert cap.card_globs(card) == ["video_*"]


def test_chat_prompts_add_nothing_and_requests_add_parts(cap):
    index = cap.load_index()
    for chat in ("okay then complete the whole build", "yes do it", "commit and push the branch"):
        assert cap.prompt_hits(chat, index) == []
    hits = cap.prompt_hits("realistic steel balls spinning in his hands with desert sand", index)
    assert "shader-plates" in {h["card"] for h in hits}
    assert any(h["section"] == "Cannot or untested" and "hands" in h["text"] for h in hits)


def test_prompt_hook_injects_parts():
    payload = json.dumps({"session_id": "", "prompt": "slow fog loop behind the product"})
    out = subprocess.run([sys.executable, str(ROOT / "scripts/hooks/skill_routing_context.py"), "prompt"],
                         input=payload, capture_output=True, text=True, check=True)
    context = json.loads(out.stdout)["hookSpecificOutput"]["additionalContext"]
    assert "Capability parts" in context and "shader-plates" in context
