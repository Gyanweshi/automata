"""The research pipeline reports no engagement rate: public counts mix paid boosts with organic reach.

These tests check that the analysis steps still run without it, that their output carries no engagement
fields, and that research JSON saved before the removal still loads.
"""
from __future__ import annotations

from agency_common.models import (
    BrandPlatformConfig,
    BrandPlatforms,
    BrandProfile,
    CompetitorAnalysis,
    ContentTheme,
    FrameworksOutput,
    HashtagTrend,
    PlatformResearch,
    ResearchOutput,
)
from agency_research.frameworks import FrameworkOrchestrator


def _brand() -> BrandProfile:
    return BrandProfile(
        slug="frameworks-brand",
        name="Frameworks Brand",
        platforms=BrandPlatforms(instagram=BrandPlatformConfig(handle="@frameworks")),
    )


def _research() -> ResearchOutput:
    return ResearchOutput(
        brand_slug="frameworks-brand",
        run_id="run-frameworks",
        platforms={
            "instagram": PlatformResearch(
                platform="instagram",
                competitors=[
                    CompetitorAnalysis(handle="@alpha", platform="instagram", follower_count=125000,
                                       content_types={"reel": 12, "carousel": 5}, posting_frequency="4x per week"),
                    CompetitorAnalysis(handle="@beta", platform="instagram",
                                       content_types={"carousel": 9, "image": 1}),
                ],
                content_themes=[ContentTheme(theme="Routines"), ContentTheme(theme="Pricing")],
                trending_hashtags=[HashtagTrend(tag="#mornings", post_count=40, trend_score=0.7)],
            )
        },
    )


def test_frameworks_run_and_report_no_engagement():
    output = FrameworkOrchestrator().run(_research(), _brand(), force=True)

    # The orchestrator logs and swallows framework errors, so a broken step would show up as None.
    assert output.content_audit is not None
    assert output.hashtag_landscape is not None
    assert [r.handle for r in output.content_audit.rows] == ["@alpha", "@beta"]
    assert output.content_audit.rows[0].format_mix == {"reel": 12, "carousel": 5}
    # Only @alpha posts reels (12 of them) and only @beta posts images: both are formats one competitor posts.
    assert output.content_audit.coverage_gaps == ["image", "reel"]
    assert output.content_audit.summary == (
        "2 competitors audited across 1 platform(s). Formats only one competitor posts: image, reel.")
    assert "engagement" not in output.model_dump_json().lower()


def test_research_saved_before_the_removal_still_loads():
    old_competitor = {"handle": "@alpha", "platform": "instagram", "follower_count": 100,
                      "avg_engagement_rate": 3.1}
    old_frameworks = {
        "brand_slug": "frameworks-brand",
        "engagement_benchmark": {"industry_avg_er": 2.5, "rows": [], "summary": "Leader: @alpha"},
        "content_audit": {"rows": [{"handle": "@alpha", "platform": "instagram", "engagement_leader": True}],
                          "opportunity_formats": ["reel"]},
    }

    competitor = CompetitorAnalysis.model_validate(old_competitor)
    frameworks = FrameworksOutput.model_validate(old_frameworks)

    assert competitor.follower_count == 100
    assert frameworks.content_audit.rows[0].handle == "@alpha"
    assert "engagement" not in frameworks.model_dump_json().lower()
    assert "engagement" not in competitor.model_dump_json().lower()
