"""Bugs found while writing the first storyboard tests (Dec 2026), each fixed; these keep them fixed.

Blender crashed, reel scenes did not add up to the asked length or fit one clip, video tools got no scene
length, reels with no --tool got image prompts, prompts forbade the text and logo they asked for, two
detail modes did nothing, Blender got an unsupported ratio, and empty fields left ", ," in prompts.
"""
from __future__ import annotations

import pytest
from agency_common.models import Scene, Shot
from agency_storyboard.prompt_writer import TOOL_SCHEMAS, PromptWriter


@pytest.mark.parametrize("seconds", [12, 15, 30, 45, 60])
def test_reel_scene_lengths_add_up_to_the_asked_duration(agent, brand, seconds):
    out = agent.run(brand, "reel", "topic", tool="seedance", duration_seconds=seconds)
    assert sum(s.duration_seconds for s in out.scenes) == seconds


@pytest.mark.parametrize("tool", ["seedance", "kling_3", "veo"])
def test_no_reel_scene_is_longer_than_one_clip_of_the_tool(agent, brand, tool):
    out = agent.run(brand, "reel", "topic", tool=tool, duration_seconds=60)
    longest = max(s.duration_seconds for s in out.scenes)
    assert longest <= TOOL_SCHEMAS[tool]["max_duration"]


def test_video_tools_get_the_scene_duration(agent, brand):
    out = agent.run(brand, "reel", "topic", tool="seedance")
    assert all("duration" in p.additional_params for p in out.prompts)


def test_reel_with_the_default_tool_gets_a_video_tool(agent, brand):
    out = agent.run(brand, "reel", "topic")  # the CLI's --tool default is magnific_image
    assert all(p.tool in ("magnific_video", "seedance", "kling_3", "veo") for p in out.prompts)


@pytest.mark.parametrize("tool", ["nano_banana_2", "gpt_image_2"])
def test_image_asked_to_carry_copy_does_not_negate_text(brand, tool):
    prompt = PromptWriter(brand).standalone_image_prompt("a cup", tool=tool, copy="Slow mornings")
    negatives = [n.strip() for n in prompt.negative_prompt.split(",")]
    assert "text" not in negatives


def test_carousel_slides_that_ask_for_type_or_logo_do_not_negate_them(agent, brand):
    out = agent.run(brand, "carousel", "topic", slide_count=4)
    for scene, prompt in zip(out.scenes, out.prompts):
        negatives = [n.strip() for n in prompt.negative_prompt.split(",")]
        wants = " ".join(scene.visual_elements).lower()
        if "typography" in wants or "text" in wants:
            assert "text" not in negatives, f"scene {scene.scene_number}"
        if "logo" in wants:
            assert "logo" not in negatives, f"scene {scene.scene_number}"


@pytest.mark.parametrize("mode", ["concise", "verbose"])
def test_each_detail_mode_changes_the_prompt(brand, mode):
    writer = PromptWriter(brand)
    standard = writer.standalone_image_prompt("a cup", setting="a table", tool="nano_banana_2").positive_prompt
    other = writer.standalone_image_prompt("a cup", setting="a table", tool="nano_banana_2",
                                           detail_mode=mode).positive_prompt
    assert other != standard


@pytest.mark.parametrize("content_type", ["carousel", "reel", "post"])
def test_blender_runs_and_gets_the_camera_angle(agent, brand, content_type):
    out = agent.run(brand, content_type, "topic", tool="blender", slide_count=3)
    assert all("camera_angle" in p.additional_params for p in out.prompts)


def test_blender_carousel_gets_a_ratio_blender_supports(agent, brand):
    out = agent.run(brand, "carousel", "topic", tool="blender", slide_count=3)
    assert all(p.aspect_ratio in TOOL_SCHEMAS["blender"]["aspect_ratios"] for p in out.prompts)


def test_empty_scene_fields_leave_no_empty_list_items(brand):
    scene = Scene(scene_number=1, description="a street", mood="calm",
                  shots=[Shot(shot_number=1, shot_type="wide", subject="a rider", action="walking")])
    assert ", ," not in PromptWriter(brand).scene_to_prompt(scene).positive_prompt


def test_reel_shorter_than_eight_seconds_is_refused(agent, brand):
    with pytest.raises(ValueError, match="at least 8 seconds"):
        agent.run(brand, "reel", "topic", duration_seconds=6)


@pytest.mark.parametrize("seconds", [8, 9, 20, 31, 90])
def test_every_reel_scene_is_at_least_one_second(agent, brand, seconds):
    out = agent.run(brand, "reel", "topic", tool="veo", duration_seconds=seconds)
    assert sum(s.duration_seconds for s in out.scenes) == seconds
    assert all(1 <= s.duration_seconds <= 8 for s in out.scenes)


def test_explicit_aspect_ratio_is_kept_even_when_the_tool_lacks_it(agent, brand):
    out = agent.run(brand, "carousel", "topic", tool="blender", slide_count=3, aspect_ratio="4:5")
    assert all(p.aspect_ratio == "4:5" for p in out.prompts)


def test_concise_is_one_sentence(brand):
    positive = PromptWriter(brand).standalone_image_prompt(
        "a cup", setting="a table", action="steaming", tool="nano_banana_2", detail_mode="concise").positive_prompt
    assert positive == "a cup, steaming, in a table. Format: 4:5."


def test_verbose_is_labelled_lines_and_cinematic_adds_details(brand):
    writer = PromptWriter(brand)
    verbose = writer.standalone_image_prompt("a cup", setting="a table", tool="nano_banana_2",
                                             detail_mode="verbose").positive_prompt.splitlines()
    cinematic = writer.standalone_image_prompt("a cup", setting="a table", tool="nano_banana_2",
                                               detail_mode="cinematic_verbose").positive_prompt.splitlines()
    labels = [line.split(":")[0] for line in verbose[2:]]
    assert labels == ["Setting", "Subject", "Mood", "Style", "Format"]
    assert [line.split(":")[0] for line in cinematic[2:]] == ["Setting", "Subject", "Mood", "Style", "Details",
                                                               "Format"]


def test_unknown_detail_mode_is_refused(brand):
    with pytest.raises(ValueError, match="Unknown detail mode"):
        PromptWriter(brand).standalone_image_prompt("a cup", detail_mode="loud")


def test_scene_without_text_or_logo_still_forbids_both(brand):
    scene = Scene(scene_number=1, description="a quiet street", visual_elements=["bicycle"],
                  shots=[Shot(shot_number=1, shot_type="wide", subject="a rider", action="walking")])
    negatives = [n.strip() for n in PromptWriter(brand).scene_to_prompt(scene).negative_prompt.split(",")]
    assert "text" in negatives and "logo" in negatives


def test_context_is_not_read_as_text(brand):
    scene = Scene(scene_number=1, description="setup", visual_elements=["graphic explaining context"])
    negatives = [n.strip() for n in PromptWriter(brand).scene_to_prompt(scene).negative_prompt.split(",")]
    assert "text" in negatives
