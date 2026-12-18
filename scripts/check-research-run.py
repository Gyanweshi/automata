#!/usr/bin/env python3
"""Check an Instagram research run against the live pages: is what came back true, and is it complete?

Run it after every Instagram research run, with the Chrome window from scripts/open-instagram-session.py open.
It opens one tab in that window, reads, and closes the tab; it never reads the login out of Chrome.

    .venv/Scripts/python.exe scripts/check-research-run.py --brand maple           (Windows)
    .venv/bin/python scripts/check-research-run.py --brand maple                  (Linux, macOS)
    ... --sample 10 --compare <earlier run JSON>                                   (second run: same posts?)

It reports, per competitor:
  - likes, comments and date of sampled posts against each post page's own summary line (only the date when
    the account hid the likes)
  - sampled kept comments: are they on the page as written
  - the newest posts on the profile grid: did the scrape get them all
  - the date of the newest post (an account quiet for 60+ days is flagged) and the joint posts on its grid
It exits 1 when more than 10% of the sampled facts do not match.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from datetime import date, datetime
from pathlib import Path

from agency_research.scrapers.playwright_instagram import (
    DEFAULT_CHROME_PORT,
    POST_LINKS,
    _SHORTCODE_RE,
    chrome_reachable,
    parse_og_description,
)

QUIET_DAYS = 60
MAX_MISMATCH = 0.10
GRID_POSTS = 12


def counts_match(scraped: int, live: int) -> bool:
    """Counts keep moving after a run: within 2% or 2, whichever is larger, is the same count."""
    return abs(scraped - live) <= max(2, round(live * 0.02))


def same_words(text: str) -> str:
    return " ".join(text.split())[:40]


def latest_run(brand: str, workspace: str | None) -> Path:
    from agency_common.config import AgencyConfig  # loads .env, so AGENCY_WORKSPACE applies as in the CLI
    from agency_common.workspace import WorkspaceManager

    AgencyConfig.from_env()
    runs = WorkspaceManager(workspace_root=workspace).list_runs("research", brand)
    if not runs:
        sys.exit(f"No research run for {brand}. Run agency-research first.")
    return max(runs, key=lambda p: p.stat().st_mtime)


def post_ids(data: dict) -> set[str]:
    competitors = data.get("platforms", {}).get("instagram", {}).get("competitors", [])
    return {p.get("post_id") or p["url"].rstrip("/").split("/")[-1] for c in competitors for p in c["top_posts"]}


def post_date(text: str | None, today: date | None = None) -> date | None:
    """A post page's date as Instagram writes it: "February 7, 2025", or "November 3" in the current year."""
    text = (text or "").strip()
    for fmt in ("%B %d, %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text[:10] if fmt == "%Y-%m-%d" else text, fmt).date()
        except ValueError:
            pass
    try:
        return datetime.strptime(f"{text}, {(today or date.today()).year}", "%B %d, %Y").date()
    except ValueError:
        return None


def grid_gaps(grid: list[str], read: set[str], posts_read: int) -> tuple[list[str], list[str]]:
    """The newest grid posts the scrape should hold, and which of them it lacks.

    A run reads at most --post-count posts, so only that many of the newest grid posts are expected (and never
    more than GRID_POSTS, nor more than the grid shows).
    """
    expected = grid[:min(GRID_POSTS, posts_read)]
    return expected, [i for i in expected if i not in read]


def newest_post(posts: list[dict]) -> date | None:
    dates = [d for d in (post_date(p.get("timestamp")) for p in posts) if d]
    return max(dates) if dates else None


def check(data: dict, port: int, sample: int, seed: int) -> int:
    from playwright.sync_api import sync_playwright

    competitors = data.get("platforms", {}).get("instagram", {}).get("competitors", [])
    if not competitors:
        sys.exit("This run has no Instagram competitors to check.")
    rng = random.Random(seed)
    checked = wrong = 0
    with sync_playwright() as pw:
        page = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{port}").contexts[0].new_page()
        try:
            for c in competitors:
                handle = c["handle"].lstrip("@")
                posts = c["top_posts"]
                print(f"\n@{handle}: {len(posts)} posts read")
                newest = newest_post(posts)
                if newest:
                    quiet = (date.today() - newest).days
                    flag = f"  QUIET: nothing new for {quiet} days" if quiet >= QUIET_DAYS else ""
                    print(f"  newest post: {newest}{flag}")
                joint = sorted({p["owner"] for p in posts if p.get("owner") and p["owner"].lower() != handle.lower()})
                if joint:
                    print(f"  joint posts by other accounts: {', '.join('@' + o for o in joint)}")

                page.goto(f"https://www.instagram.com/{handle}/", wait_until="domcontentloaded", timeout=30000)
                time.sleep(4)
                grid = []
                for href in page.eval_on_selector_all(POST_LINKS, "els => els.map(e => e.href)"):
                    m = _SHORTCODE_RE.search(href or "")
                    if m and m.group(1) not in grid:
                        grid.append(m.group(1))
                read = post_ids({"platforms": {"instagram": {"competitors": [c]}}})
                expected, missing = grid_gaps(grid, read, len(posts))
                print(f"  grid: {len(expected) - len(missing)} of the newest {len(expected)} in the scrape"
                      + (f"; missing {', '.join(missing)}" if missing else ""))
                checked += 1
                wrong += bool(missing)

                for post in rng.sample(posts, min(sample, len(posts))):
                    page.goto(post["url"], wait_until="domcontentloaded", timeout=30000)
                    time.sleep(3)
                    live = parse_og_description(page.evaluate(
                        "() => document.querySelector('meta[property=\"og:description\"]')?.content || ''"))
                    if live["likes_hidden"]:
                        # the account hid the likes: the page's line has only the date to compare
                        same = bool(post.get("likes_hidden")) and (
                            post_date(post.get("timestamp")) == post_date(live["timestamp"]))
                        counts, page_says = "likes hidden", f"likes hidden, {live['timestamp']}"
                    else:
                        same = (counts_match(post["likes"], live["likes"])
                                and counts_match(post["comments"], live["comments"])
                                and post_date(post.get("timestamp")) == post_date(live["timestamp"]))
                        counts = f"{post['likes']} likes, {post['comments']} comments"
                        page_says = f"{live['likes']} likes, {live['comments']} comments, {live['timestamp']}"
                    checked += 1
                    wrong += not same
                    note = "" if same else f"  <- page says {page_says}"
                    print(f"  {'ok' if same else 'XX'} {post['url']}: {counts}, "
                          f"{post.get('timestamp') or 'no date'}{note}")
                    comments = post.get("top_comments") or []
                    if comments:
                        body = " ".join(page.inner_text("body").split())
                        cm = rng.choice(comments)
                        seen = same_words(cm["text"]) in body and cm["author"] in body
                        checked += 1
                        wrong += not seen
                        print(f"     {'ok' if seen else 'XX'} comment @{cm['author']}: {same_words(cm['text'])!r}")
        finally:
            page.close()
    share = wrong / checked if checked else 0
    print(f"\n{checked - wrong} of {checked} checks match the live pages ({share:.0%} off).")
    return 1 if share > MAX_MISMATCH else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--brand", help="Check the brand's newest research run")
    parser.add_argument("--json", type=Path, help="Check this research JSON instead")
    parser.add_argument("--workspace", help="Workspace folder (default: as agency-research resolves it)")
    parser.add_argument("--compare", type=Path, help="An earlier run's JSON: how many posts both runs read")
    parser.add_argument("--sample", type=int, default=5, help="Posts to check per competitor (default 5)")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--chrome-port", type=int, default=DEFAULT_CHROME_PORT)
    args = parser.parse_args()
    if not (args.brand or args.json):
        parser.error("give --brand or --json")

    path = args.json or latest_run(args.brand, args.workspace)
    data = json.loads(path.read_text(encoding="utf-8"))
    print(f"Run: {path}")
    if args.compare:
        before, now = post_ids(json.loads(args.compare.read_text(encoding="utf-8"))), post_ids(data)
        print(f"Same posts as {args.compare.name}: {len(before & now)} of {len(now)}")
    if not chrome_reachable(args.chrome_port):
        print(f"No logged-in Chrome on port {args.chrome_port}: run python scripts/open-instagram-session.py, "
              "log in there, then run this again.")
        return 2
    return check(data, args.chrome_port, args.sample, args.seed)


if __name__ == "__main__":
    sys.exit(main())
