"""Instagram: the Playwright scraper works in the open, logged-in Chrome window, scrolls each grid to the post
count asked for, and passes every post it read on to the rest of the research."""
from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import pytest

from agency_common.models import BrandProfile, CompetitorAnalysis, PlatformResearch, PostData
from agency_research import cli
from agency_research.agent import ResearchAgent
from agency_research.scrapers import playwright_instagram as pw_module
from agency_research.scrapers.browser_act_instagram import BrowserActInstagramScraper, ExtractedDocument
from agency_research.scrapers.playwright_instagram import DEFAULT_CHROME_PORT, PlaywrightInstagramScraper

REPO = Path(__file__).resolve().parents[3]


def _posts(n: int, prefix: str = "p") -> list[PostData]:
    return [PostData(platform="instagram", post_id=f"{prefix}{i}", likes=i, url=f"https://www.instagram.com/p/{prefix}{i}/")
            for i in range(n)]


# ---------------------------------------------------------------------------
# One port everywhere, and Playwright is the default
# ---------------------------------------------------------------------------

def test_the_session_opener_the_cli_and_the_scraper_use_the_same_chrome_port():
    opener = (REPO / "scripts" / "open-instagram-session.py").read_text(encoding="utf-8")
    opener_port = int(re.search(r'"--cdp-port", type=int, default=(\d+)', opener).group(1))
    cli_port = cli.build_parser().parse_args(["--brand", "x"]).chrome_port

    assert opener_port == cli_port == DEFAULT_CHROME_PORT == 9224


def _run_agent():
    spec = importlib.util.spec_from_file_location("run_agent", REPO / "scripts" / "run-agent.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_run_agent_passes_the_chrome_port_only_when_given():
    run_agent = _run_agent()
    given = run_agent.research_args(run_agent.parser().parse_args(["research", "--chrome-port", "0"]))
    default = run_agent.research_args(run_agent.parser().parse_args(["research"]))

    assert given[given.index("--chrome-port") + 1] == "0"
    assert "--chrome-port" not in default  # the research CLI's own default (9224) applies


def test_playwright_is_the_default_scraper_everywhere():
    assert cli.build_parser().parse_args(["--brand", "x"]).scraper == "playwright"
    assert _run_agent().parser().parse_args(["research"]).scraper == "playwright"
    makefile = (REPO / "Makefile").read_text(encoding="utf-8")
    assert re.search(r"^SCRAPER \?= playwright\s*$", makefile, re.M)

    agent = ResearchAgent(dry_run=True)
    assert isinstance(agent.ig, PlaywrightInstagramScraper)
    assert agent.ig.chrome_port == DEFAULT_CHROME_PORT


def test_the_chrome_port_reaches_the_scraper():
    assert ResearchAgent(dry_run=True, scraper="playwright", chrome_port=9333).ig.chrome_port == 9333


def test_the_removed_cdp_scraper_is_refused_with_the_valid_choices(capsys):
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["--brand", "x", "--scraper", "cdp"])
    error = capsys.readouterr().err  # quoting of the choices differs between Python versions
    assert "invalid choice: 'cdp'" in error and "playwright" in error and "browser-act" in error


# ---------------------------------------------------------------------------
# Browser: the open Chrome window first, Playwright's own browser only without it
# ---------------------------------------------------------------------------

class FakeTab:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


class FakeContext:
    def __init__(self):
        self.tabs: list[FakeTab] = []
        self.saved_to: str | None = None

    def new_page(self):
        self.tabs.append(FakeTab())
        return self.tabs[-1]

    def storage_state(self, path):
        self.saved_to = path


class FakeBrowser:
    def __init__(self, contexts):
        self.contexts = contexts
        self.closed = False

    def new_context(self, **_kwargs):
        self.contexts.append(FakeContext())
        return self.contexts[-1]

    def close(self):
        self.closed = True


class FakeChromium:
    def __init__(self):
        self.users_chrome = FakeBrowser([FakeContext()])  # the window with the user's login
        self.connected_to: str | None = None
        self.launched: FakeBrowser | None = None

    def connect_over_cdp(self, url):
        self.connected_to = url
        return self.users_chrome

    def launch(self, **_kwargs):
        self.launched = FakeBrowser([])
        return self.launched


class FakePlaywright:
    def __init__(self):
        self.chromium = FakeChromium()
        self.stopped = False

    def start(self):
        return self

    def stop(self):
        self.stopped = True


@pytest.fixture
def fake_playwright(monkeypatch, tmp_path):
    fake = FakePlaywright()
    monkeypatch.setattr("playwright.sync_api.sync_playwright", lambda: fake)
    monkeypatch.setattr(pw_module, "SESSION_PATH", tmp_path / "ig_session.json")
    return fake


def test_works_in_a_new_tab_of_the_open_chrome_and_leaves_the_window_and_login_alone(fake_playwright, monkeypatch):
    monkeypatch.setattr(pw_module, "chrome_reachable", lambda port: port == 9224)
    scraper = PlaywrightInstagramScraper()

    scraper._start()
    users_context = fake_playwright.chromium.users_chrome.contexts[0]
    assert scraper.attached
    assert fake_playwright.chromium.connected_to == "http://127.0.0.1:9224"
    assert fake_playwright.chromium.launched is None
    assert scraper._page is users_context.tabs[0]

    scraper._stop()
    assert users_context.tabs[0].closed  # only the research tab is closed
    assert not fake_playwright.chromium.users_chrome.closed
    assert users_context.saved_to is None  # the login is never copied out of Chrome
    assert not pw_module.SESSION_PATH.exists()
    assert fake_playwright.stopped and not scraper.attached


def test_without_the_chrome_window_it_starts_its_own_browser_and_says_so(fake_playwright, monkeypatch, caplog):
    monkeypatch.setattr(pw_module, "chrome_reachable", lambda port: False)
    scraper = PlaywrightInstagramScraper()

    with caplog.at_level("WARNING"):
        scraper._start()

    assert not scraper.attached
    assert fake_playwright.chromium.launched is not None
    assert fake_playwright.chromium.connected_to is None
    assert "open-instagram-session.py" in caplog.text


def test_port_zero_never_looks_for_chrome(fake_playwright, monkeypatch):
    def must_not_be_called(port):
        raise AssertionError("port 0 must not look for Chrome")

    monkeypatch.setattr(pw_module, "chrome_reachable", must_not_be_called)
    scraper = PlaywrightInstagramScraper(chrome_port=0)
    scraper._start()

    assert fake_playwright.chromium.launched is not None and not scraper.attached


# ---------------------------------------------------------------------------
# Grid: scroll until the requested number of posts, stop when nothing new loads
# ---------------------------------------------------------------------------

class FakeGrid:
    """A profile grid that shows `per_screen` more posts after each scroll, up to `total`."""

    def __init__(self, total: int, per_screen: int = 12, profile_style_links: bool = False):
        self.total = total
        self.per_screen = per_screen
        self.shown = min(per_screen, total)
        self.scrolls = 0
        self.profile_style_links = profile_style_links

    def wait_for_selector(self, selector, timeout):
        assert "/p/" in selector and "/reel/" in selector

    def eval_on_selector_all(self, selector, script):
        links = [f"https://www.instagram.com/{'reel' if i % 3 == 0 else 'p'}/code{i}/" for i in range(self.shown)]
        if self.profile_style_links:  # the same posts again, linked through the account's own path
            links += [f"https://www.instagram.com/acme/p/code{i}/" for i in range(self.shown)]
        return links

    def evaluate(self, script):
        assert "scrollTo" in script
        self.scrolls += 1
        self.shown = min(self.shown + self.per_screen, self.total)


def _grid_scraper(grid: FakeGrid) -> PlaywrightInstagramScraper:
    scraper = PlaywrightInstagramScraper(scroll_pause_seconds=0)
    scraper._page = grid
    return scraper


def test_scrolls_the_grid_until_it_has_the_posts_asked_for():
    grid = FakeGrid(total=60)
    links = _grid_scraper(grid)._collect_post_links(20)

    assert len(links) == 20
    assert grid.scrolls == 1  # 12 on the first screen, 24 after one scroll
    assert links[0].endswith("/reel/code0/") and links[19].endswith("/p/code19/")


def test_no_scroll_when_the_first_screen_is_enough():
    grid = FakeGrid(total=60)
    assert len(_grid_scraper(grid)._collect_post_links(5)) == 5
    assert grid.scrolls == 0


def test_stops_when_the_grid_runs_out():
    grid = FakeGrid(total=7)
    links = _grid_scraper(grid)._collect_post_links(20)

    assert len(links) == 7
    assert grid.scrolls == 3  # three scrolls in a row with nothing new, then it stops


def test_a_post_linked_twice_counts_once():
    links = _grid_scraper(FakeGrid(total=12, profile_style_links=True))._collect_post_links(20)

    assert len(links) == 12
    assert len({re.search(r"code\d+", link).group(0) for link in links}) == 12


# ---------------------------------------------------------------------------
# Every post read is passed on, not the first five
# ---------------------------------------------------------------------------

def test_playwright_passes_every_post_it_read(monkeypatch):
    scraper = PlaywrightInstagramScraper()
    monkeypatch.setattr(scraper, "_start", lambda: None)
    monkeypatch.setattr(scraper, "_stop", lambda: None)
    monkeypatch.setattr(scraper, "_ensure_logged_in", lambda: True)
    monkeypatch.setattr(scraper, "_read_profile", lambda handle: CompetitorAnalysis(handle=handle, platform="instagram"))
    monkeypatch.setattr(scraper, "_extract_posts_from_page", lambda handle, count: _posts(12))

    class Page:
        def goto(self, *args, **kwargs):
            pass

    scraper._page = Page()
    monkeypatch.setattr(pw_module.time, "sleep", lambda s: None)

    competitors, _ = scraper.research_brand(["acme"], hashtags=[], post_count=20)

    assert len(competitors[0].top_posts) == 12
    assert competitors[0].avg_likes == sum(range(12)) / 12


def test_browser_act_passes_every_post_it_read(monkeypatch):
    scraper = BrowserActInstagramScraper()
    monkeypatch.setattr(scraper, "_fetch_document", lambda url: ExtractedDocument("doc", "markdown", "ok"))
    monkeypatch.setattr(scraper, "_document_to_analysis",
                        lambda handle, text, kind: CompetitorAnalysis(handle=handle, platform="instagram"))
    monkeypatch.setattr(scraper, "_document_to_posts", lambda *args, **kwargs: _posts(12))

    analysis = scraper.build_competitor_analysis("acme", post_count=20)

    assert len(analysis.top_posts) == 12


def test_instagram_keeps_every_post_so_hashtag_posts_are_not_pushed_out():
    agent = ResearchAgent(dry_run=True)
    competitors = []
    for c in range(6):  # six competitors at 20 posts each: 120 posts before the hashtag posts
        analysis = CompetitorAnalysis(handle=f"c{c}", platform="instagram")
        analysis.top_posts = _posts(20, prefix=f"c{c}-")
        competitors.append(analysis)
    hashtag_posts = _posts(10, prefix="tag-")

    class FakeInstagram:
        def research_brand(self, competitor_handles, hashtags, post_count):
            return competitors, hashtag_posts

    agent.ig = FakeInstagram()
    research = agent._research_instagram(BrandProfile(slug="maple", name="Maple"), post_count=20)

    assert len(research.raw_posts) == 130
    assert {p.post_id for p in hashtag_posts} <= {p.post_id for p in research.raw_posts}


def test_themes_and_caption_tone_come_from_competitor_posts_only():
    """A hashtag page's posts belong to any account; they may shape the hashtag table, not the competitor themes."""
    agent = ResearchAgent(dry_run=True)
    analysis = CompetitorAnalysis(handle="acme", platform="instagram")
    analysis.top_posts = [PostData(platform="instagram", post_id="c1", caption="Certified iPhone warranty")]
    hashtag_posts = [PostData(platform="instagram", post_id=f"h{i}", caption="giveaway giveaway giveaway",
                              hashtags=["#giveaway"]) for i in range(5)]

    class FakeInstagram:
        def research_brand(self, competitor_handles, hashtags, post_count):
            return [analysis], hashtag_posts

    agent.ig = FakeInstagram()
    research = agent._research_instagram(BrandProfile(slug="maple", name="Maple"), post_count=20)

    assert research.sentiment.sample_size == 1
    assert "giveaway" not in {t.theme.lower() for t in research.content_themes}
    assert "#giveaway" in {h.tag for h in research.trending_hashtags}


@pytest.mark.parametrize("hashtag_pages, expected", [(False, []), (True, ["#a", "#b", "#c"])])
def test_hashtag_pages_are_read_only_when_asked(hashtag_pages, expected):
    from agency_common.models import BrandHashtagGroups, BrandPlatformConfig, BrandPlatforms

    agent = ResearchAgent(dry_run=True, hashtag_pages=hashtag_pages)
    asked = {}

    class FakeInstagram:
        def research_brand(self, competitor_handles, hashtags, post_count):
            asked["hashtags"] = hashtags
            return [], []

    agent.ig = FakeInstagram()
    brand = BrandProfile(slug="maple", name="Maple", platforms=BrandPlatforms(instagram=BrandPlatformConfig(
        handle="@maple", hashtag_groups=BrandHashtagGroups(niche=["#a", "#b", "#c", "#d"]))))
    agent._research_instagram(brand, post_count=20)

    assert asked["hashtags"] == expected


def test_the_cli_and_run_agent_offer_hashtag_pages():
    assert "--hashtag-pages" in {o for action in cli.build_parser()._actions for o in action.option_strings}
    assert '"--hashtag-pages"' in (REPO / "scripts" / "run-agent.py").read_text(encoding="utf-8")


@pytest.mark.parametrize("url, owner", [
    ("https://www.instagram.com/asifhindustanii/reel/DgpZeeFsNLt/", "asifhindustanii"),
    ("https://www.instagram.com/cashify/p/Dg96tvqOHGW/", "cashify"),
    ("https://www.instagram.com/p/DdPAqeBvhum/", ""),
    ("", ""),
])
def test_post_owner_is_read_from_the_link(url, owner):
    from agency_research.agent import instagram_post_owner

    assert instagram_post_owner(url) == owner


def test_joint_posts_are_named_with_their_real_owner():
    agent = ResearchAgent(dry_run=True)
    analysis = CompetitorAnalysis(handle="cashify", platform="instagram")
    analysis.top_posts = [
        PostData(platform="instagram", url="https://www.instagram.com/asifhindustanii/reel/A1/", likes=3363),
        PostData(platform="instagram", url="https://www.instagram.com/cashify/p/B2/", likes=45),
    ]

    class FakeInstagram:
        def research_brand(self, competitor_handles, hashtags, post_count):
            return [analysis], []

    agent.ig = FakeInstagram()
    research = agent._research_instagram(BrandProfile(slug="maple", name="Maple"), post_count=20)
    from agency_research.summary import build_summary

    summary = build_summary(BrandProfile(slug="maple", name="Maple"), {"instagram": research})

    assert [p.owner for p in analysis.top_posts] == ["asifhindustanii", "cashify"]
    assert "**Joint posts** (on the competitor's grid, posted by another account): @cashify 1 of 2 (@asifhindustanii)." in summary
    assert "- @cashify (joint post, posted by @asifhindustanii), 3,363 likes" in summary


def test_the_guessing_ai_steps_are_gone():
    """Visual DNA saw no images, "comment analysis" read no comments and the adjacency map got only industry names;
    all three were removed, switches included."""
    options = {o for action in cli.build_parser()._actions for o in action.option_strings}
    assert not options & {"--visual-dna", "--comments", "--no-visual-dna", "--no-comments",
                          "--adjacencies", "--no-adjacencies"}
    agent = ResearchAgent(dry_run=True)
    assert not any(hasattr(agent, name) for name in ("visual_analyzer", "comment_analyzer", "adjacency_mapper"))


def test_comments_are_read_from_the_post_page_json_and_filtered():
    """The post page embeds its first comments; giveaway entries, bare tags and emoji-only ones are dropped."""
    from agency_research.scrapers.playwright_instagram import comments_from_page_json

    def comment(pk, user, text, likes, stamp=1796039338, replies=0):
        return {"pk": pk, "user": {"username": user}, "text": text, "comment_like_count": likes,
                "created_at": stamp, "child_comment_count": replies}

    page = {"data": {"edges": [
        {"node": comment("1", "a", "Already taking your case to consumer court", 35, replies=3)},
        {"node": comment("2", "b", "Order id- ESODHHOTBG85 @lilacc._7 #GetSetGta", 1)},
        {"node": comment("3", "c", "#ESODWRB5AWDR", 1)},
        {"node": comment("4", "d", "🔥🔥", 0)},
        {"node": comment("5", "e", "Tiffin💔😫", 294)},
        {"node": comment("6", "f", "Tiffin💔😫", 2)},
        {"node": comment("7", "g", "Cash on delivery is available or not?", 2)},
        {"node": comment("1", "a", "Already taking your case to consumer court", 35)},
    ]}}
    found = comments_from_page_json([json.dumps(page), "not json"])
    assert [c.author for c in found] == ["e", "a", "g"]
    assert found[1].posted_at == "2026-11-30" and found[1].replies == 3


def test_the_note_quotes_comments_without_the_competitors_own_replies():
    from agency_common.models import CompetitorAnalysis, PostComment, PostData
    from agency_research.outputs import top_comments

    post = PostData(platform="instagram", url="u", top_comments=[
        PostComment(author="Alpha", text="Thanks for the love", likes=500),
        PostComment(author="buyer", text="Battery died in a week", likes=12),
    ])
    pairs = top_comments(CompetitorAnalysis(handle="@alpha", platform="instagram", top_posts=[post]))
    assert [c.author for _, c in pairs] == ["buyer"]


def _check_script():
    spec = importlib.util.spec_from_file_location("check_research_run", REPO / "scripts" / "check-research-run.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_run_check_reads_instagram_dates_and_allows_moving_counts():
    from datetime import date

    check = _check_script()
    assert check.post_date("February 7, 2025") == date(2025, 2, 7)
    assert check.post_date("November 3", today=date(2026, 12, 17)) == date(2026, 11, 3)
    assert check.post_date("") is None
    assert check.newest_post([{"timestamp": "October 28, 2025"}, {"timestamp": "March 20, 2025"}]) == date(2025, 10, 28)
    assert check.counts_match(95, 96) and check.counts_match(3365, 3400)
    assert not check.counts_match(100, 160)


class _Page:
    def __init__(self, url, has_inbox_link):
        self.url, self.has_inbox_link = url, has_inbox_link

    def wait_for_selector(self, selector, **_):
        if not self.has_inbox_link:
            raise TimeoutError(selector)


@pytest.mark.parametrize("url, inbox, expected", [
    ("https://www.instagram.com/grest.in/", True, True),
    ("https://www.instagram.com/grest.in/", False, False),          # logged out: "Log in" button, no username box
    ("https://www.instagram.com/challenge/abc/", True, False),      # robot check
    ("https://www.instagram.com/accounts/login/", False, False),
])
def test_logged_in_needs_the_logged_in_navigation(url, inbox, expected):
    from agency_research.scrapers.playwright_instagram import PlaywrightInstagramScraper

    assert PlaywrightInstagramScraper._is_logged_in(None, _Page(url, inbox)) is expected


# ---------------------------------------------------------------------------
# Branch review fixes (Dec 2026)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "बहुत अच्छा प्रोडक्ट है",          # Hindi, Devanagari: vowel signs are combining marks
    "मुझे ये फ़ोन पसंद आया।",           # with a nukta and a danda
    "மிகவும் நல்லது",                    # Tamil
    "খুব ভালো জিনিস",                    # Bengali
    "Bahut accha product hai",           # the same in Latin letters
])
def test_comments_in_indian_scripts_are_kept(text):
    from agency_research.scrapers.playwright_instagram import is_real_comment

    assert is_real_comment(text, likes=0)


def test_comments_in_indian_scripts_survive_the_page_json():
    from agency_research.scrapers.playwright_instagram import comments_from_page_json

    page = {"data": {"edges": [{"node": {"pk": "1", "user": {"username": "a"}, "text": "बहुत अच्छा प्रोडक्ट है",
                                         "comment_like_count": 500, "created_at": 1796039338}}]}}
    assert [c.text for c in comments_from_page_json([json.dumps(page)])] == ["बहुत अच्छा प्रोडक्ट है"]


@pytest.mark.parametrize("text, likes", [("🔥🔥", 0), ("#ESODWRB5AWDR", 1), ("@someone", 3), ("है।", 0),
                                          ("Tiffin💔😫", 2)])
def test_noise_is_still_dropped(text, likes):
    from agency_research.scrapers.playwright_instagram import is_real_comment

    assert not is_real_comment(text, likes)


@pytest.mark.parametrize("attached", [True, False])
def test_logged_out_run_marks_every_competitor_gated_and_reads_nothing(monkeypatch, caplog, attached):
    from agency_common.evidence_gate import build_digest
    from agency_common.models import PlatformResearch, ResearchOutput

    scraper = PlaywrightInstagramScraper()
    scraper.attached = attached
    monkeypatch.setattr(scraper, "_start", lambda: None)
    monkeypatch.setattr(scraper, "_stop", lambda: None)
    monkeypatch.setattr(scraper, "_ensure_logged_in", lambda: False)

    competitors, posts = scraper.research_brand(["@alpha", "beta"], hashtags=[], post_count=20)
    single = [scraper.scrape_profile("gamma"), scraper.build_competitor_analysis("delta")]

    for analysis in competitors + single:
        assert analysis.scrape_status == "gated" and analysis.top_posts == []
    assert [c.handle for c in competitors] == ["alpha", "beta"] and posts == []
    # Said once, and it names the Chrome window.
    warnings = [r.getMessage() for r in caplog.records if "nothing was read" in r.getMessage()]
    assert len(warnings) == 1 and ("Chrome window" in warnings[0])

    research = ResearchOutput(brand_slug="x", run_id="r", platforms={
        "instagram": PlatformResearch(platform="instagram", competitors=competitors)})
    digest = build_digest(research)
    # Before the fix these had no scrape_status and counted as usable differentiation evidence.
    assert digest["signals"]["usable_competitors"] == 0
    assert digest["signals"]["failed_competitors"] == 2
    assert "instagram:alpha (gated)" in digest["unreliable_inputs"]


@pytest.mark.parametrize("grid, read, posts_read, expected, missing", [
    (["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m"], {"a", "b", "c", "d", "e"}, 5,
     ["a", "b", "c", "d", "e"], []),                              # --post-count 5: only the newest 5 expected
    (["a", "b", "c"], {"a", "b", "c"}, 20, ["a", "b", "c"], []),  # account with 3 posts
    (["a", "b", "c", "d"], {"a", "c"}, 20, ["a", "b", "c", "d"], ["b", "d"]),
    ([f"p{i}" for i in range(20)], {f"p{i}" for i in range(20)}, 20, [f"p{i}" for i in range(12)], []),
])
def test_the_run_check_expects_only_the_posts_a_run_reads(grid, read, posts_read, expected, missing):
    assert _check_script().grid_gaps(grid, read, posts_read) == (expected, missing)


def test_indian_script_comments_reach_the_research_note_whole():
    """Hindi, Tamil and Bengali comments are quoted in the note as written; a long one ends on a whole word."""
    from agency_common.models import CompetitorAnalysis, PlatformResearch, PostData, ResearchOutput
    from agency_research.outputs import _quote, _render_markdown
    from agency_research.scrapers.playwright_instagram import comments_from_page_json

    def c(pk, text, likes):
        return {"node": {"pk": pk, "user": {"username": f"u{pk}"}, "text": text, "comment_like_count": likes,
                         "created_at": 1796039338}}

    long_hindi = "डिलीवरी में 9 दिन लगे और कोई जवाब नहीं आया। " * 8
    page = {"data": {"edges": [c("1", "बहुत अच्छा प्रोडक्ट है", 412), c("2", "மிகவும் நல்லது", 33),
                               c("3", "খুব ভালো জিনিস", 21), c("4", long_hindi, 57)]}}
    post = PostData(platform="instagram", url="https://www.instagram.com/p/p1/",
                    top_comments=comments_from_page_json([json.dumps(page)]))
    note = _render_markdown(ResearchOutput(brand_slug="x", run_id="r", platforms={"instagram": PlatformResearch(
        platform="instagram", competitors=[CompetitorAnalysis(handle="alpha", platform="instagram",
                                                              top_posts=[post])])}))
    for text in ("बहुत अच्छा प्रोडक्ट है", "மிகவும் நல்லது", "খুব ভালো জিনিস"):
        assert f'"{text}"' in note
    quoted = _quote(long_hindi)
    assert quoted in note and quoted.endswith("...")
    assert long_hindi.startswith(quoted[:-3]) and long_hindi[len(quoted) - 3] == " "  # cut at a space


@pytest.mark.parametrize("text, limit, expected", [
    ("short one", 200, "short one"),
    ("alpha beta gamma", 12, "alpha beta..."),
    ("x" * 30, 10, "x" * 10 + "..."),
    ("कि" * 10, 5, "किकि..."),   # no spaces: never ends on a vowel sign left without its letter
])
def test_quotes_are_cut_after_a_whole_word(text, limit, expected):
    from agency_research.outputs import _quote

    assert _quote(text, limit) == expected


def test_summary_line_with_hidden_likes_keeps_date_and_caption():
    from agency_research.scrapers.playwright_instagram import parse_og_description

    parsed = parse_og_description('grest.in on December 10, 2026: "Did you know your swipe can do more?".')
    assert parsed == {"likes": 0, "comments": 0, "timestamp": "December 10, 2026",
                      "caption": "Did you know your swipe can do more?", "likes_hidden": True}
    shown = parse_og_description('53 likes, 2 comments - grest.in on December 5, 2026: "Big things".')
    assert shown["likes"] == 53 and shown["likes_hidden"] is False


def _post_page(code, media_type, *, hidden=False, comments=4, taken_at=1796910025):
    return json.dumps({"data": {"items": [{"code": "OTHER", "media_type": 1}, {
        "code": code, "media_type": media_type, "taken_at": taken_at, "comment_count": comments,
        "like_count": 3, "like_and_view_counts_disabled": hidden,
        "image_versions2": {"candidates": []}}]}})


@pytest.mark.parametrize("media_type, expected", [(1, "Image"), (2, "Reel"), (8, "Carousel")])
def test_page_data_gives_the_real_format(media_type, expected):
    from agency_research.scrapers.playwright_instagram import post_from_page_json

    data = post_from_page_json(["not json", _post_page("ABC", media_type)], "ABC")
    assert data["media_type"] == expected and data["comments"] == 4 and data["likes_hidden"] is False
    assert data["timestamp"] == "December 10, 2026"
    assert post_from_page_json([_post_page("ABC", 8)], "MISSING") == {}


def test_carousel_link_that_reads_like_an_image_is_counted_as_a_carousel():
    from agency_research.scrapers.playwright_instagram import PlaywrightInstagramScraper, post_from_page_json

    post = PostData(platform="instagram", post_id="ABC", media_type="Image", likes=287, comments=3,
                    timestamp="November 11, 2025")
    PlaywrightInstagramScraper._apply_page_data(post, post_from_page_json([_post_page("ABC", 8)], "ABC"))
    assert (post.media_type, post.likes, post.comments, post.timestamp) == ("Carousel", 287, 3, "November 11, 2025")


def test_hidden_likes_post_keeps_its_date_and_comments_and_stays_out_of_the_average():
    from agency_research.scrapers.playwright_instagram import PlaywrightInstagramScraper, post_from_page_json

    hidden = PostData(platform="instagram", post_id="H", media_type="Reel")
    PlaywrightInstagramScraper._apply_page_data(hidden, post_from_page_json([_post_page("H", 2, hidden=True)], "H"))
    assert hidden.likes_hidden and hidden.likes == 0 and hidden.comments == 4
    assert hidden.timestamp == "December 10, 2026"

    analysis = CompetitorAnalysis(handle="grest.in", platform="instagram")
    shown = PostData(platform="instagram", post_id="S", likes=53, comments=2, media_type="Image")
    PlaywrightInstagramScraper._add_posts(analysis, [shown, hidden])
    assert analysis.avg_likes == 53            # not (53 + 0) / 2
    assert analysis.avg_comments == 3          # comments are shown on both
    assert analysis.content_types == {"Image": 1, "Reel": 1}


def test_hashtag_average_leaves_hidden_likes_out():
    from agency_research.analyzers.trends import TrendAnalyzer

    posts = [PostData(platform="instagram", likes=100, hashtags=["phones"]),
             PostData(platform="instagram", likes=0, likes_hidden=True, hashtags=["phones"])]
    (trend,) = TrendAnalyzer().trending_hashtags(posts)
    assert trend.avg_likes == 100


def test_a_browser_that_will_not_launch_leaves_no_playwright_running(fake_playwright, monkeypatch):
    """Left running, Playwright's event loop breaks the LinkedIn, Facebook and Ad Library reads that follow in
    the same thread ("Sync API inside the asyncio loop")."""
    monkeypatch.setattr(pw_module, "chrome_reachable", lambda port: False)

    def will_not_launch(**_kwargs):
        raise RuntimeError("Executable doesn't exist")

    monkeypatch.setattr(fake_playwright.chromium, "launch", will_not_launch)
    scraper = PlaywrightInstagramScraper()
    with pytest.raises(RuntimeError, match="Executable"):
        scraper._start()
    assert fake_playwright.stopped and scraper._pw is None and not scraper.attached


def test_most_liked_list_leaves_out_posts_with_hidden_likes():
    from agency_research.summary import build_summary

    posts = [PostData(platform="instagram", url="https://www.instagram.com/grest.in/p/S/", likes=53, caption="shown"),
             PostData(platform="instagram", url="https://www.instagram.com/grest.in/p/H/", likes_hidden=True,
                      caption="hidden")]
    research = PlatformResearch(platform="instagram", competitors=[
        CompetitorAnalysis(handle="grest.in", platform="instagram", top_posts=posts)])
    summary = build_summary(BrandProfile(slug="maple", name="Maple"), {"instagram": research})

    assert '- @grest.in, 53 likes / 0 comments [post]: "shown"' in summary
    assert '"hidden"' not in summary
