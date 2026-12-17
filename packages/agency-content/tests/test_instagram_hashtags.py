"""Instagram captions get at most 5 hashtags, from the brand's own groups only."""
from agency_common.models import (
    BrandPlatformConfig, BrandPlatforms, BrandProfile, BrandHashtagGroups, HashtagTrend, PlatformResearch, ResearchOutput,
)
from agency_content.writers.instagram import MAX_HASHTAGS, InstagramWriter


def test_at_most_five_hashtags_and_never_a_competitors_tag():
    groups = BrandHashtagGroups(branded=["maplestore", "maple"], niche=["refurbishediphone", "usediphone", "iphonedeals",
                                                                  "extra"], broad=["iphone", "apple", "tech"])
    brand = BrandProfile(name="Maple", slug="maple",
                         platforms=BrandPlatforms(instagram=BrandPlatformConfig(handle="@maple", hashtag_groups=groups)))
    research = ResearchOutput(brand_slug="maple", run_id="r1", platforms={"instagram": PlatformResearch(
        platform="instagram", trending_hashtags=[HashtagTrend(tag="cashify"), HashtagTrend(tag="tetro")])})
    tags = InstagramWriter(brand)._select_hashtags(research)
    assert len(tags) == MAX_HASHTAGS == 5
    assert tags == ["maplestore", "refurbishediphone", "usediphone", "iphonedeals", "iphone"]
    assert not {"cashify", "tetro"} & set(tags)
