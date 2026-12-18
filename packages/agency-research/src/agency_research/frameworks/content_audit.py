"""Content Audit Matrix framework.

Maps each competitor across: format mix, posting frequency, themes.
Surfaces underused formats. Ranks no competitor by engagement: public counts mix in paid boosts.
Pure data computation — no LLM required.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone

from agency_common.models import (
    BrandProfile,
    ContentAuditResult,
    ContentAuditRow,
    ResearchOutput,
)
from .base import FrameworkBase


class ContentAuditFramework(FrameworkBase):
    OUTPUT_FIELD = "content_audit"
    STALENESS_DAYS = 7

    def is_applicable(self, research: ResearchOutput, brand: BrandProfile) -> bool:
        return any(
            platform.competitors
            for platform in research.platforms.values()
        )

    def analyze(self, research: ResearchOutput, brand: BrandProfile) -> ContentAuditResult:
        rows: list[ContentAuditRow] = []
        # How many competitors post each format at all (not how many posts).
        competitors_per_format: Counter = Counter()

        for platform_key, platform in research.platforms.items():
            # Cross-competitor theme list for this platform
            platform_themes = [t.theme for t in platform.content_themes[:5]]

            for comp in platform.competitors:
                primary_format = (
                    max(comp.content_types, key=comp.content_types.get)
                    if comp.content_types
                    else ""
                )
                competitors_per_format.update(fmt for fmt, cnt in comp.content_types.items() if cnt)

                rows.append(
                    ContentAuditRow(
                        handle=comp.handle,
                        platform=platform_key,
                        primary_format=primary_format,
                        format_mix=dict(comp.content_types),
                        posting_frequency=comp.posting_frequency,
                        primary_themes=platform_themes[:3],
                    )
                )

        # Coverage gaps: formats only one competitor posts, when there are several to compare
        coverage_gaps = (
            sorted(fmt for fmt, count in competitors_per_format.items() if count == 1)
            if len(rows) > 1 else []
        )

        summary_parts = [f"{len(rows)} competitors audited across {len(research.platforms)} platform(s)."]
        if coverage_gaps:
            summary_parts.append(f"Formats only one competitor posts: {', '.join(coverage_gaps[:4])}.")

        return ContentAuditResult(
            computed_at=datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
            rows=rows,
            coverage_gaps=coverage_gaps,
            summary=" ".join(summary_parts),
        )
