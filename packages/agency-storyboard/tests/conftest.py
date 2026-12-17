"""Shared inputs for the storyboard tests: one fixed brand with a full visual identity, no vault needed."""
from __future__ import annotations

import pytest
from agency_common.config import AgencyConfig
from agency_common.models import BrandColors, BrandProfile, BrandVisual
from agency_storyboard.agent import StoryboardAgent


def make_brand() -> BrandProfile:
    return BrandProfile(
        slug="snapshot-brand",
        name="Snapshot Brand",
        visual=BrandVisual(
            colors=BrandColors(primary="#1A1A1A", secondary="#F5F0E8", accent="#E86C17"),
            fonts={"display": "Inter Display", "body": "Inter"},
            photography_style="natural light documentary",
            mood="calm, grounded",
            avoid_visuals=["stock handshake photos", "neon gradients"],
        ),
    )


@pytest.fixture
def brand() -> BrandProfile:
    return make_brand()


@pytest.fixture
def agent() -> StoryboardAgent:
    # StoryboardAgent.run makes no API calls and reads nothing from the config; it is passed only so the
    # constructor does not need one.
    return StoryboardAgent(config=AgencyConfig())
