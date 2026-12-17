"""PromptWriter: aspect ratios, negatives, brand identity and the standalone image prompt."""
from __future__ import annotations

import pytest
from agency_common.models import ConsistencyBible, Scene, Shot
from agency_storyboard.prompt_writer import (
    TOOL_SCHEMAS,
    UNIVERSAL_NEGATIVE,
    PromptWriter,
    aspect_ratio_for_use_case,
)


def _scene(shot_type="medium", subject="a rider", action="walking", complexity="simple") -> Scene:
    return Scene(scene_number=1, description="a quiet street", visual_elements=["bicycle"], mood="calm",
                 shots=[Shot(shot_number=1, shot_type=shot_type, subject=subject, action=action,
                             lighting="dawn", complexity=complexity)])


# --- aspect ratio from use case -------------------------------------------------------------------------

@pytest.mark.parametrize("use_case, expected", [
    ("Instagram story", "9:16"),
    ("Instagram reel cover", "9:16"),
    ("Instagram static post", "4:5"),
    ("carousel slide", "4:5"),
    ("YouTube thumbnail", "16:9"),
    ("Pinterest pin", "2:3"),
    ("profile picture", "1:1"),
])
def test_use_case_picks_the_platform_ratio_when_the_tool_has_it(use_case, expected):
    assert aspect_ratio_for_use_case(use_case, TOOL_SCHEMAS["nano_banana_2"]) == expected


def test_use_case_ratio_the_tool_lacks_falls_back_to_the_closest_it_has():
    # LinkedIn is 1.91:1; nano_banana_2 has no 1.91:1, and 16:9 (1.78) is nearest.
    assert aspect_ratio_for_use_case("LinkedIn post", TOOL_SCHEMAS["nano_banana_2"]) == "16:9"


def test_unknown_use_case_gives_none():
    assert aspect_ratio_for_use_case("something unusual", TOOL_SCHEMAS["nano_banana_2"]) is None


@pytest.mark.parametrize("tool", sorted(TOOL_SCHEMAS))
def test_every_tool_default_ratio_is_one_it_supports(tool):
    schema = TOOL_SCHEMAS[tool]
    assert schema["default_aspect"] in schema["aspect_ratios"]


@pytest.mark.parametrize("tool", ["nano_banana_2", "nano_banana_pro", "gpt_image_2"])
@pytest.mark.parametrize("use_case", ["Instagram story", "LinkedIn post", "YouTube thumbnail", "Pinterest pin",
                                      "Instagram static post", "nothing known"])
def test_standalone_image_ratio_is_always_one_the_tool_supports(brand, tool, use_case):
    prompt = PromptWriter(brand).standalone_image_prompt("a cup", tool=tool, use_case=use_case)
    assert prompt.aspect_ratio in TOOL_SCHEMAS[tool]["aspect_ratios"]


def test_explicit_ratio_overrides_the_use_case(brand):
    prompt = PromptWriter(brand).standalone_image_prompt("a cup", use_case="Instagram story", aspect_ratio="1:1")
    assert prompt.aspect_ratio == "1:1"


# --- negatives and brand identity -----------------------------------------------------------------------

def test_brand_avoid_visuals_are_in_every_negative(brand):
    writer = PromptWriter(brand)
    prompts = [writer.scene_to_prompt(_scene()),
               writer.standalone_image_prompt("a cup", tool="nano_banana_2"),
               writer.standalone_image_prompt("a cup", tool="gpt_image_2")]
    for prompt in prompts:
        assert prompt.negative_prompt.startswith(UNIVERSAL_NEGATIVE)
        assert "stock handshake photos" in prompt.negative_prompt
        assert "neon gradients" in prompt.negative_prompt


def test_gpt_image_constraints_carry_the_avoid_list_too(brand):
    prompt = PromptWriter(brand).standalone_image_prompt("a cup", tool="gpt_image_2")
    assert "avoid: stock handshake photos, neon gradients" in prompt.additional_params["constraints"]


@pytest.mark.parametrize("subject, action, complexity", [
    ("a hand", "pouring", "simple"),
    ("a rider", "gripping the handlebar", "simple"),
    ("a machine", "running", "hands_or_mechanical"),
])
def test_hands_and_mechanical_shots_get_the_anatomy_negative(brand, subject, action, complexity):
    prompt = PromptWriter(brand).scene_to_prompt(_scene(subject=subject, action=action, complexity=complexity))
    assert "malformed hands, extra fingers" in prompt.negative_prompt


def test_plain_shot_has_no_anatomy_negative(brand):
    assert "malformed hands" not in PromptWriter(brand).scene_to_prompt(_scene()).negative_prompt


@pytest.mark.parametrize("shot_type", ["macro", "close-up", "Close up"])
def test_close_shots_are_kept_in_colour(brand, shot_type):
    assert "full-color photograph" in PromptWriter(brand).scene_to_prompt(_scene(shot_type=shot_type)).negative_prompt


def test_scene_prompt_carries_brand_style_mood_and_colours(brand):
    positive = PromptWriter(brand).scene_to_prompt(_scene()).positive_prompt
    for value in ("natural light documentary", "calm, grounded", "#1A1A1A", "#F5F0E8", "mood: calm"):
        assert value in positive


def test_consistency_bible_leads_the_prompt(brand):
    bible = ConsistencyBible(subject_descriptors=["woman, 30s, short grey hair"], wardrobe=["olive jacket"],
                             color_grade="warm film")
    positive = PromptWriter(brand).scene_to_prompt(_scene(), bible=bible).positive_prompt
    assert positive.startswith("Subject: woman, 30s, short grey hair, Wardrobe: olive jacket, Color grade: warm film")


def test_scene_prompt_with_no_bible_does_not_start_with_a_comma(brand):
    assert not PromptWriter(brand).scene_to_prompt(_scene()).positive_prompt.startswith(",")


def test_reference_id_is_attached(brand):
    prompt = PromptWriter(brand).scene_to_prompt(_scene(), reference_id="creation-123")
    assert prompt.reference_creation_ids == ["creation-123"]


def test_magnific_video_gets_the_scene_duration(brand):
    writer = PromptWriter(brand)
    timed = _scene().model_copy(update={"duration_seconds": 6})
    assert writer.scene_to_prompt(timed, tool="magnific_video").additional_params == {"duration": 6}


def test_unknown_tool_uses_the_generic_schema(brand):
    prompt = PromptWriter(brand).scene_to_prompt(_scene(), tool="not-a-tool")
    assert prompt.aspect_ratio == TOOL_SCHEMAS["generic"]["default_aspect"]


# --- standalone image prompt ----------------------------------------------------------------------------

def test_gpt_image_uses_the_five_slots(brand):
    prompt = PromptWriter(brand).standalone_image_prompt(
        "a ceramic cup", setting="linen table", action="steaming", composition="top-down", tool="gpt_image_2")
    lines = prompt.positive_prompt.splitlines()
    assert [line.split(":")[0] for line in lines] == ["Scene", "Subject", "Important Details", "Use Case",
                                                      "Constraints"]
    assert set(prompt.additional_params) >= {"scene", "subject", "important_details", "use_case", "constraints"}


def test_nano_banana_prompt_is_prose_ending_in_the_format(brand):
    prompt = PromptWriter(brand).standalone_image_prompt("a ceramic cup", setting="a linen table",
                                                         tool="nano_banana_2", use_case="Instagram story")
    assert "\n" not in prompt.positive_prompt
    assert prompt.positive_prompt.endswith("Format: 9:16.")
    assert "in a linen table" in prompt.positive_prompt


@pytest.mark.parametrize("tool", ["nano_banana_2", "gpt_image_2"])
def test_cinematic_verbose_adds_the_micro_detail_layer(brand, tool):
    writer = PromptWriter(brand)
    standard = writer.standalone_image_prompt("a cup", tool=tool).positive_prompt
    cinematic = writer.standalone_image_prompt("a cup", tool=tool, detail_mode="cinematic_verbose").positive_prompt
    assert "micro-detail" not in standard
    assert "micro-detail" in cinematic


@pytest.mark.parametrize("tool", ["nano_banana_2", "gpt_image_2"])
def test_copy_is_quoted_in_the_brand_font_and_colour(brand, tool):
    prompt = PromptWriter(brand).standalone_image_prompt("a cup", tool=tool, copy="Slow mornings")
    assert '"Slow mornings"' in prompt.positive_prompt
    assert "Inter Display" in prompt.positive_prompt
    assert "#F5F0E8" in prompt.positive_prompt


def test_copy_font_and_colour_fall_back_when_the_brand_has_none(brand):
    bare = brand.model_copy(update={"visual": brand.visual.model_copy(update={
        "fonts": {}, "colors": brand.visual.colors.model_copy(update={"secondary": None})})})
    prompt = PromptWriter(bare).standalone_image_prompt("a cup", copy="Hi")
    assert "a clean sans-serif" in prompt.positive_prompt and "#FFFFFF" in prompt.positive_prompt
