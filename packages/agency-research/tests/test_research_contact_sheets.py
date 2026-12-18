"""Contact sheets: each Instagram post's whole first frame, one labelled sheet per competitor, shown in the note."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image

from agency_common.models import CompetitorAnalysis, PlatformResearch, PostData, ResearchOutput
from agency_research.contact_sheet import build_contact_sheet
from agency_research.outputs import _copy_evidence, _render_markdown, research_canvas
from agency_research.scrapers.playwright_instagram import cover_from_page_json


def _candidates(*sizes):
    return [{"url": f"https://cdn/{w}x{h}.jpg", "width": w, "height": h} for w, h in sizes]


def test_cover_is_the_smallest_whole_frame_at_least_480_wide():
    page = {"data": {"items": [
        {"code": "OTHER", "image_versions2": {"candidates": _candidates((1080, 1350), (480, 600))}},
        {"code": "ABC", "media_type": 8, "image_versions2": {"candidates": _candidates(
            (1080, 1350), (720, 900), (640, 800), (480, 600), (320, 400))}},
    ]}}
    assert cover_from_page_json([json.dumps(page)], "ABC") == "https://cdn/480x600.jpg"


def test_cover_falls_back_to_the_largest_small_picture_and_to_nothing():
    small = {"code": "ABC", "image_versions2": {"candidates": _candidates((240, 300), (320, 400))}}
    assert cover_from_page_json(["not json", json.dumps(small)], "ABC") == "https://cdn/320x400.jpg"
    assert cover_from_page_json([json.dumps(small)], "MISSING") == ""


def _picture(path: Path, size, colour) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, colour).save(path, "JPEG")
    return str(path)


def _posts(tmp_path):
    return [
        PostData(platform="instagram", post_id="a", likes=623, timestamp="October 26, 2025", media_type="Reel",
                 image_file=_picture(tmp_path / "a.jpg", (480, 853), (200, 30, 30))),
        PostData(platform="instagram", post_id="b", likes=287, timestamp="November 11, 2025", media_type="Image",
                 image_file=_picture(tmp_path / "b.jpg", (480, 600), (30, 30, 200))),
        PostData(platform="instagram", post_id="c", media_type="Reel"),  # not read: no picture, no likes, no date
    ]


def test_sheet_shows_every_post_whole_in_order(tmp_path):
    sheet = build_contact_sheet(_posts(tmp_path), tmp_path / "sheet.jpg", "@alpha on Instagram")

    with Image.open(sheet) as image:
        assert image.size == (12 + 3 * 228, 64 + 270 + 46 + 12 + 12)
        rgb = image.convert("RGB")
        # cell 1 holds the red reel, fitted (not cropped) inside 216 x 270: grey frame beside it
        assert rgb.getpixel((12 + 108, 64 + 135))[0] > 150
        assert rgb.getpixel((14, 64 + 135)) == pytest.approx((238, 238, 238), abs=6)
        # cell 2 holds the blue 4:5 post filling its cell
        assert rgb.getpixel((12 + 228 + 108, 64 + 135))[2] > 150


def test_no_sheet_when_no_post_has_a_picture(tmp_path):
    posts = [PostData(platform="instagram", post_id="x")]
    assert build_contact_sheet(posts, tmp_path / "sheet.jpg", "t") == "" and not (tmp_path / "sheet.jpg").exists()


def test_note_and_canvas_show_the_sheet(tmp_path):
    sheet = build_contact_sheet(_posts(tmp_path), tmp_path / "evidence" / "contact-instagram-alpha.jpg", "@alpha")
    output = ResearchOutput(brand_slug="x", run_id="2026-12-18_100000", platforms={"instagram": PlatformResearch(
        platform="instagram", competitors=[
            CompetitorAnalysis(handle="@alpha", platform="instagram", contact_sheet=sheet),
            CompetitorAnalysis(handle="@beta", platform="instagram")])})
    vault = tmp_path / "vault"
    (vault / ".obsidian").mkdir(parents=True)
    research_dir = vault / "Brands" / "x" / "Drafts" / "Research"
    links = _copy_evidence(output, research_dir / "attachments")
    note = _render_markdown(output, evidence_links=links)

    link = "Brands/x/Drafts/Research/attachments/2026-12-18_100000-instagram-contact-alpha.jpg"
    assert (vault / link).is_file()
    assert "### Post Images" in note and f"**@alpha**\n\n![[{link}]]" in note and "**@beta**" not in note
    nodes = research_canvas(output, research_dir / "r.md", links).to_dict()["nodes"]
    assert [n["file"] for n in nodes if n["type"] == "file" and n["file"].endswith(".jpg")] == [link]


def test_note_without_sheets_has_no_post_images_section():
    output = ResearchOutput(brand_slug="x", run_id="r", platforms={"instagram": PlatformResearch(
        platform="instagram", competitors=[CompetitorAnalysis(handle="@alpha", platform="instagram")])})
    assert "Post Images" not in _render_markdown(output)


class FakeInstagram:
    """Records the pictures folder it was given and returns one competitor whose post has a picture."""

    def __init__(self, picture: str):
        self.post_images_dir = "unset"
        self.evidence_dir = None
        self.picture = picture

    def research_brand(self, competitor_handles, hashtags, post_count):
        post = PostData(platform="instagram", post_id="p1", url="https://www.instagram.com/alpha/p/p1/",
                        likes=5, timestamp="December 1, 2026", image_file=self.picture)
        return [CompetitorAnalysis(handle="alpha", platform="instagram", top_posts=[post])], []


@pytest.mark.parametrize("sheets", [True, False])
def test_agent_reads_pictures_and_builds_sheets_only_when_asked(tmp_path, sheets):
    from agency_common.models import BrandPlatformConfig, BrandPlatforms, BrandProfile
    from agency_research.agent import ResearchAgent

    brand = BrandProfile(slug="b", name="B", platforms=BrandPlatforms(instagram=BrandPlatformConfig(handle="@b")))
    agent = ResearchAgent(workspace_root=tmp_path / "ws", contact_sheets=sheets)
    agent.ig = FakeInstagram(_picture(tmp_path / "p1.jpg", (480, 600), (0, 120, 0)))
    agent._current_run_id = "run1"
    result = agent._research_instagram(brand, post_count=1)

    evidence = tmp_path / "ws" / "b" / "research" / "evidence" / "run1"
    if sheets:
        assert agent.ig.post_images_dir == evidence / "posts"
        assert result.competitors[0].contact_sheet == str(evidence / "contact-instagram-alpha.jpg")
        assert Path(result.competitors[0].contact_sheet).is_file()
    else:
        assert agent.ig.post_images_dir is None and result.competitors[0].contact_sheet == ""
