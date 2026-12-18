"""--format json prints only the JSON on stdout, so another program can read it; status lines go to stderr."""
from __future__ import annotations

import json
import sys

import agency_common.brand_loader as brand_loader
from agency_common.models import BrandPlatformConfig, BrandPlatforms, BrandProfile, ResearchOutput
from agency_research import cli
from agency_research.agent import ResearchAgent


def test_research_json_stdout_is_only_json(monkeypatch, capsys, tmp_path):
    brand = BrandProfile(name="Maple", slug="maple", platforms=BrandPlatforms(instagram=BrandPlatformConfig(handle="@m")))
    monkeypatch.setattr(brand_loader, "load_brand", lambda slug, brands_dir=None: brand)
    # No scraping: the run returns a fixed result.
    monkeypatch.setattr(ResearchAgent, "run",
                        lambda self, brand, **kwargs: ResearchOutput(brand_slug="maple", run_id="r1", summary="s"))
    monkeypatch.setattr(sys, "argv", ["agency-research", "--brand", "maple", "--no-markdown",
                                      "--workspace", str(tmp_path), "--format", "json"])
    cli.main()
    captured = capsys.readouterr()
    assert json.loads(captured.out)["run_id"] == "r1"
    assert "Running research for" in captured.err and "Research complete" in captured.err
