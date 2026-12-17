"""Characterization tests: lock the exact text of the research summary, the research note and its canvas sections.

Each case renders fixed inputs and compares the result character for character with a saved file in
tests/snapshots/. A change to any heading, blank line, order or truncation fails the test.

After an intended change to the output, rewrite the saved files and review the diff before committing:
    UPDATE_SNAPSHOTS=1 python -m pytest packages/agency-research/tests/test_research_output_snapshots.py
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from agency_common.models import (
    AdjacencyInsight,
    AdjacencyReport,
    AdLibraryAd,
    AdLibraryReport,
    BrandPlatformConfig,
    BrandPlatforms,
    BrandProfile,
    CommentAnalysis,
    CommentCluster,
    CommunityPost,
    CompetitorAnalysis,
    ContentTheme,
    HashtagTrend,
    ListeningNodeReport,
    PlatformResearch,
    PostData,
    ResearchOutput,
    SentimentReport,
    VisualDNA,
)
from agency_research.agent import ResearchAgent
from agency_research.outputs import _render_markdown, _research_sections

SNAPSHOT_DIR = Path(__file__).parent / "snapshots"
UPDATE = os.environ.get("UPDATE_SNAPSHOTS") == "1"
FIXED_TIME = "2026-01-01T00:00:00"

KINDS = (("research_summary", ".md"), ("research_note", ".md"), ("research_canvas_sections", ".json"))
OPTIONAL_SECTIONS = ("listening_node", "ad_library", "visual_dna", "comment_analysis", "adjacency_report")


# ---------------------------------------------------------------------------
# Fixed inputs
# ---------------------------------------------------------------------------

def _brand() -> BrandProfile:
    return BrandProfile(
        slug="snapshot-brand",
        name="Snapshot Brand",
        platforms=BrandPlatforms(instagram=BrandPlatformConfig(handle="@snapshot")),
    )


def _instagram_full() -> PlatformResearch:
    long_caption = "Morning routine for busy parents.\nStep one: " + "plan the week ahead, " * 8
    alpha_posts = [
        # A joint post: on @alpha's grid, posted by a creator.
        PostData(platform="instagram", post_id="p1", url="https://www.instagram.com/creatorx/reel/p1/",
                 caption=long_caption, likes=5400, comments=310, media_type="reel", owner="creatorx"),
        PostData(platform="instagram", post_id="p3", url="https://www.instagram.com/alpha/p/p3/",
                 caption="Exactly 120 " + "x" * 108, likes=1500, comments=40, media_type="carousel", owner="alpha"),
    ]
    beta_posts = [
        PostData(platform="instagram", post_id="p2", caption="Short one", likes=900, comments=12),
        PostData(platform="instagram", post_id="p4", caption="Low performer", likes=10, comments=0),
    ]
    # From a hashtag page, made by some other account: most liked overall, yet never a competitor's post.
    hashtag_post = PostData(platform="instagram", post_id="h1", caption="Viral post by another account",
                            likes=99000, comments=900, media_type="image")
    return PlatformResearch(
        platform="instagram",
        scraped_at=FIXED_TIME,
        competitors=[
            CompetitorAnalysis(
                handle="@alpha", platform="instagram", follower_count=125000, avg_likes=3400.4,
                content_types={"reel": 12, "carousel": 5, "image": 2},
                posting_frequency="4x per week", top_posts=alpha_posts,
                scrape_status="ok", profile_source_text="125K followers · 300 following",
                profile_seen_at="2026-01-01T09:30:05Z",
            ),
            CompetitorAnalysis(
                handle="@beta", platform="instagram", follower_count=8800, avg_likes=410.6,
                content_types={"carousel": 9, "reel": 3, "story": 1}, top_posts=beta_posts,
                scrape_status="ok", profile_source_text="page metadata: 8,800 Followers, 120 Following, 410 Posts",
                profile_seen_at="2026-01-01T09:31:40Z",
            ),
            # No follower count or likes read: the tables must show n/a, not 0.
            CompetitorAnalysis(handle="@gamma", platform="instagram", follower_count=0, scrape_status="gated",
                               profile_seen_at="2026-01-01T09:33:12Z",
                               evidence_screenshot="workspace/snapshot-brand/research/evidence/run/instagram-gamma.jpg"),
        ],
        trending_hashtags=[
            *[HashtagTrend(tag=f"#rising{i}", post_count=40 - i, avg_likes=120.5 + i,
                           trend_direction="rising") for i in range(7)],
            *[HashtagTrend(tag=f"#stable{i}", post_count=20 + i, avg_likes=80.0,
                           trend_direction="stable") for i in range(6)],
            HashtagTrend(tag="#fading", post_count=3, avg_likes=9.9, trend_direction="declining"),
        ],
        content_themes=[ContentTheme(theme=f"Theme {i}", keywords=["a", "b"], frequency=10 - i)
                        for i in range(8)],
        sentiment=SentimentReport(positive_pct=61.5, neutral_pct=30.0, negative_pct=8.5, sample_size=212),
        raw_posts=[*alpha_posts, *beta_posts, hashtag_post],
    )


def _linkedin_partial() -> PlatformResearch:
    """Competitors present but none with engagement; no hashtags, themes, sentiment or posts."""
    return PlatformResearch(
        platform="linkedin",
        scraped_at=FIXED_TIME,
        competitors=[CompetitorAnalysis(handle="delta-co", platform="linkedin", follower_count=4200)],
    )


def _tiktok_empty() -> PlatformResearch:
    return PlatformResearch(platform="tiktok", scraped_at=FIXED_TIME)


def _listening_full() -> ListeningNodeReport:
    return ListeningNodeReport(
        scraped_at=FIXED_TIME,
        sources=["reddit", "quora"],
        posts=[CommunityPost(source="reddit", title=f"Thread {i}") for i in range(3)],
        top_questions=[f"Question {i}?" for i in range(12)],
        recurring_debates=[f"Debate {i}" for i in range(7)],
        emerging_keywords=[f"kw{i}" for i in range(16)],
    )


def _ad_library_full() -> AdLibraryReport:
    return AdLibraryReport(
        scraped_at=FIXED_TIME,
        ads=[
            AdLibraryAd(page_name="Alpha", days_running=45, hook="Stop wasting | your mornings",
                        ad_copy="ignored because hook is set"),
            AdLibraryAd(page_name="Beta", days_running=90, ad_copy="No hook, so the ad copy is used and cut at sixty chars"),
            AdLibraryAd(page_name="Gamma", days_running=45, hook="Tie on days keeps input order"),
            *[AdLibraryAd(page_name=f"Filler {i}", days_running=31 + i, hook=f"Hook {i}") for i in range(7)],
        ],
        winning_angles=[f"Angle {i}" for i in range(10)],
        top_ctas=["Shop now", "Learn more", "Sign up", "Book", "Get offer", "Download"],
    )


def _visual_dna_full() -> VisualDNA:
    return VisualDNA(
        analyzed_at=FIXED_TIME,
        dominant_aesthetic="Warm natural light, handheld",
        color_palette_trend="Muted earth tones",
        typography_trend="Bold sans captions",
        pacing_trend="Fast cuts under 2s",
        industry_standard_aesthetic="Studio-lit product close-ups",
        pattern_interrupt_opportunity="Slow single-take shots",
    )


def _comment_analysis_full() -> CommentAnalysis:
    return CommentAnalysis(
        analyzed_at=FIXED_TIME,
        clusters=[
            CommentCluster(category="pain_points", items=[f"Pain {i}" for i in range(7)]),
            CommentCluster(category="questions", items=[]),  # empty cluster: skipped
            CommentCluster(category="praise", items=["Love the tone"]),
        ],
        content_pillars=["How-to", "Behind the scenes"],
    )


def _adjacency_full() -> AdjacencyReport:
    return AdjacencyReport(
        analyzed_at=FIXED_TIME,
        insights=[
            AdjacencyInsight(source_industry=f"Industry {i}", trend_or_narrative=f"Trend {i}",
                             how_to_adapt=f"Adapt {i}", readiness_to_cross="high" if i % 2 else "")
            for i in range(6)
        ],
        top_opportunities=[f"Opportunity {i}" for i in range(5)],
    )


def _minimal_sections() -> dict:
    """Each optional section passes its gate (posts, ads, aesthetic, clusters, insights) with every sub-list empty."""
    return {
        "listening_node": ListeningNodeReport(posts=[CommunityPost(source="reddit")]),
        "ad_library": AdLibraryReport(ads=[AdLibraryAd(page_name="Solo")]),
        "visual_dna": VisualDNA(dominant_aesthetic="Plain"),
        "comment_analysis": CommentAnalysis(clusters=[CommentCluster(category="misc", items=["One"])]),
        "adjacency_report": AdjacencyReport(insights=[AdjacencyInsight(source_industry="Retail")]),
    }


def _present_but_empty_sections() -> dict:
    """Each optional section object exists but fails its gate, so nothing should render."""
    return {
        "listening_node": ListeningNodeReport(top_questions=["Asked but no posts?"]),
        "ad_library": AdLibraryReport(winning_angles=["Angle without ads"]),
        "visual_dna": VisualDNA(color_palette_trend="Colour without aesthetic"),
        "comment_analysis": CommentAnalysis(content_pillars=["Pillar without clusters"]),
        "adjacency_report": AdjacencyReport(top_opportunities=["Opportunity without insights"]),
    }


def _full_sections() -> dict:
    return {
        "listening_node": _listening_full(),
        "ad_library": _ad_library_full(),
        "visual_dna": _visual_dna_full(),
        "comment_analysis": _comment_analysis_full(),
        "adjacency_report": _adjacency_full(),
    }


def _output(platforms: dict[str, PlatformResearch], sections: dict | None = None, *,
            summary: str = "", themes: list[ContentTheme] | None = None) -> ResearchOutput:
    return ResearchOutput(
        brand_slug="snapshot-brand",
        run_id="run-snapshot",
        created_at=FIXED_TIME,
        platforms=platforms,
        cross_platform_themes=themes or [],
        summary=summary,
        **(sections or {}),
    )


def _all_platforms() -> dict[str, PlatformResearch]:
    return {"instagram": _instagram_full(), "linkedin": _linkedin_partial()}


def _cross_themes() -> list[ContentTheme]:
    return [ContentTheme(theme=f"Cross {i}", keywords=["one", "two", "three", "four"], frequency=20 - i)
            for i in range(12)]


CASES: dict[str, ResearchOutput] = {
    "full": _output(_all_platforms(), _full_sections(), summary="Short summary line.", themes=_cross_themes()),
    "empty": _output({}),
    "partial_platforms": _output({"linkedin": _linkedin_partial(), "tiktok": _tiktok_empty()}),
    "sections_minimal": _output({}, _minimal_sections()),
    "sections_present_but_empty": _output({}, _present_but_empty_sections()),
    **{f"only_{name}": _output({}, {name: _full_sections()[name]}) for name in OPTIONAL_SECTIONS},
    **{f"without_{name}": _output(_all_platforms(), {k: v for k, v in _full_sections().items() if k != name})
       for name in OPTIONAL_SECTIONS},
}


# ---------------------------------------------------------------------------
# Snapshot comparison
# ---------------------------------------------------------------------------

def _check(kind: str, case: str, actual: str, suffix: str = ".md") -> None:
    path = SNAPSHOT_DIR / kind / f"{case}{suffix}"
    if UPDATE or not path.exists():
        if not UPDATE:
            pytest.fail(f"Missing snapshot {path}. Run with UPDATE_SNAPSHOTS=1 to create it, then review it.")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(actual, encoding="utf-8", newline="\n")
        return
    # read_text uses universal newlines, so a CRLF checkout (core.autocrlf) still compares equal.
    expected = path.read_text(encoding="utf-8")
    assert actual == expected


def _summary(output: ResearchOutput) -> str:
    agent = ResearchAgent(dry_run=True)
    return agent._generate_summary(
        _brand(),
        output.platforms,
        listening_node=output.listening_node,
        ad_library=output.ad_library,
        visual_dna=output.visual_dna,
        comment_analysis=output.comment_analysis,
        adjacency_report=output.adjacency_report,
    )


@pytest.mark.parametrize("case", sorted(CASES))
def test_research_summary_text_is_unchanged(case):
    _check("research_summary", case, _summary(CASES[case]))


@pytest.mark.parametrize("case", sorted(CASES))
def test_research_note_markdown_is_unchanged(case):
    _check("research_note", case, _render_markdown(CASES[case]))


@pytest.mark.parametrize("case", sorted(CASES))
def test_research_canvas_sections_are_unchanged(case):
    sections = json.dumps(_research_sections(CASES[case]), indent=2, ensure_ascii=False) + "\n"
    _check("research_canvas_sections", case, sections, ".json")


def test_every_saved_snapshot_has_a_case():
    """A snapshot file whose case was deleted or renamed would otherwise sit unchecked."""
    saved = {p.relative_to(SNAPSHOT_DIR).as_posix() for p in SNAPSHOT_DIR.rglob("*") if p.is_file()}
    expected = {f"{kind}/{case}{suffix}" for kind, suffix in KINDS for case in CASES}
    assert saved - expected == set()
