"""The research summary: the short Markdown overview stored in ResearchOutput.summary.

One function per section, each reading only what the run collected. The snapshot tests
(tests/test_research_output_snapshots.py) hold the text word for word.
"""
from __future__ import annotations

from collections import Counter

from agency_common.models import AdLibraryReport, BrandProfile, ListeningNodeReport, PlatformResearch, PostData


def build_summary(
    brand: BrandProfile,
    results: dict[str, PlatformResearch],
    listening_node: ListeningNodeReport | None = None,
    ad_library: AdLibraryReport | None = None,
) -> str:
    parts = [f"# Research Summary: {brand.name}\n"]
    for platform, research in results.items():
        parts += platform_section(platform, research)
    parts += content_gap_section(brand, results)
    parts += listening_section(listening_node)
    parts += ad_library_section(ad_library)
    return "\n".join(parts)


def is_joint(post: PostData, handle: str) -> bool:
    """A post on the competitor's grid that another account posted (a collab)."""
    return bool(post.owner) and post.owner.lower() != handle.lstrip("@").lower()


def joint_posts_line(competitors) -> str:
    """One summary line naming, per competitor, the posts another account owns."""
    found = []
    for c in competitors:
        owners = sorted({p.owner for p in c.top_posts if is_joint(p, c.handle)})
        joint = sum(is_joint(p, c.handle) for p in c.top_posts)
        if joint:
            names = ", ".join(f"@{o}" for o in owners)
            found.append(f"@{c.handle.lstrip('@')} {joint} of {len(c.top_posts)} ({names})")
    if not found:
        return ""
    return ("**Joint posts** (on the competitor's grid, posted by another account): " + "; ".join(found) + ".")


def platform_section(platform: str, research: PlatformResearch) -> list[str]:
    # Posts read from each competitor's own page; raw_posts also holds posts from hashtag pages,
    # which any account can have made.
    competitor_posts = [(c.handle, p) for c in research.competitors for p in c.top_posts]
    other_count = max(0, len(research.raw_posts) - len(competitor_posts))
    heading = (f"## {platform.capitalize()} ({len(research.competitors)} competitors, "
               f"{len(competitor_posts)} competitor posts")
    parts = [heading + (f", {other_count} from hashtag pages)\n" if other_count else ")\n")]
    parts += _format_line(research)
    if research.content_themes:
        parts.append(f"**Competitor content themes**: {', '.join(t.theme for t in research.content_themes[:6])}.")
    joint = joint_posts_line(research.competitors)
    if joint:
        parts.append(joint)
    parts += _comments_line(competitor_posts)
    parts += _hashtag_lines(research)
    parts += _most_liked_lines(competitor_posts)
    parts.append("")
    return parts


def _format_line(research: PlatformResearch) -> list[str]:
    formats: Counter = Counter()
    for c in research.competitors:
        formats.update(c.content_types)
    if not formats:
        return []
    return [f"**Format distribution**: {', '.join(f'{fmt} ({cnt})' for fmt, cnt in formats.most_common(3))}."]


def _comments_line(competitor_posts: list[tuple[str, PostData]]) -> list[str]:
    read = [(post, c) for handle, post in competitor_posts for c in post.top_comments
            if c.author.lower() != handle.lstrip("@").lower()]
    if not read:
        return []
    return [f"**Comments read**: {len(read)} real comments on "
            f"{len({post.url for post, _ in read})} posts (in the research note)."]


def _hashtag_lines(research: PlatformResearch) -> list[str]:
    lines = []
    for label, direction in (("Rising tags", "rising"), ("Established tags", "stable")):
        tags = [h.tag for h in research.trending_hashtags if h.trend_direction == direction]
        if tags:
            lines.append(f"**{label}**: {', '.join(tags[:5])}.")
    return lines


def _most_liked_lines(competitor_posts: list[tuple[str, PostData]]) -> list[str]:
    """Ranked by likes as the page shows them; a boosted post ranks here too, so this is not "best performing".
    Competitor posts only: a hashtag page's top post belongs to some other account. Posts whose likes the account
    hid are left out: their 0 is not a count."""
    shown = [hp for hp in competitor_posts if not hp[1].likes_hidden]
    top = sorted(shown, key=lambda hp: (hp[1].likes, hp[1].comments), reverse=True)[:3]
    if not top:
        return []
    lines = ["\n**Most liked competitor posts:**"]
    for handle, post in top:
        snippet = post.caption[:120].replace("\n", " ").strip() + ("..." if len(post.caption) > 120 else "")
        who = f"@{handle.lstrip('@')}"
        if is_joint(post, handle):
            who += f" (joint post, posted by @{post.owner})"
        link = f" {post.url}" if post.url else ""
        lines.append(f"- {who}, {post.likes:,} likes / {post.comments:,} comments "
                     f"[{post.media_type or 'post'}]: \"{snippet}\"{link}")
    return lines


def content_gap_section(brand: BrandProfile, results: dict[str, PlatformResearch]) -> list[str]:
    themes = {t.theme.lower() for r in results.values() for t in r.content_themes[:10]}
    if not themes:
        return []
    return [f"## Content Gap Opportunity\n"
            f"Competitors cluster around: {', '.join(sorted(themes)[:8])}.\n"
            f"Cross-reference with {brand.name}'s content pillars to identify "
            f"angles they're not covering.\n"]


def listening_section(node: ListeningNodeReport | None) -> list[str]:
    if not (node and node.posts):
        return []
    parts = [f"## Community Listening ({', '.join(node.sources) or 'community'} — {len(node.posts)} posts)\n"]
    for title, items, limit in (("Top consumer questions", node.top_questions, 6),
                                ("Recurring debates", node.recurring_debates, 4)):
        if items:
            parts += [f"**{title}:**", *(f"- {item}" for item in items[:limit]), ""]
    if node.emerging_keywords:
        parts.append(f"**Emerging keywords**: {', '.join(node.emerging_keywords[:12])}\n")
    return parts


def ad_library_section(report: AdLibraryReport | None) -> list[str]:
    if not (report and report.ads):
        return []
    parts = [f"## Meta Ad Library ({len(report.ads)} long-running ads)\n"]
    if report.winning_angles:
        parts += ["**Winning angles (ads running 30+ days):**", *(f"- {a}" for a in report.winning_angles[:5]), ""]
    if report.top_ctas:
        parts.append(f"**Dominant CTAs**: {', '.join(report.top_ctas[:4])}\n")
    return parts
