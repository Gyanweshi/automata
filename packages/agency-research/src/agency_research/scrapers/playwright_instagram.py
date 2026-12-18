"""Instagram scraper using Playwright browser automation.

Works in the Chrome window that scripts/open-instagram-session.py opens (port 9224) when it is open:
a real, logged-in Chrome that Instagram does not challenge. The scraper opens one tab there, closes it
at the end and never copies the login out of Chrome.

With no such window it starts Playwright's own Chromium. Instagram often shows that browser logged out
(fewer posts) and asks it to prove it is not a robot at login. That browser saves its cookies to
~/.agency/ig_session.json; a manual-login mode opens it visibly for a one-time sign-in.

Falls back gracefully on any per-handle error.
"""
from __future__ import annotations

import json
import logging
import re
import unicodedata
import time
import urllib.request
from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime, timezone

from agency_common.models import CompetitorAnalysis, PostComment, PostData

from .social_parsers import parse_labelled_count

logger = logging.getLogger(__name__)

SESSION_PATH = Path.home() / ".agency" / "ig_session.json"
# The debugging port of the Chrome window scripts/open-instagram-session.py opens (its --cdp-port default).
DEFAULT_CHROME_PORT = 9224
POST_LINKS = "a[href*='/p/'], a[href*='/reel/']"
# Only a logged-in page links to messages; checked 2026-12-17 on the home, profile and post pages, both ways.
LOGGED_IN_MARK = "a[href^='/direct/inbox']"
LOGGED_OUT_PATHS = ("/accounts/login", "/challenge/", "/checkpoint/", "/accounts/suspended")
_SHORTCODE_RE = re.compile(r"/(?:p|reel)/([^/?#]+)")
# The post page embeds its first comments as JSON in <script type="application/json"> tags.
COMMENT_SCRIPTS_JS = (
    "els => els.map(e => e.textContent).filter(t => t.includes('comment_like_count'))"
)
# Smallest picture at least this wide: enough to see the style on a contact sheet, about 20 KB a post.
COVER_MIN_WIDTH = 480
# Mentions, tags, links and anything with a digit (giveaway order codes like ESODHHOTBG85) are not words.
_NOT_WORDS = re.compile(r"(@[\w.]+|#\w+|https?://\S+|\S*\d\S*)")
# A word has at least this many letters (vowel signs and other marks count with their letter).
_MIN_WORD = 3
# A one-word comment still counts when this many people liked it ("Tiffin💔😫", 294 likes).
LIKED_SHORT_COMMENT = 20


def _words(text: str) -> list[str]:
    """Runs of letters plus the marks attached to them.

    Python's \\w does not match combining marks (Unicode Mn/Mc), so a regex word splits Devanagari, Tamil and
    other Indic words at every vowel sign: "बहुत अच्छा" would read as fragments too short to count, and a Hindi
    comment as no words at all. Digits, underscores and punctuation such as the danda end a word.
    """
    words, current = [], []
    for ch in text:
        if ch.isalpha() or (current and unicodedata.category(ch).startswith("M")):
            current.append(ch)
        elif current:
            words.append("".join(current))
            current = []
    if current:
        words.append("".join(current))
    return words


def is_real_comment(text: str, likes: int = 0) -> bool:
    """False for giveaway entries, bare @mentions and #tags, and emoji-only comments."""
    words = [w for w in _words(_NOT_WORDS.sub(" ", text or "")) if len(w) >= _MIN_WORD]
    return len(words) >= 2 or (len(words) == 1 and likes >= LIKED_SHORT_COMMENT)


def comments_from_page_json(blobs: list[str]) -> list[PostComment]:
    """The real comments in a post page's embedded JSON, once each, most liked first."""
    found: dict[str, PostComment] = {}

    def walk(obj):
        if isinstance(obj, dict):
            if "comment_like_count" in obj and "text" in obj:
                key = str(obj.get("pk") or obj.get("id") or obj["text"])
                likes = int(obj.get("comment_like_count") or 0)
                if key not in found and is_real_comment(obj["text"], likes):
                    stamp = obj.get("created_at")
                    found[key] = PostComment(
                        author=((obj.get("user") or {}).get("username") or ""),
                        text=str(obj["text"]).strip(),
                        likes=likes,
                        posted_at=datetime.fromtimestamp(int(stamp), timezone.utc).date().isoformat() if stamp else "",
                        replies=int(obj.get("child_comment_count") or 0),
                    )
            for value in obj.values():
                walk(value)
        elif isinstance(obj, list):
            for value in obj:
                walk(value)

    for blob in blobs:
        try:
            walk(json.loads(blob))
        except (ValueError, TypeError):
            continue
    return sorted(found.values(), key=lambda c: c.likes, reverse=True)


def cover_from_page_json(blobs: list[str], shortcode: str) -> str:
    """URL of the post's whole first frame from the post page's embedded JSON: the smallest size at least
    COVER_MIN_WIDTH wide. Instagram's og:image is a square crop, so a 4:5 post loses its edges there."""
    def walk(obj):
        if isinstance(obj, dict):
            if obj.get("code") == shortcode and isinstance(obj.get("image_versions2"), dict):
                return obj["image_versions2"].get("candidates") or []
            values = obj.values()
        elif isinstance(obj, list):
            values = obj
        else:
            return None
        for value in values:
            found = walk(value)
            if found:
                return found
        return None

    for blob in blobs:
        try:
            candidates = walk(json.loads(blob))
        except (ValueError, TypeError):
            continue
        sized = [c for c in candidates or [] if c.get("url") and int(c.get("width") or 0) >= COVER_MIN_WIDTH]
        if sized:
            return min(sized, key=lambda c: int(c["width"]))["url"]
        if candidates:
            return max(candidates, key=lambda c: int(c.get("width") or 0)).get("url", "")
    return ""


def chrome_reachable(port: int) -> bool:
    """True when a Chrome with remote debugging answers on this local port."""
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=2)  # nosec B310 - loopback only
        return True
    except OSError:
        return False

# Instagram's og:description / meta description on every post and reel page
# follows this exact shape, e.g.:
#   '12 likes, 3 comments - someuser on June 24, 2026: "caption text here". '
# This works for any public post/reel — no brand- or account-specific assumptions.
_OG_DESCRIPTION_RE = re.compile(
    r"^([\d,\.]+[KkMm]?)\s+(?:likes?|views?)"
    r"(?:,\s+([\d,\.]+[KkMm]?)\s+comments?)?"
    r"\s+-\s+\S+\s+on\s+(.+?):\s+\"(.*)\"\.\s*$",
    re.DOTALL,
)
# The same line when the account hid the post's likes: no counts, only "<account> on <date>: "<caption>"."
_OG_HIDDEN_LIKES_RE = re.compile(r"^\S+\s+on\s+(.+?):\s+\"(.*)\"\.\s*$", re.DOTALL)
# Instagram's media_type in the post page's data
MEDIA_TYPES = {1: "Image", 2: "Reel", 8: "Carousel"}
POST_SCRIPTS_JS = "els => els.map(e => e.textContent).filter(t => t.includes('image_versions2'))"


def _parse_count(raw: str | None) -> int:
    if not raw:
        return 0
    s = raw.replace(",", "").strip()
    try:
        if s.upper().endswith("K"):
            return int(float(s[:-1]) * 1_000)
        if s.upper().endswith("M"):
            return int(float(s[:-1]) * 1_000_000)
        return int(float(s))
    except (ValueError, TypeError):
        return 0


def parse_og_description(text: str) -> dict:
    """Parse Instagram's og:description meta content into likes/comments/date/caption."""
    if not text:
        return {"likes": 0, "comments": 0, "timestamp": "", "caption": "", "likes_hidden": False}
    m = _OG_DESCRIPTION_RE.match(text.strip())
    if not m:
        hidden = _OG_HIDDEN_LIKES_RE.match(text.strip())
        if hidden:  # likes hidden by the account: the page gives no counts, only the date and caption
            return {"likes": 0, "comments": 0, "timestamp": hidden.group(1).strip(),
                    "caption": hidden.group(2).strip(), "likes_hidden": True}
        return {"likes": 0, "comments": 0, "timestamp": "", "caption": "", "likes_hidden": False}
    likes_raw, comments_raw, date_raw, caption = m.groups()
    return {
        "likes": _parse_count(likes_raw),
        "comments": _parse_count(comments_raw),
        "timestamp": date_raw.strip(),
        "caption": caption.strip(),
        "likes_hidden": False,
    }


def post_from_page_json(blobs: list[str], shortcode: str) -> dict:
    """What the post page's own data says about the post: its format ("Image", "Reel", "Carousel"), date
    (as the summary line writes it), comment count and whether the account hid the likes. {} when absent."""
    def walk(obj):
        if isinstance(obj, dict):
            if obj.get("code") == shortcode and "media_type" in obj:
                return obj
            values = obj.values()
        elif isinstance(obj, list):
            values = obj
        else:
            return None
        for value in values:
            found = walk(value)
            if found:
                return found
        return None

    for blob in blobs:
        try:
            item = walk(json.loads(blob))
        except (ValueError, TypeError):
            continue
        if item:
            taken = item.get("taken_at")
            when = datetime.fromtimestamp(int(taken), timezone.utc) if taken else None
            return {
                "media_type": MEDIA_TYPES.get(item.get("media_type"), ""),
                "timestamp": f"{when:%B} {when.day}, {when.year}" if when else "",
                "comments": item.get("comment_count"),
                "likes_hidden": bool(item.get("like_and_view_counts_disabled")),
            }
    return {}


class PlaywrightInstagramScraper:
    """Scrape Instagram in a real browser: the open Chrome window when there is one, else Playwright Chromium.

    Playwright's own browser reuses the cookies saved in ~/.agency/ig_session.json, so a login made there
    once is kept; the Chrome window keeps its own login.
    """

    def __init__(
        self,
        username: str = "",
        password: str = "",
        dry_run: bool = False,
        headless: bool = True,
        manual_login: bool = False,
        post_dwell_seconds: float = 1.5,
        evidence_screenshots: str = "failures",
        chrome_port: int = DEFAULT_CHROME_PORT,
        scroll_pause_seconds: float = 1.5,
    ):
        self.username = username
        self.password = password
        self.dry_run = dry_run
        self.manual_login = manual_login
        self.headless = False if manual_login else headless
        # Time to let each individual post page settle before reading its
        # og:description meta tag. Bump this if captions/likes come back
        # empty on a slow connection.
        self.post_dwell_seconds = post_dwell_seconds
        # "failures": screenshot a profile only when its counts could not be read (login wall, count missing);
        # "all": every profile. The agent sets evidence_dir per run; None means no screenshots.
        self.evidence_screenshots = evidence_screenshots
        self.evidence_dir: Path | None = None
        # Where each post's picture is saved for the contact sheets (<dir>/<handle>/<shortcode>.jpg); the agent
        # sets it per run. None: pictures are not read.
        self.post_images_dir: Path | None = None
        # Work in the Chrome window on this port when it is open; 0 = always start Playwright's own browser.
        self.chrome_port = chrome_port
        # Wait after each scroll of a profile or hashtag grid for the next posts to load.
        self.scroll_pause_seconds = scroll_pause_seconds
        self.attached = False  # True while working in a tab of the open Chrome window
        self._browser = None
        self._context = None
        self._page = None

    # ------------------------------------------------------------------
    # Browser lifecycle
    # ------------------------------------------------------------------

    def _start(self):
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        try:
            self._open_browser()
        except Exception:
            # stop Playwright, or its event loop stays behind and every later Playwright use in this thread
            # (the LinkedIn, Facebook and Ad Library reads) fails with "Sync API inside the asyncio loop"
            self._pw.stop()
            self._pw = self._browser = self._context = self._page = None
            self.attached = False
            raise

    def _open_browser(self):
        if self.chrome_port and chrome_reachable(self.chrome_port):
            # A new tab in the user's logged-in Chrome. Its cookies stay in Chrome: nothing is saved or copied.
            self._browser = self._pw.chromium.connect_over_cdp(f"http://127.0.0.1:{self.chrome_port}")
            self._context = self._browser.contexts[0] if self._browser.contexts else self._browser.new_context()
            self._page = self._context.new_page()
            self.attached = True
            logger.info("Instagram: working in the open Chrome window (port %d).", self.chrome_port)
            return
        if self.chrome_port:
            logger.warning(
                "Instagram: no Chrome window on port %d, so Playwright's own browser is used. Instagram shows it "
                "logged out, and then nothing is read. Open the window with "
                "`python scripts/open-instagram-session.py`, log in once and keep it open.",
                self.chrome_port,
            )
        self._browser = self._pw.chromium.launch(
            headless=self.headless,
            args=["--no-sandbox", "--disable-setuid-sandbox"],
        )
        storage_state = str(SESSION_PATH) if SESSION_PATH.exists() else None
        self._context = self._browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            storage_state=storage_state,
            locale="en-US",
            viewport={"width": 1280, "height": 800},
        )
        self._page = self._context.new_page()

    def _stop(self):
        if self.attached:
            # Close only the tab this run opened. The Chrome window, its other tabs and its login stay.
            try:
                if self._page:
                    self._page.close()
            except Exception as exc:
                logger.debug(f"Closing the research tab failed: {exc}")
            if hasattr(self, "_pw"):
                self._pw.stop()
            self._browser = self._context = self._page = None
            self.attached = False
            return
        if self._context:
            try:
                SESSION_PATH.parent.mkdir(parents=True, exist_ok=True)
                self._context.storage_state(path=str(SESSION_PATH))
            except Exception as e:
                import os
                if os.environ.get("AGENCY_DEBUG") == "1":
                    logger.error(f"Session save failed: {e}", exc_info=True)
        if self._browser:
            self._browser.close()
        if hasattr(self, "_pw"):
            self._pw.stop()
        self._browser = self._context = self._page = None

    def _ensure_logged_in(self) -> bool:
        """Return True if we are logged in (or don't need to be)."""
        page = self._page
        page.goto("https://www.instagram.com/", wait_until="domcontentloaded", timeout=30000)
        time.sleep(3)

        if self._is_logged_in(page):
            return True  # already logged in via saved session

        if self.manual_login:
            logger.info("Instagram manual login requested; waiting for you to sign in in the browser window.")
            if self._wait_for_manual_login(page):
                return True
            logger.warning("Instagram manual login did not complete before timeout.")
            return False

        if not self.username or not self.password:
            logger.warning("Instagram login required but no credentials provided.")
            return False

        logger.info("Logging in to Instagram…")
        try:
            # Navigate directly to login page for a clean form state
            if "accounts/login" not in page.url:
                page.goto("https://www.instagram.com/accounts/login/", wait_until="domcontentloaded", timeout=30000)
                time.sleep(2)

            # Use JS to set values — bypasses headless interactability detection
            page.evaluate("""([u, p]) => {
                function setNativeValue(el, value) {
                    const nativeInputValueSetter = Object.getOwnPropertyDescriptor(
                        window.HTMLInputElement.prototype, 'value').set;
                    nativeInputValueSetter.call(el, value);
                    el.dispatchEvent(new Event('input', { bubbles: true }));
                }
                const uField = document.querySelector('input[name="username"]');
                const pField = document.querySelector('input[name="password"]');
                if (uField) setNativeValue(uField, u);
                if (pField) setNativeValue(pField, p);
            }""", [self.username, self.password])
            time.sleep(1)

            # Submit
            submit = page.query_selector('button[type="submit"]')
            if submit:
                submit.click()
            else:
                page.keyboard.press("Enter")

            # Wait for redirect away from login page
            page.wait_for_function(
                "() => !window.location.href.includes('accounts/login')",
                timeout=20000,
            )
            time.sleep(3)
            logger.info("Instagram login successful.")
        except Exception as exc:
            logger.error(f"Instagram login failed: {exc}")
            return False

        return True

    def _login_required(self, handle: str) -> CompetitorAnalysis:
        """Nothing was read: marked gated, so the report and the evidence check never count it as read.

        Instagram research needs the logged-in Chrome window; Playwright's own browser is shown logged out.
        """
        if not getattr(self, "_login_warned", False):
            self._login_warned = True
            if self.attached:
                logger.warning("Instagram: the Chrome window on port %d is not logged in, so nothing was read. "
                               "Log in to Instagram in that window, keep it open and run the research again.",
                               self.chrome_port)
            else:
                logger.warning("Instagram: nothing was read. Instagram research needs the logged-in Chrome window: "
                               "run `python scripts/open-instagram-session.py`, log in once, keep the window open "
                               "and run the research again.")
        return CompetitorAnalysis(handle=handle, platform="instagram", bio="Error: login required",
                                  scrape_status="gated")

    def _is_logged_in(self, page) -> bool:
        """True only when the page shows the logged-in navigation (the link to messages).

        Logged-out pages have no username box until "Log in" is clicked, so the box alone said "logged in" on them;
        robot-check and suspended pages are not logged in either.
        """
        if any(part in page.url for part in LOGGED_OUT_PATHS):
            return False
        try:
            page.wait_for_selector(LOGGED_IN_MARK, state="attached", timeout=5000)
            return True
        except Exception:
            return False

    def _wait_for_manual_login(self, page, timeout_seconds: int = 300) -> bool:
        """Wait for a human to complete Instagram login in the visible browser."""
        deadline = time.time() + timeout_seconds
        try:
            page.goto("https://www.instagram.com/accounts/login/", wait_until="domcontentloaded", timeout=30000)
            time.sleep(2)
        except Exception as e:
            import os
            import logging
            if os.environ.get("AGENCY_DEBUG") == "1":
                logging.getLogger(__name__).error(e, exc_info=True)

        while time.time() < deadline:
            try:
                if self._is_logged_in(page):
                    logger.info("Instagram manual login detected; saving session state.")
                    return True
            except Exception as e:
                import os
                import logging
                if os.environ.get("AGENCY_DEBUG") == "1":
                    logging.getLogger(__name__).error(e, exc_info=True)
            time.sleep(2)
        return False

    # ------------------------------------------------------------------
    # Public scraping methods
    # ------------------------------------------------------------------

    def scrape_profile(self, handle: str) -> CompetitorAnalysis:
        """Fetch profile metadata for a public Instagram account."""
        handle = handle.lstrip("@")
        if self.dry_run:
            return CompetitorAnalysis(handle=handle, platform="instagram")

        try:
            self._start()
            if not self._ensure_logged_in():
                return self._login_required(handle)

            url = f"https://www.instagram.com/{handle}/"
            self._page.goto(url, wait_until="domcontentloaded", timeout=30000)
            time.sleep(2)

            # Extract from meta tags / page JSON
            return self._read_profile(handle)
        except Exception as exc:
            logger.error(f"Playwright profile scrape failed for @{handle}: {exc}")
            return CompetitorAnalysis(handle=handle, platform="instagram", bio=f"Error: {exc}")
        finally:
            self._stop()

    def scrape_recent_posts(self, handle: str, count: int = 20) -> list[PostData]:
        """Fetch recent posts from a public Instagram profile."""
        handle = handle.lstrip("@")
        if self.dry_run:
            return []

        try:
            self._start()
            if not self._ensure_logged_in():
                return []

            url = f"https://www.instagram.com/{handle}/"
            self._page.goto(url, wait_until="domcontentloaded", timeout=30000)
            time.sleep(2)
            return self._extract_posts_from_page(handle, count)
        except Exception as exc:
            logger.error(f"Playwright posts scrape failed for @{handle}: {exc}")
            return []
        finally:
            self._stop()

    def scrape_hashtag_posts(self, tag: str, count: int = 30) -> list[PostData]:
        """Fetch top posts for a hashtag."""
        tag = tag.lstrip("#")
        if self.dry_run:
            return []

        try:
            self._start()
            if not self._ensure_logged_in():
                return []

            url = f"https://www.instagram.com/explore/tags/{tag}/"
            self._page.goto(url, wait_until="domcontentloaded", timeout=30000)
            time.sleep(2)
            return self._extract_hashtag_posts(tag, count)
        except Exception as exc:
            logger.error(f"Playwright hashtag scrape failed for #{tag}: {exc}")
            return []
        finally:
            self._stop()

    def research_brand(
        self,
        competitor_handles: list[str],
        hashtags: list[str],
        post_count: int = 20,
        hashtag_post_count: int = 20,
    ) -> tuple[list[CompetitorAnalysis], list[PostData]]:
        """Scrape all competitors and hashtags in ONE browser session.

        Returns (competitor_analyses, hashtag_posts).
        This is the preferred entry point — opening one browser is faster
        and avoids repeated login prompts.
        """
        if self.dry_run:
            return (
                [CompetitorAnalysis(handle=h.lstrip("@"), platform="instagram") for h in competitor_handles],
                [],
            )

        competitors: list[CompetitorAnalysis] = []
        hashtag_posts: list[PostData] = []

        try:
            self._start()
            if not self._ensure_logged_in():
                competitors = [self._login_required(h.lstrip("@")) for h in competitor_handles]
                return competitors, hashtag_posts

            # Scrape each competitor profile + posts
            for handle in competitor_handles:
                handle = handle.lstrip("@")
                try:
                    url = f"https://www.instagram.com/{handle}/"
                    self._page.goto(url, wait_until="domcontentloaded", timeout=30000)
                    time.sleep(2)
                    analysis = self._read_profile(handle)
                    self._add_posts(analysis, self._extract_posts_from_page(handle, post_count))
                    competitors.append(analysis)
                except Exception as exc:
                    logger.error(f"Failed scraping @{handle}: {exc}")
                    competitors.append(CompetitorAnalysis(handle=handle, platform="instagram", bio=f"Error: {exc}"))

            # Scrape hashtag pages in the same session
            for tag in hashtags:
                tag = tag.lstrip("#")
                try:
                    url = f"https://www.instagram.com/explore/tags/{tag}/"
                    self._page.goto(url, wait_until="domcontentloaded", timeout=30000)
                    time.sleep(2)
                    posts = self._extract_hashtag_posts(tag, hashtag_post_count)
                    hashtag_posts.extend(posts)
                except Exception as exc:
                    logger.error(f"Failed scraping #{tag}: {exc}")

        except Exception as exc:
            logger.error(f"Playwright research_brand session failed: {exc}")
        finally:
            self._stop()

        return competitors, hashtag_posts

    def build_competitor_analysis(self, handle: str, post_count: int = 20) -> CompetitorAnalysis:
        """Full competitor analysis: profile + posts + computed metrics.

        Opens one browser session for all operations on this handle.
        """
        handle = handle.lstrip("@")
        if self.dry_run:
            return CompetitorAnalysis(handle=handle, platform="instagram")

        try:
            self._start()
            if not self._ensure_logged_in():
                return self._login_required(handle)

            # Profile
            url = f"https://www.instagram.com/{handle}/"
            self._page.goto(url, wait_until="domcontentloaded", timeout=30000)
            time.sleep(2)
            analysis = self._read_profile(handle)

            # Posts
            self._add_posts(analysis, self._extract_posts_from_page(handle, post_count))
            return analysis
        except Exception as exc:
            logger.error(f"Playwright competitor analysis failed for @{handle}: {exc}")
            return CompetitorAnalysis(handle=handle, platform="instagram", bio=f"Error: {exc}")
        finally:
            self._stop()

    # ------------------------------------------------------------------
    # Internal extraction helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _add_posts(analysis: CompetitorAnalysis, posts: list[PostData]) -> None:
        """Keep every post read (grid order: pinned, then newest) and the averages, hashtags and formats."""
        if not posts:
            return
        analysis.top_posts = posts
        shown = [p for p in posts if not p.likes_hidden]  # hidden likes are not 0 likes
        analysis.avg_likes = sum(p.likes for p in shown) / len(shown) if shown else 0.0
        analysis.avg_comments = sum(p.comments for p in posts) / len(posts)
        all_tags = [t for p in posts for t in p.hashtags]
        analysis.top_hashtags = [t for t, _ in Counter(all_tags).most_common(10)]
        type_counts: dict = defaultdict(int)
        for p in posts:
            type_counts[p.media_type or "unknown"] += 1
        analysis.content_types = dict(type_counts)

    def _read_profile(self, handle: str) -> CompetitorAnalysis:
        """Read the open profile page: record what it said and when, and screenshot it when the read failed."""
        seen_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        analysis = self._extract_profile_json(handle)
        if analysis.follower_count > 0:
            analysis.scrape_status = "ok"  # a login pop-up over a profile that still shows its counts is fine
        else:
            analysis.scrape_status = "partial" if self._is_logged_in(self._page) else "gated"
        analysis.profile_seen_at = seen_at
        if analysis.scrape_status != "ok" or self.evidence_screenshots == "all":
            analysis.evidence_screenshot = self._save_evidence(handle)
        return analysis

    def _save_evidence(self, handle: str) -> str:
        """Save a JPEG of the visible page to evidence_dir; return its path, or "" when not saving or it failed."""
        if self.evidence_dir is None:
            return ""
        path = Path(self.evidence_dir) / f"instagram-{re.sub(r'[^A-Za-z0-9._-]', '_', handle)}.jpg"
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            self._page.screenshot(path=str(path), type="jpeg", quality=60)
        except Exception as exc:
            logger.warning(f"Evidence screenshot failed for @{handle}: {exc}")
            return ""
        return str(path)

    def _extract_profile_json(self, handle: str) -> CompetitorAnalysis:
        """Try to pull profile stats from the page's inline JSON or meta tags."""
        page = self._page
        bio = ""
        followers = 0
        following = 0
        post_count = 0

        try:
            # Instagram embeds data in a <script type="application/json"> tag
            content = page.evaluate("""() => {
                const scripts = document.querySelectorAll('script[type="application/json"]');
                for (const s of scripts) {
                    const text = s.textContent;
                    if (text.includes('edge_followed_by') || text.includes('follower_count')) {
                        return text;
                    }
                }
                return null;
            }""")
            if content:
                data = json.loads(content)
                # Try multiple known JSON shapes
                for path in [
                    ["data", "user"],
                    ["user"],
                    ["graphql", "user"],
                ]:
                    node = data
                    for key in path:
                        node = node.get(key, {}) if isinstance(node, dict) else {}
                    if node.get("edge_followed_by"):
                        followers = node["edge_followed_by"].get("count", 0)
                        following = node.get("edge_follow", {}).get("count", 0)
                        post_count = node.get("edge_owner_to_timeline_media", {}).get("count", 0)
                        bio = node.get("biography", "")
                        break
        except Exception as e:
            import os
            import logging
            if os.environ.get("AGENCY_DEBUG") == "1":
                logging.getLogger(__name__).error(e, exc_info=True)

        # Counts come abbreviated (133K, 1.2M), so read them with the shared reader. Prefer the visible header
        # ("133K followers\n17 following"): the meta description ("134K Followers, 20 Following, 2,924 Posts - ...")
        # can be an older copy that nobody sees, so it is only the fallback and its evidence says so.
        source_text = ""
        try:
            desc = page.evaluate(
                "() => document.querySelector('meta[name=\"description\"]')?.content || ''"
            ) or ""
            head = desc.split(" - ")[0].strip()[:200]
            if re.search(r"followers", head, re.I):
                source_text = f"page metadata: {head}"
            if followers == 0:
                followers = parse_labelled_count(desc, "followers")
                following = parse_labelled_count(desc, "following")
                post_count = parse_labelled_count(desc, "posts")
            header = page.evaluate("() => document.querySelector('header')?.innerText || ''") or ""
            if parse_labelled_count(header, "followers"):
                followers = parse_labelled_count(header, "followers")
                following = parse_labelled_count(header, "following") or following
                post_count = parse_labelled_count(header, "posts") or post_count
                count_lines = [line.strip() for line in header.splitlines()
                               if re.search(r"\d.*\b(followers|following|posts)\b", line, re.I)]
                source_text = " · ".join(count_lines)[:200]
        except Exception as e:
            import os
            import logging
            if os.environ.get("AGENCY_DEBUG") == "1":
                logging.getLogger(__name__).error(e, exc_info=True)

        return CompetitorAnalysis(
            handle=handle,
            platform="instagram",
            follower_count=followers,
            following_count=following,
            post_count=post_count,
            bio=bio,
            profile_source_text=source_text,
        )

    def _dig(self, obj, key: str):
        """Recursively search dict/list for first occurrence of key."""
        if isinstance(obj, dict):
            if key in obj:
                return obj[key]
            for v in obj.values():
                result = self._dig(v, key)
                if result is not None:
                    return result
        elif isinstance(obj, list):
            for item in obj:
                result = self._dig(item, key)
                if result is not None:
                    return result
        return None

    def _extract_posts_from_page(self, handle: str, count: int) -> list[PostData]:
        """Collect post links from a profile grid, then visit each one to read
        its real caption/likes/comments off the og:description meta tag.
        """
        page = self._page
        posts: list[PostData] = []
        grid_url = page.url
        try:
            unique_links = self._collect_post_links(count)
        except Exception as exc:
            logger.debug(f"Post link collection from profile page failed: {exc}")
            return posts

        for link in unique_links:
            shortcode = link.rstrip("/").split("/")[-1]
            media_type = "Reel" if "/reel/" in link else "Image"
            post = PostData(
                platform="instagram",
                post_id=shortcode,
                url=link,
                caption="",
                likes=0,
                comments=0,
                media_type=media_type,
            )
            try:
                page.goto(link, wait_until="domcontentloaded", timeout=30000)
                time.sleep(self.post_dwell_seconds)
                og_content = page.evaluate(
                    "() => document.querySelector('meta[property=\"og:description\"]')?.content"
                    " || document.querySelector('meta[name=\"description\"]')?.content || ''"
                )
                parsed = parse_og_description(og_content)
                post.caption = parsed["caption"]
                post.likes = parsed["likes"]
                post.comments = parsed["comments"]
                post.timestamp = parsed["timestamp"]
                post.hashtags = [w.lstrip("#") for w in parsed["caption"].split() if w.startswith("#")]
                post.top_comments = comments_from_page_json(
                    page.eval_on_selector_all("script[type='application/json']", COMMENT_SCRIPTS_JS))
                post.likes_hidden = parsed["likes_hidden"]
                blobs = page.eval_on_selector_all("script[type='application/json']", POST_SCRIPTS_JS)
                self._apply_page_data(post, post_from_page_json(blobs, shortcode))
                if self.post_images_dir is not None:
                    self._save_post_image(page, post, handle, blobs)
            except Exception as exc:
                logger.debug(f"Failed to read post detail for {link}: {exc}")
            posts.append(post)

        # Return to the grid (profile or hashtag page) so any subsequent grid reads stay valid.
        try:
            page.goto(grid_url, wait_until="domcontentloaded", timeout=30000)
        except Exception as exc:
            logger.debug(f"Failed to return to the grid for {handle}: {exc}")

        return posts

    @staticmethod
    def _apply_page_data(post: PostData, data: dict) -> None:
        """Fill in what the summary line lacks from the page's own data: the real format (a carousel's link
        reads like an image's), and the date and comment count when the account hid its likes."""
        if not data:
            return
        post.media_type = data["media_type"] or post.media_type
        post.likes_hidden = post.likes_hidden or data["likes_hidden"]
        post.timestamp = post.timestamp or data["timestamp"]
        if post.likes_hidden and not post.comments and data["comments"]:
            post.comments = int(data["comments"])

    def _save_post_image(self, page, post: PostData, handle: str, blobs: list[str]) -> None:
        """Save the open post's first frame for the contact sheet, downloaded through the same browser tab."""
        post.image_url = cover_from_page_json(blobs, post.post_id)
        if not post.image_url:
            return
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", handle.lstrip("@"))
        path = Path(self.post_images_dir) / safe / f"{re.sub(r'[^A-Za-z0-9_-]', '_', post.post_id)}.jpg"
        try:
            response = page.context.request.get(post.image_url, timeout=15000)
            if response.ok:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(response.body())
                post.image_file = str(path)
        except Exception as exc:  # a missing picture must not cost the post's numbers
            logger.debug(f"Post picture not saved for {post.url}: {exc}")

    def _collect_post_links(self, count: int, max_idle_scrolls: int = 3) -> list[str]:
        """Post and reel links on the open grid, scrolling down until `count` are found.

        Stops early when `max_idle_scrolls` scrolls in a row load nothing new: the account has no more posts,
        or a login wall stopped the grid. Links are kept once per post, in grid order.
        """
        page = self._page
        page.wait_for_selector(POST_LINKS, timeout=10000)
        links: list[str] = []
        seen: set[str] = set()
        idle = 0
        while True:
            before = len(links)
            for href in page.eval_on_selector_all(POST_LINKS, "els => els.map(e => e.href)"):
                match = _SHORTCODE_RE.search(href or "")
                if match and match.group(1) not in seen:
                    seen.add(match.group(1))
                    links.append(href)
            if len(links) >= count:
                break
            idle = idle + 1 if len(links) == before else 0
            if idle >= max_idle_scrolls:
                logger.info("Instagram grid stopped at %d of %d posts.", len(links), count)
                break
            page.evaluate("() => window.scrollTo(0, document.body.scrollHeight)")
            time.sleep(self.scroll_pause_seconds)
        return links[:count]

    def _extract_hashtag_posts(self, tag: str, count: int) -> list[PostData]:
        """Extract visible post links from a hashtag explore page."""
        return self._extract_posts_from_page(tag, count)
