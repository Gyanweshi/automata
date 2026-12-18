"""Instagram content carries no hashtags: not the brand's own groups, not research's competitor tags."""
from agency_common.models import (
    BrandHashtagGroups, BrandPlatformConfig, BrandPlatforms, BrandProfile, HashtagTrend, PlatformResearch,
    ResearchOutput,
)
from agency_content.writers.instagram import InstagramWriter


def _brand_and_research():
    groups = BrandHashtagGroups(branded=["maplestore"], niche=["refurbishediphone", "usediphone"], broad=["iphone"])
    brand = BrandProfile(name="Maple", slug="maple",
                         platforms=BrandPlatforms(instagram=BrandPlatformConfig(handle="@maple", hashtag_groups=groups)))
    research = ResearchOutput(brand_slug="maple", run_id="r1", platforms={"instagram": PlatformResearch(
        platform="instagram", trending_hashtags=[HashtagTrend(tag="cashify"), HashtagTrend(tag="tetro")])})
    return brand, research


def test_no_hashtags_on_any_instagram_piece():
    brand, research = _brand_and_research()
    writer = InstagramWriter(brand)
    pieces = [writer.caption_brief("x", research=research), writer.carousel_brief("x", research=research),
              writer.reel_script_brief("x", research=research),
              writer.reel_script_brief("x", research=research, framework="retention")]
    for piece in pieces:
        assert piece.hashtags == []
        for tag in ("maplestore", "refurbishediphone", "usediphone", "cashify", "tetro"):
            assert tag not in piece.body


def test_caption_brief_says_no_hashtags():
    brand, research = _brand_and_research()
    body = InstagramWriter(brand).caption_brief("x", research=research).body
    assert "**Hashtags**: none" in body
