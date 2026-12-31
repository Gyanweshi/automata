from agency_common.models import CompetitorAnalysis
import agency_research.scrapers.browser_act_instagram as ba
from agency_research.scrapers.browser_act_instagram import BrowserActInstagramScraper


def test_browser_act_stealth_extract_uses_markdown_content_type(monkeypatch):
    calls = []

    def fake_run(args, **kwargs):
        calls.append((args, kwargs))

        class Completed:
            stdout = (
                "42K followers 12 following 99 posts\n"
                "Verified\n"
                "Bio line\n"
                "https://www.instagram.com/brandstudio/p/ABC123/"
            )

        return Completed()

    monkeypatch.setattr("agency_research.scrapers.browser_act_instagram.subprocess.run", fake_run)
    scraper = BrowserActInstagramScraper()

    analysis = scraper.build_competitor_analysis("@brandstudio", post_count=3)

    assert calls[0][0] == [
        "browser-act",
        "stealth-extract",
        "https://www.instagram.com/brandstudio/",
        "--content-type",
        "markdown",
    ]
    assert calls[0][1]["check"] is True
    assert calls[0][1]["capture_output"] is True
    assert calls[0][1]["text"] is True
    assert analysis.handle == "brandstudio"
    assert analysis.follower_count == 42000
    assert analysis.following_count == 12
    assert analysis.post_count == 99
    assert analysis.bio == "Bio line"
    assert analysis.top_posts[0].post_id == "ABC123"
    assert analysis.scrape_status == "ok"


def test_browser_act_uses_proxy_and_html_fallback(monkeypatch):
    calls = []

    def fake_run(args, **kwargs):
        calls.append(args)
        content_type = args[args.index("--content-type") + 1]
        if content_type == "markdown":
            from subprocess import CalledProcessError

            raise CalledProcessError(1, args, stderr="No content extracted")

        class Completed:
            stdout = (
                "<html><body>"
                "<div>42K followers 12 following 99 posts</div>"
                "<div>Bio line</div>"
                '<a href="/brandstudio/p/ABC123/">Open post</a>'
                "</body></html>"
            )

        return Completed()

    monkeypatch.setattr("agency_research.scrapers.browser_act_instagram.subprocess.run", fake_run)
    scraper = BrowserActInstagramScraper(proxy_region="US")

    analysis = scraper.build_competitor_analysis("@brandstudio", post_count=3)

    assert calls[0] == [
        "browser-act",
        "stealth-extract",
        "https://www.instagram.com/brandstudio/",
        "--content-type",
        "markdown",
        "--dynamic-proxy",
        "US",
    ]
    assert calls[1] == [
        "browser-act",
        "stealth-extract",
        "https://www.instagram.com/brandstudio/",
        "--content-type",
        "html",
        "--dynamic-proxy",
        "US",
    ]
    assert analysis.scrape_status == "ok"
    assert analysis.bio == "Bio line"
    assert analysis.top_posts[0].post_id == "ABC123"


def test_browser_act_marks_login_gate_as_gated(monkeypatch):
    def fake_run(args, **kwargs):
        from subprocess import CalledProcessError

        raise CalledProcessError(
            1,
            args,
            stderr="Error: Page appears to be a login or captcha gate (detected by URL/title keywords).",
        )

    monkeypatch.setattr("agency_research.scrapers.browser_act_instagram.subprocess.run", fake_run)
    scraper = BrowserActInstagramScraper()

    analysis = scraper.build_competitor_analysis("@brandstudio", post_count=3)

    assert analysis.scrape_status == "gated"
    assert analysis.top_posts == []
    assert "gate" in analysis.bio.lower()


def _fake_browser_act(calls, cdp="ws://127.0.0.1:41655/devtools/browser/x", name="instagram-research"):
    class Completed:
        def __init__(self, stdout=""):
            self.stdout = stdout

    def fake_run(args, **kwargs):
        calls.append(args)
        if args[1:3] == ["browser", "list"]:
            return Completed('{"ok": true, "browsers": [{"id": "chrome_local_1", "name": "%s"}]}' % name)
        return Completed(cdp if args[-1] == "cdp-url" else "")
    return fake_run


def test_browser_act_session_mode_reads_every_post_with_the_standard_reader(monkeypatch, tmp_path):
    calls, readers = [], []

    class Reader:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            readers.append(self)

        def research_brand(self, handles, hashtags, post_count, hashtag_post_count):
            self.asked = (handles, hashtags, post_count)
            return ["analysis"], ["hashtag post"]

    monkeypatch.setattr(ba.subprocess, "run", _fake_browser_act(calls))
    monkeypatch.setattr(ba, "chrome_reachable", lambda port: True)
    monkeypatch.setattr(ba, "PlaywrightInstagramScraper", Reader)
    scraper = BrowserActInstagramScraper(mode="session", session_name="ig-main")
    scraper.post_images_dir = tmp_path

    assert scraper.research_brand(["@brandstudio"], ["tag"], post_count=3) == (["analysis"], ["hashtag post"])
    assert readers[0].kwargs["chrome_port"] == 41655
    assert readers[0].asked == (["@brandstudio"], ["tag"], 3)
    assert readers[0].post_images_dir == tmp_path
    assert calls[-1] == ["browser-act", "session", "close", "ig-main-1"]  # never leaks a session


def test_browser_act_session_mode_fails_loudly(monkeypatch):
    calls = []
    monkeypatch.setattr(ba.subprocess, "run", _fake_browser_act(calls, name="other"))
    (missing,), _ = BrowserActInstagramScraper(mode="session").research_brand(["@acme"], [])
    assert missing.scrape_status == "error" and "BROWSER_ACT_BROWSER" in missing.scrape_error

    calls.clear()
    monkeypatch.setattr(ba.subprocess, "run", _fake_browser_act(calls, cdp="no port here"))
    no_port = BrowserActInstagramScraper(mode="session").build_competitor_analysis("acme")
    assert no_port.scrape_status == "error" and "port" in no_port.scrape_error
    assert calls[-1][1:3] == ["session", "close"]


def test_browser_act_profile_dry_run_marks_status():
    scraper = BrowserActInstagramScraper(dry_run=True)

    analysis = scraper.build_competitor_analysis("@first", post_count=1)

    assert analysis.scrape_status == "dry_run"


def test_browser_act_research_brand_dry_run_returns_competitor_shells():
    scraper = BrowserActInstagramScraper(dry_run=True)

    competitors, hashtag_posts = scraper.research_brand(
        competitor_handles=["@first", "second"],
        hashtags=["niche"],
    )

    assert hashtag_posts == []
    assert competitors == [
        CompetitorAnalysis(handle="first", platform="instagram"),
        CompetitorAnalysis(handle="second", platform="instagram"),
    ]


def test_browser_act_bio_skips_logged_in_navigation():
    page = "\n".join([
        "Instagram", "[Home", "Home](https://www.instagram.com/)", "[Reels", "Reels](https://www.instagram.com/reels/)",
        "[Search", "Search](https://www.instagram.com/explore/)", "[brandstudio", "---------](https://www.instagram.com/brandstudio/)",
        "Verified", "Options", "1,200 posts", "[42k followers](https://www.instagram.com/brandstudio/)",
        "[12 following](https://www.instagram.com/brandstudio/)", "Handmade ceramics from Pune, shipped across India",
        "Link icon", "Follow", "Message", "[Posts", "Posts](https://www.instagram.com/brandstudio/)",
        "[Reels", "Reels](https://www.instagram.com/brandstudio/reels/)",
    ])
    scraper = BrowserActInstagramScraper()
    assert scraper._extract_bio(page, "brandstudio") == "Handmade ceramics from Pune, shipped across India"
