"""CLI entry point for agency-research.

Usage:
    agency-research --brand my-client --workspace ./workspace
    agency-research --brand my-client --platforms ig,li --dry-run
    agency-research --brand my-client --latest
    agency-research --brand my-client --list
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="agency-research",
        description="Social media research agent — scrape competitors, trends, and sentiment",
    )
    p.add_argument("--brand", "-b", required=True, help="Brand slug (matches brands/<slug>.yaml)")
    p.add_argument(
        "--workspace", "-w",
        default=None,
        help="Path to shared workspace directory (default: $AGENCY_WORKSPACE or ./workspace)",
    )
    p.add_argument(
        "--brands-dir",
        default=None,
        help="Path to brands YAML directory (default: $AGENCY_BRANDS_DIR or ./brands)",
    )
    p.add_argument(
        "--platforms", "-p",
        default=None,
        help="Comma-separated platforms to scrape: ig,li,fb (default: all configured)",
    )
    p.add_argument("--post-count", type=int, default=20, help="Posts to fetch per competitor")
    p.add_argument("--dry-run", action="store_true", help="Validate config without API calls")
    p.add_argument("--latest", action="store_true", help="Show latest run output and exit")
    p.add_argument("--list", action="store_true", dest="list_runs", help="List past runs and exit")
    p.add_argument("--format", choices=["json", "summary"], default="summary", help="Output format")
    p.add_argument("--no-markdown", action="store_true", help="Skip writing the Markdown note to the vault")
    p.add_argument(
        "--commit-vault",
        action="store_true",
        help="Write the Markdown note as final and update vault session/Memory notes.",
    )
    p.add_argument("--commit-reason", help="Required approval/finalization reason for --commit-vault.")
    p.add_argument(
        "--scraper",
        choices=["playwright", "browser-act"],
        default="playwright",
        help="Instagram scraper backend (default: playwright, which works in the open Chrome window when there is one)",
    )
    p.add_argument(
        "--chrome-port",
        type=int,
        default=9224,  # = playwright_instagram.DEFAULT_CHROME_PORT and the session opener's --cdp-port (tested)
        help=(
            "Port of the logged-in Chrome window that scripts/open-instagram-session.py opens "
            "(default 9224). The playwright scraper works in it; "
            "0 makes playwright always start its own browser."
        ),
    )
    p.add_argument(
        "--browser-act-proxy-region",
        default=None,
        help="Dynamic proxy region for browser-act Instagram scraping (e.g. US, GB, IN).",
    )
    p.add_argument(
        "--browser-act-mode",
        choices=["stealth", "session"],
        default=None,
        help="browser-act Instagram mode: stealth uses one-off extraction; session reuses a logged-in browser-act session.",
    )
    p.add_argument(
        "--browser-act-session-name",
        default=None,
        help="Prefix for the short-lived browser-act sessions opened in session mode.",
    )
    p.add_argument(
        "--browser-act-browser",
        default=None,
        help="Saved browser-act browser (id or name) that holds the Instagram login (default: instagram-research).",
    )
    p.add_argument(
        "--playwright-post-dwell-seconds",
        type=float,
        default=1.5,
        help="Seconds to wait on each post/reel page before reading its caption/likes/comments "
        "(Playwright scraper only). Increase if captions come back empty on a slow connection.",
    )
    p.add_argument(
        "--evidence-screenshots",
        choices=["failures", "all"],
        default="failures",
        help="Proof screenshots (Playwright: Instagram, LinkedIn and Facebook pages, Meta Ad Library searches): "
        "kept only when a read failed or found nothing (login wall, count missing, no ads), or for every page "
        "with 'all' (for client-facing proof). Copied next to the vault note in attachments/.",
    )
    p.add_argument(
        "--instagram-login-mode",
        choices=["auto", "manual"],
        default="auto",
        help="Instagram login mode for Playwright scraper: auto uses saved session or creds, manual waits for a headed login once and reuses it later.",
    )
    p.add_argument(
        "--social-backend",
        choices=["playwright", "browser-act"],
        default=None,
        help="How LinkedIn, Facebook, Reddit, X and the Ad Library website are read (default: browser-act when "
        "--scraper browser-act, else playwright). Both are free; log in once per site with "
        "python scripts/open-instagram-session.py --mode <playwright|browser-act> --site <linkedin|facebook|x>.",
    )
    p.add_argument(
        "--social-login-mode",
        choices=["auto", "manual"],
        default="auto",
        help="Playwright only: manual opens a visible browser to log in to a site the first time it is needed.",
    )
    p.add_argument(
        "--notebooklm",
        action="store_true",
        help="Feed research output into NotebookLM for AI synthesis",
    )
    p.add_argument(
        "--hashtag-pages",
        action="store_true",
        help="Instagram: also read the pages of the brand's first 3 niche hashtags (off by default: slow, and they "
             "show old popular posts from any account; competitors' own tags are always counted).",
    )
    p.add_argument(
        "--no-contact-sheets",
        dest="contact_sheets",
        action="store_false",
        help="Instagram (Playwright): skip saving each post's picture and the one labelled sheet per competitor "
             "that the note shows for looking at the visual style (about 0.2 s and 20 KB a post).",
    )
    p.add_argument(
        "--parallel",
        action="store_true",
        help="Run independent platform/source/analyzer jobs concurrently.",
    )
    p.add_argument(
        "--max-workers",
        type=int,
        default=4,
        help="Maximum concurrent workers when --parallel is enabled.",
    )

    # Deep research pipeline flags (auto-enabled when brand YAML has relevant config)
    intel = p.add_argument_group(
        "deep intelligence",
        "Listening (1) and ad audit (2). Each auto-enables when the "
        "brand YAML has the relevant config (subreddits, meta_ads.keywords, etc). "
        "Use --all-intel to force-enable all, or the individual flags to override.",
    )
    intel.add_argument(
        "--all-intel",
        action="store_true",
        help="Force-enable the listening and ad audit steps",
    )
    intel.add_argument(
        "--listen",
        action="store_true",
        default=None,
        help="Step 1: Community listening node (Reddit / YouTube RSS / X lists)",
    )
    intel.add_argument(
        "--no-listen",
        action="store_true",
        help="Disable Step 1 even if brand has community config",
    )
    intel.add_argument(
        "--audit-ads",
        action="store_true",
        default=None,
        help="Step 2: Meta Ad Library audit (META_AD_LIBRARY_TOKEN, or the public Ad Library website through the browser)",
    )
    intel.add_argument(
        "--no-audit-ads",
        action="store_true",
        help="Disable Step 2 even if brand has meta_ads.keywords",
    )
    return p


def main():
    parser = build_parser()
    args = parser.parse_args()
    if args.commit_vault and not (args.commit_reason or "").strip():
        parser.error("--commit-reason is required with --commit-vault")
    if args.commit_vault and args.no_markdown:
        parser.error("--no-markdown cannot be combined with --commit-vault")

    from agency_common.brand_loader import load_brand
    from agency_common.config import AgencyConfig
    from agency_common.workspace import WorkspaceManager

    config = AgencyConfig.from_env()
    workspace = WorkspaceManager(workspace_root=args.workspace)

    # --list
    if args.list_runs:
        runs = workspace.list_runs("research", args.brand)
        if not runs:
            print(f"No research runs found for brand '{args.brand}'")
        else:
            print(f"Research runs for '{args.brand}':")
            for r in runs:
                print(f"  {r.name}")
        return

    # --latest
    if args.latest:
        data = workspace.read_latest("research", args.brand)
        if not data:
            print(f"No research data found for brand '{args.brand}'")
            sys.exit(1)
        print(json.dumps(data, indent=2, default=str))
        return

    # Load brand profile
    try:
        brand = load_brand(args.brand, brands_dir=args.brands_dir)
    except FileNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    if args.dry_run:
        print(f"[dry-run] Brand loaded: {brand.name}")
        print(f"[dry-run] Instagram competitors: {brand.competitors.instagram}")
        print(f"[dry-run] LinkedIn competitors: {brand.competitors.linkedin}")
        print(f"[dry-run] Workspace: {workspace.root.resolve()}")
        print(f"[dry-run] Community subreddits: {brand.community.subreddits}")
        print(f"[dry-run] Meta Ad Library keywords: {brand.meta_ads.keywords}")
        print(f"[dry-run] Adjacent industries (search by hand): {brand.adjacent_industries}")
        if args.scraper == "browser-act":
            proxy_region = args.browser_act_proxy_region or config.browser_act_proxy_region
            print(f"[dry-run] Browser-act proxy region: {proxy_region or 'none'}")
        print("[dry-run] OK — no API calls made.")
        return

    platforms = None
    if args.platforms:
        platform_map = {"ig": "instagram", "li": "linkedin", "fb": "facebook"}
        platforms = [platform_map.get(p.strip(), p.strip()) for p in args.platforms.split(",")]

    from .agent import ResearchAgent
    from .outputs import write_research_output
    from .run_quality import failed_reads

    # Resolve deep intel flags
    force_all = getattr(args, "all_intel", False)

    def _flag(enable_arg: str, disable_arg: str) -> bool | None:
        if force_all:
            return True
        if getattr(args, disable_arg, False):
            return False
        if getattr(args, enable_arg, False):
            return True
        return None  # auto-detect from brand config

    enable_listening = _flag("listen", "no_listen")
    enable_ads = _flag("audit_ads", "no_audit_ads")

    browser_act_proxy_region = (
        args.browser_act_proxy_region if args.browser_act_proxy_region is not None else config.browser_act_proxy_region
    )
    browser_act_mode = args.browser_act_mode if args.browser_act_mode is not None else config.browser_act_mode
    browser_act_session_name = (
        args.browser_act_session_name
        if args.browser_act_session_name is not None
        else config.browser_act_session_name
    )
    agent = ResearchAgent(
        config=config,
        scraper=args.scraper,
        browser_act_proxy_region=browser_act_proxy_region or None,
        instagram_login_mode=args.instagram_login_mode,
        browser_act_mode=browser_act_mode or "stealth",
        browser_act_session_name=browser_act_session_name or None,
        playwright_post_dwell_seconds=args.playwright_post_dwell_seconds,
        browser_act_browser=args.browser_act_browser or None,
        social_backend=args.social_backend,
        social_login_mode=args.social_login_mode,
        evidence_screenshots=args.evidence_screenshots,
        chrome_port=args.chrome_port,
        hashtag_pages=args.hashtag_pages,
        contact_sheets=args.contact_sheets,
        workspace_root=args.workspace,
    )
    parallel_note = f", parallel: {args.max_workers} workers" if args.parallel else ""
    # With --format json, stdout carries only the JSON; status lines go to stderr.
    status_out = sys.stderr if args.format == "json" else sys.stdout
    print(f"Running research for '{brand.name}' (scraper: {args.scraper}{parallel_note})...", file=status_out)
    started = time.monotonic()
    output = agent.run(
        brand,
        platforms=platforms,
        post_count=args.post_count,
        enable_listening=enable_listening,
        enable_ads=enable_ads,
        parallel=args.parallel,
        max_workers=args.max_workers,
    )

    unread = failed_reads(output)
    finalize = args.commit_vault and not unread  # a run with unread competitors stays a draft

    # Machine-readable interchange stays in workspace; human-readable notes live in the vault.
    note_status = "final" if finalize else "draft"
    if args.no_markdown:
        md_dir = None
    else:
        from agency_common.output_writer import OutputWriter
        md_dir = OutputWriter.vault_markdown_directory(
            args.brand,
            "Research",
            status=note_status,
            vault_path=config.obsidian_vault_path,
        )
    json_path, md_path = write_research_output(
        output,
        workspace,
        markdown_dir=md_dir,
        status=note_status,
    )
    print(f"Research complete in {time.monotonic() - started:.0f} s. Output: {json_path}", file=status_out)
    if md_path:
        print(f"Markdown report: {md_path}", file=status_out)
        if md_path.with_suffix(".canvas").exists():
            print(f"Canvas board: {md_path.with_suffix('.canvas')}", file=status_out)

    if args.format == "json":
        print(json.dumps(output.model_dump(), indent=2, default=str))
    else:
        print(f"\n{output.summary}")
        for platform, research in output.platforms.items():
            print(f"\n{platform.upper()}")
            print(f"  Competitors analyzed: {len(research.competitors)}")
            print(f"  Trending hashtags: {len(research.trending_hashtags)}")
            if research.trending_hashtags:
                top = research.trending_hashtags[:5]
                print(f"  Top tags: {', '.join(h.tag for h in top)}")
            if research.sentiment:
                s = research.sentiment
                print(f"  Caption tone: {s.positive_pct}% positive, {s.negative_pct}% negative")
        if "instagram" in output.platforms:
            print(f"\nCheck it against the live pages: python scripts/check-research-run.py --brand {args.brand}")

    # Canonical session and Memory updates remain approval-gated.
    if finalize:
        from agency_common.obsidian_writer import log_agent_session, update_brand_memory
        platform_lines = []
        for platform, research in output.platforms.items():
            platform_lines.append(
                f"- **{platform.capitalize()}**: {len(research.competitors)} competitors, "
                f"{len(research.raw_posts)} posts, top tags: "
                f"{', '.join(h.tag for h in research.trending_hashtags[:5])}"
            )
        transcript = "\n".join([
            f"## Brand\n[[Brands/{args.brand}|{brand.name}]]",
            "\n## Platforms researched\n" + "\n".join(platform_lines),
            f"\n## Output\n`{json_path}`",
        ])
        log_agent_session(
            agent_name="ResearchAgent",
            task_summary=f"Competitor research for {brand.name}",
            transcript=transcript,
            tags=["research", "competitor-analysis", f"brand/{args.brand}"],
            commit_vault=True,
            commit_reason=args.commit_reason,
        )
        update_brand_memory(
            brand_slug=args.brand,
            insight=f"Research finalized: {output.summary[:180]}",
            commit_vault=True,
            commit_reason=args.commit_reason,
        )
        print("Vault finalization committed.", file=status_out)

    if unread:
        print(f"\nRESEARCH FAILED: {len(unread)} Instagram competitor(s) were not read. What was read is saved as a "
              "draft; do not use this run for the accounts below.", file=sys.stderr)
        for line in unread:
            print(f"  {line}", file=sys.stderr)
        sys.exit(1)

    if args.notebooklm and md_path:
        _run_notebooklm(brand.name, args.brand, md_path)


def _run_notebooklm(brand_name: str, brand_slug: str, md_path: Path):
    """Feed the markdown research report into a NotebookLM notebook."""
    import subprocess
    import shutil

    nlm = shutil.which("notebooklm")
    if not nlm:
        print("\n[notebooklm] notebooklm CLI not found — skipping. Install with: pip install notebooklm-py")
        return

    # Check auth
    auth_result = subprocess.run([nlm, "auth", "check", "--json"], capture_output=True, text=True)
    try:
        auth_data = json.loads(auth_result.stdout)
        checks = auth_data.get("checks", {})
        # token_fetch can be null (not tested) — only the cookie checks matter
        required = ["storage_exists", "json_valid", "cookies_present", "sid_cookie"]
        authenticated = all(checks.get(k) for k in required)
    except Exception:
        authenticated = False

    if not authenticated:
        print("\n[notebooklm] Not authenticated — run 'notebooklm login' then retry with --notebooklm")
        return

    # Create (or reuse) a notebook for this brand
    title = f"Research: {brand_name}"
    print(f"\n[notebooklm] Creating notebook '{title}'...")
    create_result = subprocess.run(
        [nlm, "create", title, "--json"],
        capture_output=True, text=True
    )
    try:
        nb_data = json.loads(create_result.stdout)
        # CLI wraps result under {"notebook": {...}}
        nb_id = (nb_data.get("notebook") or nb_data).get("id", "")
    except Exception:
        print(f"[notebooklm] Failed to create notebook: {create_result.stdout} {create_result.stderr}")
        return

    if not nb_id:
        print("[notebooklm] No notebook ID returned.")
        return

    # Add the markdown report as a source
    print(f"[notebooklm] Adding research report as source ({md_path.name})...")
    add_result = subprocess.run(
        [nlm, "--notebook", nb_id, "source", "add", str(md_path), "--json"],
        capture_output=True, text=True
    )
    try:
        src_data = json.loads(add_result.stdout)
        src_id = src_data.get("source_id", "")
        print(f"[notebooklm] Source added: {src_id} (status: {src_data.get('status', '?')})")
    except Exception:
        print(f"[notebooklm] Source add output: {add_result.stdout}")

    print("[notebooklm] Notebook ready. Generate a brief with:")
    print(f"  notebooklm --notebook {nb_id} generate report --format briefing-doc")


if __name__ == "__main__":
    main()
