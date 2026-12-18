"""Follower counts: one shared reader for abbreviated counts, the page's own words kept as evidence, and a
screenshot only when the read failed (or when every profile is asked for), linked from the vault note."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from agency_common.models import BrandProfile, CompetitorAnalysis, PlatformResearch, ResearchOutput
from agency_common.workspace import WorkspaceManager
from agency_research.agent import ResearchAgent
from agency_research.outputs import write_research_output
from agency_research.scrapers.browser_act_instagram import BrowserActInstagramScraper
from agency_research.scrapers.playwright_instagram import PlaywrightInstagramScraper
from agency_research.scrapers.social_parsers import parse_count, parse_labelled_count

META = "20.9K Followers, 18 Following, 343 Posts - See Instagram photos and videos from Alpha (@alpha)"
HEADER = "alpha\n20.9K followers\n18 following\nAlpha\nRefurbished phones, checked."


# ---------------------------------------------------------------------------
# Count reader
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("text, label, expected", [
    (META, "followers", 20_900),
    (META, "following", 18),
    (META, "posts", 343),
    ("1.2M Followers, 5 Following", "followers", 1_200_000),
    ("8,800 Followers, 120 Following", "followers", 8_800),
    ("686m followers", "followers", 686_000_000),
    ("2.01K Followers", "followers", 2_010),  # 2.01 * 1000 is 2009.999... before rounding
    ("Create an account or log in to Instagram", "followers", 0),
    ("", "followers", 0),
    (None, "followers", 0),
    ("18 Following", "followers", 0),
])
def test_labelled_count_reads_abbreviated_counts(text, label, expected):
    assert parse_labelled_count(text, label) == expected


def test_decimal_counts_never_come_out_one_short():
    for whole in range(1, 100):
        for hundredths in range(100):
            for unit, factor in (("K", 1_000), ("M", 1_000_000)):
                raw = f"{whole}.{hundredths:02d}{unit}"
                assert parse_count(raw) == round(float(raw[:-1]) * factor), raw


def test_browser_act_uses_the_shared_reader():
    scraper = BrowserActInstagramScraper(dry_run=True)
    assert scraper._extract_count(META, "followers") == 20_900


# ---------------------------------------------------------------------------
# Playwright: evidence for each profile read
# ---------------------------------------------------------------------------

class FakePage:
    """The parts of a Playwright page the profile reader uses."""

    def __init__(self, *, url="https://www.instagram.com/alpha/", description=META, header=HEADER,
                 login_form=False):
        self.url = url
        self.description = description
        self.header = header
        self.login_form = login_form
        self.screenshots: list[str] = []

    def evaluate(self, script, *args):
        if "application/json" in script:
            return None  # no inline profile JSON: the meta description is the source
        if "meta[name" in script:
            return self.description
        if "querySelector('header')" in script:
            return self.header
        return None

    def query_selector(self, selector):
        return object() if self.login_form and "username" in selector else None

    def wait_for_selector(self, selector, **_):
        """A page showing the login form is logged out: no logged-in navigation to find."""
        if self.login_form:
            raise TimeoutError(selector)

    def screenshot(self, *, path, type, quality):
        assert type == "jpeg"
        Path(path).write_bytes(b"\xff\xd8 fake jpeg")
        self.screenshots.append(path)


def _scraper(page: FakePage, evidence_dir: Path | None, mode: str = "failures") -> PlaywrightInstagramScraper:
    scraper = PlaywrightInstagramScraper(evidence_screenshots=mode)
    scraper._page = page
    scraper.evidence_dir = evidence_dir
    return scraper


def test_counts_read_keep_the_page_words_and_take_no_screenshot(tmp_path):
    page = FakePage()
    analysis = _scraper(page, tmp_path)._read_profile("alpha")

    assert (analysis.follower_count, analysis.following_count, analysis.post_count) == (20_900, 18, 343)
    assert analysis.scrape_status == "ok"
    assert analysis.profile_source_text == "20.9K followers · 18 following"
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", analysis.profile_seen_at)
    assert analysis.evidence_screenshot == ""
    assert page.screenshots == []


def test_visible_header_wins_over_an_older_meta_description(tmp_path):
    # Seen live on 16 Dec: the header said 133K / 17 while the meta description still said 134K / 20.
    page = FakePage(description="134K Followers, 20 Following, 2,924 Posts - Cashify (@cashify) on Instagram",
                    header="cashify\n133K followers\n17 following\nCashify")
    analysis = _scraper(page, tmp_path)._read_profile("cashify")

    assert (analysis.follower_count, analysis.following_count) == (133_000, 17)
    assert analysis.post_count == 2_924  # the header shows no post count when logged out; metadata fills it
    assert analysis.profile_source_text == "133K followers · 17 following"


def test_without_a_header_the_metadata_is_used_and_labelled(tmp_path):
    analysis = _scraper(FakePage(header=""), tmp_path)._read_profile("alpha")

    assert analysis.follower_count == 20_900
    assert analysis.profile_source_text == "page metadata: 20.9K Followers, 18 Following, 343 Posts"


def test_all_mode_screenshots_every_profile(tmp_path):
    page = FakePage()
    analysis = _scraper(page, tmp_path, mode="all")._read_profile("alpha")

    assert analysis.scrape_status == "ok"
    assert analysis.evidence_screenshot == str(tmp_path / "instagram-alpha.jpg")
    assert Path(analysis.evidence_screenshot).is_file()


def test_login_wall_is_marked_gated_and_screenshotted(tmp_path):
    page = FakePage(url="https://www.instagram.com/accounts/login/?next=/alpha/",
                    description="Create an account or log in to Instagram - Share what you're into", header="")
    analysis = _scraper(page, tmp_path)._read_profile("alpha")

    assert analysis.follower_count == 0
    assert analysis.scrape_status == "gated"
    assert analysis.profile_source_text == ""
    assert Path(analysis.evidence_screenshot).is_file()


def test_missing_count_is_marked_partial_and_screenshotted(tmp_path):
    analysis = _scraper(FakePage(description="", header=""), tmp_path)._read_profile("alpha")

    assert analysis.scrape_status == "partial"
    assert Path(analysis.evidence_screenshot).is_file()


def test_login_popup_over_a_profile_that_shows_counts_is_still_read(tmp_path):
    page = FakePage(login_form=True)
    analysis = _scraper(page, tmp_path)._read_profile("alpha")

    assert analysis.follower_count == 20_900
    assert analysis.scrape_status == "ok"
    assert page.screenshots == []


def test_no_evidence_dir_means_no_screenshot_and_no_error():
    analysis = _scraper(FakePage(description="", header=""), None)._read_profile("alpha")

    assert analysis.scrape_status == "partial"
    assert analysis.evidence_screenshot == ""


def test_agent_points_the_scraper_at_the_run_evidence_folder(tmp_path):
    agent = ResearchAgent(dry_run=True, scraper="playwright", workspace_root=tmp_path)
    agent._current_run_id = "2026-12-16_101500"
    brand = BrandProfile(slug="maple", name="Maple")

    agent._research_instagram(brand, post_count=1)

    assert agent.ig.evidence_dir == tmp_path / "maple" / "research" / "evidence" / "2026-12-16_101500"


# ---------------------------------------------------------------------------
# Vault note: screenshot copied next to the note and linked
# ---------------------------------------------------------------------------

def test_note_links_the_screenshot_copied_next_to_it(tmp_path):
    vault = tmp_path / "vault"
    (vault / ".obsidian").mkdir(parents=True)
    drafts = vault / "Brands" / "maple" / "Drafts" / "Research"
    shot = tmp_path / "ws" / "maple" / "research" / "evidence" / "run-9" / "instagram-gamma.jpg"
    shot.parent.mkdir(parents=True)
    shot.write_bytes(b"\xff\xd8 fake jpeg")
    output = ResearchOutput(
        brand_slug="maple",
        run_id="run-9",
        platforms={"instagram": PlatformResearch(platform="instagram", competitors=[
            CompetitorAnalysis(handle="@gamma", platform="instagram", scrape_status="gated",
                               profile_seen_at="2026-12-16T10:22:05Z", evidence_screenshot=str(shot)),
            CompetitorAnalysis(handle="@alpha", platform="instagram", follower_count=20_900, scrape_status="ok",
                               profile_source_text="20.9K followers · 18 following",
                               profile_seen_at="2026-12-16T10:21:40Z"),
        ])},
    )

    _, md_path = write_research_output(output, WorkspaceManager(workspace_root=tmp_path / "ws"),
                                       markdown_dir=drafts, canvas=False)

    copied = drafts / "attachments" / "run-9-instagram-gamma.jpg"
    assert copied.read_bytes() == shot.read_bytes()
    note = md_path.read_text(encoding="utf-8")
    assert ("- @gamma: login wall, counts not read "
            "([[Brands/maple/Drafts/Research/attachments/run-9-instagram-gamma.jpg|screenshot of the login wall]]) "
            "(seen 2026-12-16 10:22 UTC)") in note
    assert '- @alpha: "20.9K followers · 18 following" (seen 2026-12-16 10:21 UTC)' in note
