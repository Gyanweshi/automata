"""--format json prints only the JSON on stdout, so another program can read it; status lines go to stderr."""
from __future__ import annotations

import json
import sys

import agency_common.brand_loader as brand_loader
from agency_common.models import BrandPlatformConfig, BrandPlatforms, BrandProfile
from agency_content import cli


def test_content_json_stdout_is_only_json(monkeypatch, capsys, tmp_path):
    brand = BrandProfile(name="Maple", slug="maple", platforms=BrandPlatforms(instagram=BrandPlatformConfig(handle="@m")))
    monkeypatch.setattr(brand_loader, "load_brand", lambda slug, brands_dir=None: brand)
    monkeypatch.setattr(sys, "argv", ["agency-content", "--brand", "maple", "--platform", "instagram",
                                      "--type", "caption", "--topic", "t", "--no-markdown",
                                      "--workspace", str(tmp_path), "--format", "json"])
    cli.main()
    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert data["brand_slug"] == "maple" and data["pieces"]
    assert "Content briefs written:" in captured.err
