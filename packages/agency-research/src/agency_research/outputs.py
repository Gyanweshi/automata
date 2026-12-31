"""Write research output as workspace JSON and a human-readable Markdown note."""
from __future__ import annotations

import re
import shutil
import unicodedata
from pathlib import Path

from agency_common.canvas import CARD_WIDTH, CYAN, PURPLE, Canvas, card_height, section_grid, vault_relative
from agency_common.models import ResearchOutput
from agency_common.output_writer import OutputWriter
from agency_common.workspace import WorkspaceManager


def write_research_output(
    output: ResearchOutput,
    workspace: WorkspaceManager,
    markdown_dir: Path | None = None,
    *,
    status: str = "draft",
    canvas: bool = True,
) -> tuple[Path, Path | None]:
    """
    Write ResearchOutput to workspace as JSON and optionally to a Markdown directory, with a matching
    `.canvas` board beside the note. Returns (json_path, md_path).
    """
    json_path = workspace.write("research", output.brand_slug, output)

    md_path = None
    if markdown_dir:
        md_path = markdown_dir / f"{output.run_id}-research.md"
        links = _copy_evidence(output, markdown_dir / "attachments")
        md_content = _render_markdown(output, evidence_links=links)
        frontmatter = OutputWriter.standard_frontmatter(
            "research", output.brand_slug, output.run_id,
            tags=["competitor-analysis"] + list(output.platforms.keys()),
            status=status,
        )
        OutputWriter.write_markdown(md_content, md_path, frontmatter)
        if canvas:
            research_canvas(output, md_path, links).write(md_path.with_suffix(".canvas"))

    return json_path, md_path


def research_canvas(output: ResearchOutput, md_path: Path,
                    evidence_links: dict[tuple[str, str], str] | None = None) -> Canvas:
    """A board for Obsidian: summary and the full report on top, one group per finding area below, then the
    post contact sheets."""
    board = Canvas(seed=f"{output.brand_slug}/{output.run_id}/research")
    summary = f"# Research: {output.brand_slug}\n{output.run_id}"
    if output.summary:
        summary += f"\n\n{output.summary}"
    board.text(summary, 0, 0, CARD_WIDTH, color=PURPLE)
    board.file(vault_relative(md_path), CARD_WIDTH + 80, 0, CARD_WIDTH, 400)
    top = max(card_height(summary), 400) + 140
    section_grid(board, _research_sections(output), x=0, y=top, columns=3, color=CYAN)
    sheets = _contact_sheets(output, evidence_links or {})
    if sheets:
        bottom = max((n["y"] + n["height"] for n in board.to_dict()["nodes"]), default=0) + 140
        width, gap = 2 * CARD_WIDTH, 80
        board.group("Post images (look at the style yourself)", -30, bottom - 50,
                    len(sheets) * (width + gap) - gap + 60, 1260 + 80)
        for index, (_, link) in enumerate(sheets):
            board.file(link, index * (width + gap), bottom, width, 1260)
    return board


def _contact_sheets(output: ResearchOutput, links: dict[tuple[str, str], str]) -> list[tuple[str, str]]:
    """(competitor, vault link) for every contact sheet copied next to the note, in report order."""
    return [(c.handle, links[(f"{platform}-contact", c.handle)])
            for platform, research in output.platforms.items() for c in research.competitors
            if (f"{platform}-contact", c.handle) in links]


def _bullets(items, limit: int = 10) -> str:
    return "\n".join(f"- {item}" for item in list(items)[:limit])


def _followers_and_likes(c) -> tuple[str, str]:
    """
    Raw public counts only; no engagement rate, since public counts mix in paid boosts.
    A 0 means the scrape did not get the count (or likes are hidden), so show n/a rather than a fake 0.
    """
    followers = f"{c.follower_count:,}" if c.follower_count > 0 else "n/a"
    likes = f"{c.avg_likes:.0f}" if c.avg_likes > 0 else "n/a"
    return followers, likes


def _copy_evidence(output: ResearchOutput, attachments_dir: Path) -> dict[tuple[str, str], str]:
    """Copy evidence screenshots from the workspace next to the note; return vault links keyed by
    (platform, handle), and ("adlibrary", keyword) for Ad Library searches."""
    links: dict[tuple[str, str], str] = {}

    def copy(screenshot: str, key: tuple[str, str], name: str) -> None:
        source = Path(screenshot) if screenshot else None
        if source is None or not source.is_file():
            return
        target = attachments_dir / f"{output.run_id}-{key[0]}-{re.sub(r'[^A-Za-z0-9._-]+', '_', name)}{source.suffix}"
        attachments_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        links[key] = vault_relative(target)

    for platform, research in output.platforms.items():
        for c in research.competitors:
            name = c.handle.lstrip("@").rstrip("/").rsplit("/", 1)[-1]
            copy(c.evidence_screenshot, (platform, c.handle), name)
            copy(c.contact_sheet, (f"{platform}-contact", c.handle), name)
    if output.ad_library:
        for search in output.ad_library.searches:
            copy(search.screenshot, ("adlibrary", search.keyword), search.keyword)
    return links


def _ad_search_lines(searches, links: dict[tuple[str, str], str]) -> list[str]:
    """One line per Ad Library search: what it showed, when, and the screenshot when one was kept."""
    lines = []
    for s in searches:
        what = {"ok": f"{s.ads_found} ads shown", "empty": "no ads shown", "gated": "login wall, nothing read"}.get(
            s.status, f"not read ({s.status})")
        link = links.get(("adlibrary", s.keyword))
        shot = f" ([[{link}|screenshot]])" if link else ""
        seen = f", seen {s.seen_at[:10]} {s.seen_at[11:16]} UTC" if s.seen_at else ""
        lines.append(f'- "{s.keyword}": {what}{shot} ([search]({s.url}){seen})')
    return lines


def _evidence_lines(platform: str, competitors, links: dict[tuple[str, str], str]) -> list[str]:
    """Per competitor read by a scraper that records evidence: the page's own words, or why there are none."""
    lines = []
    for c in competitors:
        if not c.profile_seen_at:
            continue
        seen = f"seen {c.profile_seen_at[:10]} {c.profile_seen_at[11:16]} UTC"
        if c.scrape_status == "gated":
            what = "login wall, counts not read"
        elif c.profile_source_text:
            what = f'"{c.profile_source_text}"'
        else:
            what = "follower count not found on the page"
        link = links.get((platform, c.handle))
        if link:
            label = "screenshot of the login wall" if c.scrape_status == "gated" else "screenshot"
            what += f" ([[{link}|{label}]])"
        lines.append(f"- {c.handle}: {what} ({seen})")
    return lines


COMMENTS_PER_COMPETITOR = 8


def top_comments(competitor, limit: int = COMMENTS_PER_COMPETITOR) -> list[tuple[object, object]]:
    """(post, comment) pairs across a competitor's posts, most liked first; the competitor's own replies left out."""
    own = competitor.handle.lstrip("@").lower()
    pairs = [(post, c) for post in competitor.top_posts for c in post.top_comments if c.author.lower() != own]
    return sorted(pairs, key=lambda pc: pc[1].likes, reverse=True)[:limit]


def _quote(text: str, limit: int = 200) -> str:
    """One line, at most ``limit`` characters, cut after a whole word.

    Never mid-word: in Hindi, Tamil or Bengali a cut inside a word can split a letter from its vowel sign and
    leave a broken letter. Text with no spaces (Chinese, one long tag) is cut before any trailing mark instead.
    """
    one_line = " ".join(text.split()).replace("|", "/")
    if len(one_line) <= limit:
        return one_line
    cut = one_line[:limit]
    if one_line[limit] != " " and " " in cut:
        cut = cut[:cut.rfind(" ")]
    else:
        end = limit
        while end > 0 and unicodedata.category(one_line[end]).startswith("M"):
            end -= 1
        cut = one_line[:end]
    return cut.rstrip() + "..."


def _research_sections(output: ResearchOutput) -> list[tuple[str, list[str]]]:
    sections: list[tuple[str, list[str]]] = []
    for platform, research in output.platforms.items():
        cards = []
        if research.competitors:
            rows = ["| Handle | Followers | Avg likes |", "|---|---|---|"]
            rows += ["| {} | {} | {} |".format(c.handle, *_followers_and_likes(c))
                     for c in research.competitors[:10]]
            cards.append("**Competitors**\n\n" + "\n".join(rows))
        if research.trending_hashtags:
            cards.append("**Trending hashtags**\n" + _bullets(
                f"{h.tag} ({h.trend_direction})" for h in research.trending_hashtags))
        if research.sentiment:
            s = research.sentiment
            cards.append(f"**Caption tone** ({s.sample_size} competitor posts)\n- Positive {s.positive_pct}%\n"
                         f"- Neutral {s.neutral_pct}%\n- Negative {s.negative_pct}%")
        for c in research.competitors:
            pairs = top_comments(c, 5)
            if pairs:
                cards.append(f"**What commenters said on {c.handle}**\n" + _bullets(
                    f'"{_quote(cm.text, 120)}" ({cm.likes} likes)' for _, cm in pairs))
        if cards:
            sections.append((platform.capitalize(), cards))
    if output.cross_platform_themes:
        sections.append(("Themes", [_bullets(
            f"**{t.theme}** ({t.frequency}): {', '.join(t.keywords[:3])}" for t in output.cross_platform_themes)]))
    ln = output.listening_node
    if ln and (ln.top_questions or ln.recurring_debates):
        cards = []
        if ln.top_questions:
            cards.append("**Top questions**\n" + _bullets(ln.top_questions))
        if ln.recurring_debates:
            cards.append("**Recurring debates**\n" + _bullets(ln.recurring_debates, 6))
        sections.append(("Community listening", cards))
    al = output.ad_library
    if al and (al.winning_angles or al.top_ctas):
        cards = []
        if al.winning_angles:
            cards.append("**Winning angles (30+ day ads)**\n" + _bullets(al.winning_angles, 8))
        if al.top_ctas:
            cards.append("**Dominant CTAs**\n" + _bullets(al.top_ctas, 5))
        sections.append(("Ad library", cards))
    return sections


def _render_markdown(output: ResearchOutput, evidence_links: dict[tuple[str, str], str] | None = None) -> str:
    lines = [f"# Research Report: {output.brand_slug}", f"**Run ID**: {output.run_id}\n"]

    if output.summary:
        lines += ["## Summary", output.summary, ""]

    for platform, research in output.platforms.items():
        lines.append(f"## {platform.capitalize()}")
        if research.competitors:
            lines.append("### Competitors\n")
            lines.append("| Handle | Followers | Avg Likes |")
            lines.append("|--------|-----------|-----------|")
            for c in research.competitors:
                followers, likes = _followers_and_likes(c)
                lines.append(f"| {c.handle} | {followers} | {likes} |")
            lines.append("")
            failed = [c for c in research.competitors if c.scrape_error]
            if failed:
                lines.append("**Not read, so nothing below covers them:**")
                lines += [f"- {c.handle}: {c.scrape_error}" for c in failed]
                lines.append("")
            evidence = _evidence_lines(platform, research.competitors, evidence_links or {})
            if evidence:
                lines.append("Counts as the profile page showed them:")
                lines += evidence
                lines.append("")

        if research.trending_hashtags:
            lines.append("### Trending Hashtags\n")
            lines.append("Tags on the competitors' own posts, plus any hashtag pages read (--hashtag-pages), "
                         "which any account can post to.\n")
            lines.append("| Hashtag | Posts | Avg Likes | Direction |")
            lines.append("|---------|-------|-----------|-----------|")
            for h in research.trending_hashtags[:10]:
                lines.append(f"| {h.tag} | {h.post_count} | {h.avg_likes:.0f} | {h.trend_direction} |")
            lines.append("")

        commented = [(c, top_comments(c)) for c in research.competitors]
        commented = [(c, pairs) for c, pairs in commented if pairs]
        if commented:
            lines.append("### What Commenters Said\n")
            lines.append("Comments as written under the competitors' posts, most liked first. Giveaway entries, "
                         "bare tags and emoji-only comments are left out. Read them in full before drawing a "
                         "conclusion: a few loud complaints are not the whole audience.\n")
            for c, pairs in commented:
                lines.append(f"**{c.handle}**\n")
                for post, cm in pairs:
                    when = f", {cm.posted_at}" if cm.posted_at else ""
                    on = f" ([post]({post.url}))" if post.url else ""
                    lines.append(f'- "{_quote(cm.text)}" (@{cm.author}, {cm.likes} likes{when}){on}')
                lines.append("")

        sheet_links = evidence_links or {}
        sheets = [(c.handle, sheet_links[(f"{platform}-contact", c.handle)]) for c in research.competitors
                  if (f"{platform}-contact", c.handle) in sheet_links]
        if sheets:
            lines.append("### Post Images\n")
            lines.append("Every post read, one sheet per competitor, in profile grid order with date, likes and "
                         "format. Nothing here describes the pictures: look at them before saying anything about "
                         "a competitor's visual style.\n")
            for handle, link in sheets:
                lines += [f"**{handle}**\n", f"![[{link}]]\n"]

        if research.sentiment:
            s = research.sentiment
            lines += [
                "### Caption Tone",
                "How the competitors' own captions read, word by word; not what their audience says.",
                f"- Positive: {s.positive_pct}%",
                f"- Neutral: {s.neutral_pct}%",
                f"- Negative: {s.negative_pct}%",
                f"- Sample size: {s.sample_size} competitor posts",
                "",
            ]

    if output.cross_platform_themes:
        lines.append("## Cross-Platform Content Themes\n")
        for theme in output.cross_platform_themes[:10]:
            lines.append(f"- **{theme.theme}** ({theme.frequency} mentions) — {', '.join(theme.keywords[:3])}")
        lines.append("")

    # ---- Step 1: Community listening node ----
    ln = output.listening_node
    if ln and ln.posts:
        sources_str = ", ".join(ln.sources) or "community"
        lines.append(f"## Community Listening Node ({sources_str})\n")
        lines.append(f"**Posts collected**: {len(ln.posts)}\n")
        if ln.top_questions:
            lines.append("### Top Consumer Questions\n")
            for q in ln.top_questions[:10]:
                lines.append(f"- {q}")
            lines.append("")
        if ln.recurring_debates:
            lines.append("### Recurring Debates\n")
            for d in ln.recurring_debates[:6]:
                lines.append(f"- {d}")
            lines.append("")
        if ln.emerging_keywords:
            lines.append(f"**Emerging keywords**: {', '.join(ln.emerging_keywords[:15])}\n")

    # ---- Step 2: Meta Ad Library ----
    al = output.ad_library
    if al and (al.ads or al.searches):
        lines.append(f"## Meta Ad Library Audit ({len(al.ads)} long-running ads)\n")
        if al.searches:
            lines.append("### Searches\n")
            lines += _ad_search_lines(al.searches, evidence_links or {})
            lines.append("")
        if al.winning_angles:
            lines.append("### Winning Angles (30+ day ads)\n")
            for angle in al.winning_angles[:8]:
                lines.append(f"- {angle}")
            lines.append("")
        if al.top_ctas:
            lines.append(f"**Dominant CTAs**: {', '.join(al.top_ctas[:5])}\n")
        if al.ads[:5]:
            lines.append("### Sample Long-Running Ads\n")
            lines.append("| Page | Days Running | Hook |")
            lines.append("|------|--------------|------|")
            for ad in sorted(al.ads, key=lambda a: a.days_running, reverse=True)[:8]:
                hook = (ad.hook or ad.ad_copy)[:60].replace("|", "/")
                lines.append(f"| {ad.page_name} | {ad.days_running} | {hook} |")
            lines.append("")

    lines.append("---\n*Generated by Research Agent. Review before sharing.*")
    return "\n".join(lines)
