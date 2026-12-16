"""Instagram scraper using Playwright browser automation.

Falls back gracefully on any per-handle error. Saves session cookies to
~/.agency/ig_session.json so login only happens once. A manual-login mode can
open a visible browser, let the user sign in once, and reuse the saved session
on later runs.
"""
from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime, timezone

from agency_common.models import CompetitorAnalysis, PostData

from .social_parsers import parse_labelled_count

logger = logging.getLogger(__name__)

SESSION_PATH = Path.home() / ".agency" / "ig_session.json"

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
        return {"likes": 0, "comments": 0, "timestamp": "", "caption": ""}
    m = _OG_DESCRIPTION_RE.match(text.strip())
    if not m:
        return {"likes": 0, "comments": 0, "timestamp": "", "caption": ""}
    likes_raw, comments_raw, date_raw, caption = m.groups()
    return {
        "likes": _parse_count(likes_raw),
        "comments": _parse_count(comments_raw),
        "timestamp": date_raw.strip(),
        "caption": caption.strip(),
    }


class PlaywrightInstagramScraper:
    """Scrape Instagram via a real browser session (Playwright Chromium).

    On first use, opens a visible browser for login if no saved session exists.
    Subsequent runs reuse the saved session cookies — no re-login needed.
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
        self._browser = None
        self._context = None
        self._page = None

    # ------------------------------------------------------------------
    # Browser lifecycle
    # ------------------------------------------------------------------

    def _start(self):
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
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

    def _is_logged_in(self, page) -> bool:
        return "accounts/login" not in page.url and not page.query_selector('input[name="username"]')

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
                return CompetitorAnalysis(handle=handle, platform="instagram", bio="Error: login required")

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
                for h in competitor_handles:
                    competitors.append(CompetitorAnalysis(
                        handle=h.lstrip("@"), platform="instagram", bio="Error: login required"
                    ))
                return competitors, hashtag_posts

            # Scrape each competitor profile + posts
            for handle in competitor_handles:
                handle = handle.lstrip("@")
                try:
                    url = f"https://www.instagram.com/{handle}/"
                    self._page.goto(url, wait_until="domcontentloaded", timeout=30000)
                    time.sleep(2)
                    analysis = self._read_profile(handle)
                    posts = self._extract_posts_from_page(handle, post_count)
                    if posts:
                        analysis.top_posts = posts[:5]
                        analysis.avg_likes = sum(p.likes for p in posts) / len(posts)
                        analysis.avg_comments = sum(p.comments for p in posts) / len(posts)
                        all_tags = [t for p in posts for t in p.hashtags]
                        analysis.top_hashtags = [t for t, _ in Counter(all_tags).most_common(10)]
                        type_counts: dict = defaultdict(int)
                        for p in posts:
                            type_counts[p.media_type or "unknown"] += 1
                        analysis.content_types = dict(type_counts)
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
                return CompetitorAnalysis(handle=handle, platform="instagram", bio="Error: login required")

            # Profile
            url = f"https://www.instagram.com/{handle}/"
            self._page.goto(url, wait_until="domcontentloaded", timeout=30000)
            time.sleep(2)
            analysis = self._read_profile(handle)

            # Posts
            posts = self._extract_posts_from_page(handle, post_count)
            if posts:
                analysis.top_posts = posts[:5]
                analysis.avg_likes = sum(p.likes for p in posts) / len(posts)
                analysis.avg_comments = sum(p.comments for p in posts) / len(posts)
                all_tags = [t for p in posts for t in p.hashtags]
                analysis.top_hashtags = [t for t, _ in Counter(all_tags).most_common(10)]
                type_counts: dict = defaultdict(int)
                for p in posts:
                    type_counts[p.media_type or "unknown"] += 1
                analysis.content_types = dict(type_counts)

            return analysis
        except Exception as exc:
            logger.error(f"Playwright competitor analysis failed for @{handle}: {exc}")
            return CompetitorAnalysis(handle=handle, platform="instagram", bio=f"Error: {exc}")
        finally:
            self._stop()

    # ------------------------------------------------------------------
    # Internal extraction helpers
    # ------------------------------------------------------------------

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
        try:
            # Collect post + reel links from the grid
            page.wait_for_selector("a[href*='/p/'], a[href*='/reel/']", timeout=10000)
            links = page.eval_on_selector_all(
                "a[href*='/p/'], a[href*='/reel/']",
                "els => els.map(e => e.href)"
            )
            seen = set()
            unique_links = []
            for link in links:
                if link not in seen:
                    seen.add(link)
                    unique_links.append(link)
        except Exception as exc:
            logger.debug(f"Post link collection from profile page failed: {exc}")
            return posts

        for link in unique_links[:count]:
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
            except Exception as exc:
                logger.debug(f"Failed to read post detail for {link}: {exc}")
            posts.append(post)

        # Return to the profile page so any subsequent grid reads stay valid.
        try:
            page.goto(f"https://www.instagram.com/{handle}/", wait_until="domcontentloaded", timeout=30000)
        except Exception as exc:
            logger.debug(f"Failed to return to profile page for @{handle}: {exc}")

        return posts

    def _extract_hashtag_posts(self, tag: str, count: int) -> list[PostData]:
        """Extract visible post links from a hashtag explore page."""
        return self._extract_posts_from_page(tag, count)
