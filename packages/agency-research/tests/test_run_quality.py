"""A run that did not read the posts must fail, never report zeros as a result."""
from __future__ import annotations

import importlib.util
import json
import sys
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

import agency_common.brand_loader as brand_loader
import agency_common.obsidian_writer as obsidian_writer
from agency_common.models import (
    BrandPlatformConfig, BrandPlatforms, BrandProfile, CompetitorAnalysis, BrandCompetitors, PlatformResearch, PostData,
    ResearchOutput,
)
from agency_common.output_writer import OutputWriter
from agency_research import cli
from agency_research.agent import ResearchAgent
from agency_research.analyzers.trends import TrendAnalyzer
from agency_research.outputs import _render_markdown
from agency_research.run_quality import dated_posts, failed_reads, post_date, reject_unread

REPO = Path(__file__).resolve().parents[3]


def _long(day: date) -> str:
    return f"{day:%B} {day.day}, {day.year}"


def _post(n: int = 1, stamp: str = "December 29, 2026", **kw) -> PostData:
    return PostData(platform="instagram", post_id=f"p{n}", url=f"https://www.instagram.com/p/p{n}/", timestamp=stamp, **kw)


def _read(handle="acme", posts=None, **kw) -> CompetitorAnalysis:
    kw = {"scrape_status": "ok", "post_count": 50, "follower_count": 900, **kw}
    return CompetitorAnalysis(handle=handle, platform="instagram", top_posts=posts or [], **kw)


def test_posts_without_dates_are_rejected_and_the_profile_counts_kept():
    """The real case: 12 post links from a profile page, all 0 likes and no date, reported as ok."""
    (c,) = reject_unread([_read(posts=[_post(n, "") for n in range(12)], content_types={"Reel": 12})], ["@acme"], 12)
    assert c.scrape_status == "error" and "12 of 12" in c.scrape_error
    assert c.top_posts == [] and c.content_types == {}
    assert c.follower_count == 900


@pytest.mark.parametrize("bad", [
    _read(),                                         # the profile has posts, none came back
    _read(scrape_status="partial", post_count=0),    # neither counts nor posts
    _read(scrape_status="", bio="Error: timed out"),  # a crash that carried no status
])
def test_other_failed_reads_are_marked(bad):
    (c,) = reject_unread([bad], ["acme"], 12)
    assert c.scrape_status == "error" and c.scrape_error


def test_a_competitor_the_scraper_left_out_comes_back_as_failed():
    checked = reject_unread([_read(posts=[_post()])], ["@Acme", "@gone"], 12)
    assert [(c.handle, c.scrape_status) for c in checked] == [("acme", "ok"), ("gone", "error")]


@pytest.mark.parametrize("good", [
    _read(posts=[_post(1), _post(2), _post(3, "")]),
    _read(posts=[_post(likes=0, likes_hidden=True)]),
    _read(posts=[_post()], scrape_status="partial", follower_count=0),  # only the follower count is missing
    _read(post_count=0),                                                # an account with no posts
])
def test_sound_reads_are_left_alone(good):
    before = good.model_copy(deep=True)
    assert reject_unread([good], ["acme"], 12) == [before]


def test_undated_hashtag_posts_are_left_out():
    assert [p.post_id for p in dated_posts([_post(1), _post(2, "")])] == ["p1"]


def test_post_date_reads_every_form():
    assert post_date("November 7, 2026") == post_date("2026-11-07T10:00:00Z") == date(2026, 11, 7)
    assert post_date("December 30", today=date(2027, 1, 2)) == date(2026, 12, 30)
    assert post_date("1w") is None and post_date("") is None


def test_recent_tags_rise_with_instagram_dates_and_one_bad_date_does_not_hide_the_rest():
    today, old = date.today(), date.today() - timedelta(days=200)
    posts = [_post(1, "1w", hashtags=["new"]), _post(2, _long(today), hashtags=["new"]),
             _post(3, _long(today - timedelta(days=2)), hashtags=["new"]),
             _post(4, _long(old), hashtags=["old"]), _post(5, _long(old), hashtags=["old"])]
    trends = {t.tag: t.trend_direction for t in TrendAnalyzer().trending_hashtags(posts)}
    assert trends == {"#new": "rising", "#old": "stable"}


def _brand() -> BrandProfile:
    return BrandProfile(name="Maple", slug="maple", platforms=BrandPlatforms(instagram=BrandPlatformConfig(handle="@m")),
                        competitors=BrandCompetitors(instagram=["@acme"]))


def test_the_agent_applies_the_check_to_any_scraper(tmp_path):
    agent = ResearchAgent(workspace_root=tmp_path, contact_sheets=False)
    agent.ig = SimpleNamespace(research_brand=lambda **kw: ([_read(posts=[_post(1, "")])], [_post(2, "")]))
    research = agent._research_instagram(_brand(), 12)
    assert research.competitors[0].scrape_status == "error" and research.raw_posts == []


def _output(c: CompetitorAnalysis) -> ResearchOutput:
    return ResearchOutput(brand_slug="maple", run_id="r1", summary="s",
                          platforms={"instagram": PlatformResearch(platform="instagram", competitors=[c])})


def _run_cli(monkeypatch, tmp_path, competitor):
    monkeypatch.setattr(brand_loader, "load_brand", lambda slug, brands_dir=None: _brand())
    monkeypatch.setattr(ResearchAgent, "run", lambda self, brand, **kw: _output(competitor))
    monkeypatch.setattr(OutputWriter, "vault_markdown_directory", staticmethod(lambda *a, **kw: tmp_path / kw["status"]))
    committed = []
    monkeypatch.setattr(obsidian_writer, "log_agent_session", lambda **kw: committed.append("session"))
    monkeypatch.setattr(obsidian_writer, "update_brand_memory", lambda **kw: committed.append("memory"))
    monkeypatch.setattr(sys, "argv", ["agency-research", "--brand", "maple", "--workspace", str(tmp_path),
                                      "--commit-vault", "--commit-reason", "test"])
    return committed


def test_a_bad_run_exits_1_names_the_account_and_never_reaches_memory(monkeypatch, tmp_path, capsys):
    committed = _run_cli(monkeypatch, tmp_path, _read(scrape_status="error", scrape_error="posts not read"))
    with pytest.raises(SystemExit) as stop:
        cli.main()
    assert stop.value.code == 1 and committed == []
    assert (tmp_path / "draft").exists() and not (tmp_path / "final").exists()
    assert "@acme: posts not read" in capsys.readouterr().err


def test_a_sound_run_still_finishes(monkeypatch, tmp_path):
    committed = _run_cli(monkeypatch, tmp_path, _read(posts=[_post()]))
    cli.main()
    assert committed == ["session", "memory"]


def test_the_report_says_who_was_not_read():
    output = _output(_read(scrape_status="error", scrape_error="posts not read"))
    assert failed_reads(output) == ["@acme: posts not read"]
    assert "- acme: posts not read" in _render_markdown(output)


def test_the_live_check_fails_a_run_with_no_posts(monkeypatch, capsys):
    spec = importlib.util.spec_from_file_location("check_run", REPO / "scripts" / "check-research-run.py")
    check = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check)
    page = SimpleNamespace(close=lambda: None)
    browser = SimpleNamespace(contexts=[SimpleNamespace(new_page=lambda: page)])

    @contextmanager
    def fake_playwright():
        yield SimpleNamespace(chromium=SimpleNamespace(connect_over_cdp=lambda url: browser))
    import playwright.sync_api
    monkeypatch.setattr(playwright.sync_api, "sync_playwright", fake_playwright)
    data = json.loads(_output(_read()).model_dump_json())
    assert check.check(data, 1, 5, 7) == 1
    assert "not read at all: @acme" in capsys.readouterr().out
