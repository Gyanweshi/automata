"""Did an Instagram run really read the posts? One rule for every scraper, so a bad read never looks like a result."""
from __future__ import annotations

import logging
import re
from datetime import date, datetime, timedelta

from agency_common.models import CompetitorAnalysis, PostData, ResearchOutput

LOGGER = logging.getLogger(__name__)

NOT_READ = {"gated", "error", "empty"}  # "partial" lacks the follower count only: its posts are judged below
MAX_UNDATED = 0.5  # every post page carries its date, so posts without one were never opened


def post_date(text: str | None, today: date | None = None) -> date | None:
    """A post's date from ISO text or as Instagram writes it: "February 7, 2025", or "November 3" with no year
    (the latest November 3 that has passed)."""
    text = (text or "").strip()
    if re.match(r"\d{4}-\d{2}-\d{2}", text):
        try:
            return date.fromisoformat(text[:10])
        except ValueError:
            return None
    try:
        return datetime.strptime(text, "%B %d, %Y").date()
    except ValueError:
        pass
    today = today or date.today()
    for year in (today.year, today.year - 1):
        try:
            found = datetime.strptime(f"{text}, {year}", "%B %d, %Y").date()
        except ValueError:
            continue
        if found <= today + timedelta(days=1):  # a day of slack for time zones
            return found
    return None


def _problem(c: CompetitorAnalysis, posts_wanted: int) -> str:
    if c.scrape_status in NOT_READ or c.bio.startswith("Error:"):
        return c.scrape_error or c.bio or f"profile not read ({c.scrape_status})"
    if c.top_posts:
        undated = sum(post_date(p.timestamp) is None for p in c.top_posts)
        if undated > len(c.top_posts) * MAX_UNDATED:
            return (f"{undated} of {len(c.top_posts)} posts came back without a date: the post pages were not read, "
                    "so their likes, comments and captions are not real")
    elif posts_wanted > 0 and (c.post_count > 0 or c.scrape_status == "partial"):
        return f"the profile shows {c.post_count or 'an unknown number of'} posts but none were read"
    return ""


def reject_unread(competitors: list[CompetitorAnalysis], handles: list[str],
                  posts_wanted: int) -> list[CompetitorAnalysis]:
    """Mark every competitor whose posts were not read as failed and drop the false post data.

    Follower and post counts stay when the profile page gave them. A requested handle that the scraper left out
    comes back as a failed entry, never as silence.
    """
    returned = {c.handle.lstrip("@").lower() for c in competitors}
    checked = list(competitors)
    for handle in handles:
        clean = handle.lstrip("@")
        if clean.lower() not in returned:
            checked.append(CompetitorAnalysis(handle=clean, platform="instagram", scrape_status="error",
                                              scrape_error="the scraper returned nothing for this account"))
    for c in checked:
        problem = _problem(c, posts_wanted)
        if not problem:
            continue
        if c.scrape_status not in NOT_READ:
            c.scrape_status = "error"
        c.scrape_error = problem
        c.top_posts, c.top_hashtags, c.content_types = [], [], {}
        c.avg_likes = c.avg_comments = 0.0
        LOGGER.error("Instagram: @%s was not read: %s", c.handle.lstrip("@"), problem)
    return checked


def dated_posts(posts: list[PostData]) -> list[PostData]:
    """Hashtag-page posts that were really opened; the rest carry likes of 0 that nobody read."""
    kept = [p for p in posts if post_date(p.timestamp)]
    if len(kept) < len(posts):
        LOGGER.warning("Instagram: %d hashtag-page posts left out, their pages were not read", len(posts) - len(kept))
    return kept


def failed_reads(output: ResearchOutput) -> list[str]:
    """One line per Instagram competitor the run did not read; empty when the run is sound."""
    research = output.platforms.get("instagram")
    return [f"@{c.handle.lstrip('@')}: {c.scrape_error or c.scrape_status}"
            for c in (research.competitors if research else []) if c.scrape_status in NOT_READ]
