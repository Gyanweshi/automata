"""Proof for LinkedIn, Facebook and Meta Ad Library reads: the page's wording, when it was seen, and a screenshot.

The screenshot is taken as the page loads; it is kept when the read failed or found nothing, or for every page
with evidence 'all', and the research note links it.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from agency_common.models import AdLibraryReport, PlatformResearch, ResearchOutput
from agency_research.outputs import _copy_evidence, _render_markdown
from agency_research.scrapers.facebook import FacebookScraper
from agency_research.scrapers.linkedin import LinkedInScraper
from agency_research.scrapers.meta_ads import MetaAdsLibraryScraper
from agency_research.scrapers.page_fetch import FetchedPage, PlaywrightPageFetcher

LINKEDIN_PAGE = ('<html><head><meta property="og:description" content="Acme | 12,400 followers on LinkedIn. '
                 'We make tools."></head><body><h1>Acme</h1></body></html>')
FACEBOOK_PAGE = "<html><body><div>Acme</div><div>8.1K followers</div></body></html>"
EMPTY_AD_LIBRARY = "<html><body><div>No ads match your search</div></body></html>"


class FakeFetcher:
    """Returns a fixed page; writes a stand-in screenshot when one is asked for, as Playwright would."""
    backend = "fake"

    def __init__(self, html: str, status: str = "ok"):
        self.html, self.status, self.calls = html, status, []

    def fetch(self, url, scrolls=0, screenshot=None):
        self.calls.append((url, screenshot))
        shot = ""
        if screenshot is not None:
            Path(screenshot).parent.mkdir(parents=True, exist_ok=True)
            Path(screenshot).write_bytes(b"\xff\xd8 fake jpeg")
            shot = str(screenshot)
        return FetchedPage(url, self.html if self.status == "ok" else "", self.status,
                           "" if self.status == "ok" else "asked for a login", url, shot)


class OldFetcher:
    """A fetcher written before screenshots existed: fetch(url, scrolls) only."""
    backend = "old"

    def fetch(self, url, scrolls=0):
        return FetchedPage(url, LINKEDIN_PAGE, "ok", "", url)


def _linkedin(tmp_path, html=LINKEDIN_PAGE, status="ok", mode="failures"):
    scraper = LinkedInScraper(fetcher=FakeFetcher(html, status))
    scraper.evidence_dir, scraper.evidence_screenshots = tmp_path / "evidence", mode
    return scraper.build_competitor_analysis("acme", post_count=10)


def test_linkedin_records_the_page_wording_and_when_it_was_seen(tmp_path):
    analysis = _linkedin(tmp_path)

    assert analysis.follower_count == 12_400
    assert analysis.profile_source_text == "12,400 followers"
    assert analysis.profile_seen_at.endswith("Z")
    # read fine: the screenshot is not kept by default
    assert analysis.evidence_screenshot == ""
    assert not list((tmp_path / "evidence").glob("*.jpg"))


def test_linkedin_keeps_the_screenshot_with_evidence_all(tmp_path):
    analysis = _linkedin(tmp_path, mode="all")

    assert Path(analysis.evidence_screenshot).name == "linkedin-acme.jpg"
    assert Path(analysis.evidence_screenshot).is_file()


def test_linkedin_keeps_the_screenshot_of_a_login_wall(tmp_path):
    analysis = _linkedin(tmp_path, status="gated")

    assert analysis.scrape_status == "gated"
    assert Path(analysis.evidence_screenshot).is_file()


def test_linkedin_keeps_the_screenshot_when_no_count_was_found(tmp_path):
    analysis = _linkedin(tmp_path, html="<html><body><h1>Acme</h1></body></html>")

    assert analysis.follower_count == 0
    assert Path(analysis.evidence_screenshot).is_file()


def test_no_evidence_folder_means_no_screenshot_and_old_fetchers_still_work(tmp_path):
    scraper = LinkedInScraper(fetcher=OldFetcher())  # evidence_dir stays None
    analysis = scraper.build_competitor_analysis("acme")

    assert analysis.follower_count == 12_400 and analysis.evidence_screenshot == ""


def test_facebook_keeps_proof_of_a_preview_only_read(tmp_path):
    scraper = FacebookScraper(fetcher=FakeFetcher(FACEBOOK_PAGE))
    scraper.evidence_dir = tmp_path / "evidence"
    analysis = scraper.build_competitor_analysis("acme", post_count=10)

    assert analysis.follower_count == 8_100
    assert analysis.profile_source_text == "8.1K followers"
    assert analysis.scrape_status == "partial"  # no posts read: kept as proof of what was shown
    assert Path(analysis.evidence_screenshot).name == "facebook-acme.jpg"


def test_ad_library_records_each_search_and_keeps_proof_of_an_empty_one(tmp_path):
    scraper = MetaAdsLibraryScraper(fetcher=FakeFetcher(EMPTY_AD_LIBRARY))
    scraper.evidence_dir = tmp_path / "evidence"
    report = scraper.audit(["refurbished iphone"], countries=["IN"])

    (search,) = report.searches
    assert search.keyword == "refurbished iphone" and search.status == "empty" and search.ads_found == 0
    assert "q=refurbished+iphone" in search.url and "country=IN" in search.url
    assert search.seen_at.endswith("Z")
    assert Path(search.screenshot).name == "adlibrary-IN-refurbished_iphone.jpg"


def test_ad_library_failed_search_is_recorded_not_dropped(tmp_path):
    scraper = MetaAdsLibraryScraper(fetcher=FakeFetcher("", status="gated"))
    scraper.evidence_dir = tmp_path / "evidence"
    report = scraper.audit(["phones"], countries=["IN"])

    assert [s.status for s in report.searches] == ["gated"]
    assert Path(report.searches[0].screenshot).is_file()


def test_note_links_every_kept_screenshot(tmp_path):
    li = LinkedInScraper(fetcher=FakeFetcher("", status="gated"))
    ads = MetaAdsLibraryScraper(fetcher=FakeFetcher(EMPTY_AD_LIBRARY))
    li.evidence_dir = ads.evidence_dir = tmp_path / "evidence"
    output = ResearchOutput(
        brand_slug="x", run_id="2026-12-18_100000",
        platforms={"linkedin": PlatformResearch(platform="linkedin",
                                                competitors=[li.build_competitor_analysis("acme")])},
        ad_library=ads.audit(["phones"], countries=["IN"]),
    )
    vault = tmp_path / "vault"
    (vault / ".obsidian").mkdir(parents=True)
    links = _copy_evidence(output, vault / "Brands" / "x" / "Drafts" / "Research" / "attachments")
    note = _render_markdown(output, evidence_links=links)

    attachments = sorted(p.name for p in (vault / "Brands" / "x" / "Drafts" / "Research" / "attachments").iterdir())
    assert attachments == ["2026-12-18_100000-adlibrary-phones.jpg", "2026-12-18_100000-linkedin-acme.jpg"]
    assert "login wall, counts not read ([[" in note and "|screenshot of the login wall]])" in note
    assert "### Searches" in note
    assert '- "phones": no ads shown ([[' in note and "adlibrary-phones.jpg|screenshot]])" in note


def test_ad_library_section_without_searches_is_unchanged():
    note = _render_markdown(ResearchOutput(brand_slug="x", run_id="r", ad_library=AdLibraryReport()))
    assert "Meta Ad Library" not in note


def test_playwright_saves_the_page_as_it_loaded(tmp_path):
    """A real Chromium screenshot of a local page: a JPEG of the first 1366 x 900 pixels."""
    page = tmp_path / "page.html"
    page.write_text("<html><body style='height:5000px'><h1>12,400 followers</h1></body></html>", encoding="utf-8")
    shot = tmp_path / "evidence" / "linkedin-acme.jpg"
    fetcher = PlaywrightPageFetcher("linkedin", settle_seconds=0.1, scroll_pause=0.1,
                                    state_file=tmp_path / "no-session.json")
    result = fetcher.fetch(page.as_uri(), scrolls=1, screenshot=shot)
    if result.status == "error" and "Executable doesn't exist" in result.error:
        pytest.skip("Playwright's Chromium is not installed on this machine")

    assert result.ok and result.screenshot == str(shot)
    from PIL import Image
    with Image.open(shot) as image:
        assert image.format == "JPEG" and image.size == (1366, 900)
