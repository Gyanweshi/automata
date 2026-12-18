"""--format json prints only the JSON on stdout, so another program can read it; status lines go to stderr."""
from __future__ import annotations

import json
import sys

import agency_common.brand_loader as brand_loader
from agency_storyboard import cli
from conftest import make_brand


def test_storyboard_json_stdout_is_only_json(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(brand_loader, "load_brand", lambda slug, brands_dir=None: make_brand())
    monkeypatch.setattr(sys, "argv", ["agency-storyboard", "--brand", "snapshot-brand", "--type", "reel",
                                      "--topic", "t", "--tool", "veo", "--duration", "60", "--no-markdown",
                                      "--workspace", str(tmp_path), "--format", "json"])
    cli.main()
    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert sum(s["duration_seconds"] for s in data["scenes"]) == 60
    assert "Storyboard written:" in captured.err


def test_storyboard_summary_still_prints_status_on_stdout(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(brand_loader, "load_brand", lambda slug, brands_dir=None: make_brand())
    monkeypatch.setattr(sys, "argv", ["agency-storyboard", "--brand", "snapshot-brand", "--type", "post",
                                      "--topic", "t", "--no-markdown", "--workspace", str(tmp_path)])
    cli.main()
    assert "Storyboard written:" in capsys.readouterr().out
