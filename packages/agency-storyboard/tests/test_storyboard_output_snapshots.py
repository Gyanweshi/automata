"""Characterization tests: lock the exact storyboard vault note and canvas board for fixed inputs.

Each case runs StoryboardAgent.run on a fixed brand, then compares the rendered note and canvas character for
character with a saved file in tests/snapshots/. These lock what the agent produces today, known faults
included (see test_storyboard_suspected_bugs.py); a fix that changes the output updates the snapshot too.

After an intended change to the output, rewrite the saved files and review the diff before committing:
    UPDATE_SNAPSHOTS=1 python -m pytest packages/agency-storyboard/tests/test_storyboard_output_snapshots.py
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from agency_storyboard.outputs import _render_markdown, storyboard_canvas, write_storyboard_output

SNAPSHOT_DIR = Path(__file__).parent / "snapshots"
UPDATE = os.environ.get("UPDATE_SNAPSHOTS") == "1"
KINDS = (("storyboard_note", ".md"), ("storyboard_canvas", ".json"))

CASES = {
    "carousel_magnific": dict(content_type="carousel", topic="5 slow-morning habits", tool="magnific_image",
                              slide_count=4),
    "reel_seedance": dict(content_type="reel", topic="morning routine", tool="seedance", duration_seconds=30),
    "post_nano_banana": dict(content_type="post", topic="launch day", tool="nano_banana_2"),
    "image_gpt_with_copy": dict(content_type="image", topic="a ceramic cup on a linen table", tool="gpt_image_2",
                                setting="sunlit kitchen", composition="top-down", use_case="Instagram static post",
                                copy="Slow mornings"),
    "image_nano_cinematic": dict(content_type="image", topic="a ceramic cup", tool="nano_banana_pro",
                                 use_case="Instagram story", detail_mode="cinematic_verbose"),
    "mood_board": dict(content_type="mood_board", topic="spring"),
}


def _output(agent, brand, case: str):
    kwargs = dict(CASES[case])
    out = agent.run(brand, kwargs.pop("content_type"), kwargs.pop("topic"), **kwargs)
    return out.model_copy(update={"run_id": "2026-01-01_000000", "created_at": "2026-01-01T00:00:00"})


def _check(kind: str, case: str, actual: str, suffix: str) -> None:
    path = SNAPSHOT_DIR / kind / f"{case}{suffix}"
    if UPDATE or not path.exists():
        if not UPDATE:
            pytest.fail(f"Missing snapshot {path}. Run with UPDATE_SNAPSHOTS=1 to create it, then review it.")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(actual, encoding="utf-8", newline="\n")
        return
    # read_text uses universal newlines, so a CRLF checkout (core.autocrlf) still compares equal.
    assert actual == path.read_text(encoding="utf-8")


@pytest.mark.parametrize("case", sorted(CASES))
def test_storyboard_note_is_unchanged(agent, brand, case):
    _check("storyboard_note", case, _render_markdown(_output(agent, brand, case), brand) + "\n", ".md")


@pytest.mark.parametrize("case", sorted(CASES))
def test_storyboard_canvas_is_unchanged(agent, brand, tmp_path, case):
    note = tmp_path / "Brands" / "snapshot-brand" / "Drafts" / "Storyboards" / "2026-01-01_000000-storyboard.md"
    board = storyboard_canvas(_output(agent, brand, case), note).to_dict()
    _check("storyboard_canvas", case, json.dumps(board, indent=2, ensure_ascii=False) + "\n", ".json")


def test_every_saved_snapshot_has_a_case():
    """A snapshot file whose case was deleted or renamed would otherwise sit unchecked."""
    saved = {p.relative_to(SNAPSHOT_DIR).as_posix() for p in SNAPSHOT_DIR.rglob("*") if p.is_file()}
    expected = {f"{kind}/{case}{suffix}" for kind, suffix in KINDS for case in CASES}
    assert saved - expected == set()


def test_write_puts_json_in_the_workspace_and_note_plus_canvas_beside_each_other(agent, brand, tmp_path):
    from agency_common.workspace import WorkspaceManager

    out = _output(agent, brand, "carousel_magnific")
    drafts = tmp_path / "vault" / "Brands" / "snapshot-brand" / "Drafts" / "Storyboards"
    json_path, md_path = write_storyboard_output(out, WorkspaceManager(tmp_path / "workspace"), brand,
                                                 markdown_dir=drafts)
    assert json_path.exists() and json_path.is_relative_to(tmp_path / "workspace")
    assert md_path == drafts / "2026-01-01_000000-storyboard.md" and md_path.exists()
    assert md_path.with_suffix(".canvas").exists()
    import yaml

    text = md_path.read_text(encoding="utf-8")
    assert text.startswith("---\n")
    frontmatter = yaml.safe_load(text.split("---\n")[1])
    assert frontmatter["status"] == "draft" and frontmatter["type"] == "storyboard"
    assert frontmatter["brand"] == "snapshot-brand"
