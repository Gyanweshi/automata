"""End to end: StoryboardAgent.run builds every content type in memory, nothing written, no API calls."""
from __future__ import annotations

import pytest
from agency_common.models import ResearchOutput
from agency_storyboard.prompt_writer import TOOL_SCHEMAS

IMAGE_TOOLS = ("magnific_image", "generic", "nano_banana_2", "nano_banana_pro", "gpt_image_2")
VIDEO_TOOLS = ("magnific_video", "seedance", "kling_3", "veo")


@pytest.mark.parametrize("slides", [3, 5, 7, 10])
def test_carousel_has_hook_middle_and_cta_with_one_prompt_per_slide(agent, brand, slides):
    out = agent.run(brand, "carousel", "5 tips", slide_count=slides)
    assert [s.scene_number for s in out.scenes] == list(range(1, slides + 1))
    assert out.scenes[0].description.startswith("Hook slide")
    assert out.scenes[-1].description.startswith("Call to action")
    assert len(out.prompts) == slides
    assert all(p.positive_prompt for p in out.prompts)


def test_reel_scenes_are_numbered_and_each_has_a_prompt(agent, brand):
    out = agent.run(brand, "reel", "morning routine", tool="seedance", duration_seconds=30)
    assert [s.scene_number for s in out.scenes] == list(range(1, len(out.scenes) + 1))
    assert len(out.prompts) == len(out.scenes)
    assert all(p.tool == "seedance" for p in out.prompts)


def test_post_is_one_scene_one_prompt(agent, brand):
    out = agent.run(brand, "post", "launch day", tool="nano_banana_2")
    assert len(out.scenes) == 1 and len(out.prompts) == 1


def test_image_is_one_prompt_and_no_scenes(agent, brand):
    out = agent.run(brand, "image", "a ceramic cup on a linen table", tool="gpt_image_2",
                    use_case="Instagram static post")
    assert out.scenes == [] and len(out.prompts) == 1
    assert out.prompts[0].aspect_ratio == "4:5"


def test_mood_board_has_brand_identity_and_no_prompts(agent, brand):
    out = agent.run(brand, "mood_board", "spring")
    assert out.scenes == [] and out.prompts == []
    for value in ("#1A1A1A", "#F5F0E8", "Inter Display", "stock handshake photos"):
        assert value in out.mood_board_description


def test_unknown_type_falls_back_to_a_carousel(agent, brand):
    out = agent.run(brand, "something-else", "topic", slide_count=4)
    assert len(out.scenes) == 4 and len(out.prompts) == 4


@pytest.mark.parametrize("tool", IMAGE_TOOLS)
@pytest.mark.parametrize("content_type", ["carousel", "post"])
def test_image_tools_get_an_aspect_ratio_they_support(agent, brand, tool, content_type):
    out = agent.run(brand, content_type, "topic", tool=tool, slide_count=3)
    for prompt in out.prompts:
        assert prompt.aspect_ratio in TOOL_SCHEMAS[tool]["aspect_ratios"]


@pytest.mark.parametrize("tool", VIDEO_TOOLS)
def test_video_tools_get_an_aspect_ratio_they_support(agent, brand, tool):
    out = agent.run(brand, "reel", "topic", tool=tool)
    for prompt in out.prompts:
        assert prompt.aspect_ratio in TOOL_SCHEMAS[tool]["aspect_ratios"]


def test_research_saved_before_visual_dna_was_removed_still_loads_and_runs(agent, brand):
    """Research JSON written before commit b058efe still has visual_dna and comment_analysis keys."""
    old = {
        "brand_slug": "snapshot-brand", "run_id": "2026-12-01_120000",
        "platforms": {"instagram": {"platform": "instagram"}},
        "visual_dna": {"color_palette_trend": "earth tones", "typography_trend": "serif",
                       "pattern_interrupt_opportunity": "flat lay"},
        "comment_analysis": {"clusters": [{"label": "price", "count": 3}]},
    }
    research = ResearchOutput.model_validate(old)
    for content_type in ("carousel", "reel", "post", "image", "mood_board"):
        out = agent.run(brand, content_type, "topic", research=research)
        text = " ".join(p.positive_prompt for p in out.prompts)
        assert "earth tones" not in text and "flat lay" not in text
