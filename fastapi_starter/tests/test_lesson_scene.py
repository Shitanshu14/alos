from pytest import approx
from PIL import Image

from app.services.lesson_outline import english_lesson_script, lesson_sections
from app.services.lesson_photos import LessonPhoto
from app.services.lesson_scene import LessonScene, narrate_incline
from app.services.visual_scene import draw_photo_stages, draw_physical_scene
from app.services.video_rendering_service import _parse_scene_details


def test_scene_uses_source_to_plan_a_roll_down_a_slope():
    scene = LessonScene.plan("Motion", "Apple नीचे जाती है।", "An apple rolls down a ramp.")
    assert scene.visual["layout"] == "incline"
    assert scene.visual["rolls"]
    assert draw_physical_scene(scene.visual, 0).tobytes() != draw_physical_scene(scene.visual, 1).tobytes()


def test_visual_action_holds_until_the_narrated_action_sentence():
    scene = LessonScene("Motion", "Apple देखो। Apple नीचे जाती है।", "", {"action_sentence": 1})
    assert scene.visual_progress(.30) == 0
    assert 0 < scene.visual_progress(.70) < 1
    assert scene.visual_progress(1) == 1


def test_narration_and_visual_use_the_same_ramp_action():
    source = "An apple rolls down a ramp."
    narration = narrate_incline(source)
    assert "लुढ़कते हुए नीचे" in narration
    scene = LessonScene.plan("Motion on a ramp", narration, source)
    assert scene.action_parts() == ("Ramp को देखो।", "Apple उस पर लुढ़कते हुए नीचे जाता है।")
    assert scene.visual_progress(.55, action_start=.60) == 0
    assert scene.visual_progress(.80, action_start=.60) == approx(.5)


def test_late_chapter_sections_reach_the_renderer():
    headings = [f"Lesson section {i}" for i in range(1, 11)]
    source = "\n".join(f"{title}\nThis is the fact for section {i}." for i, title in enumerate(headings, 1))
    scenes = _parse_scene_details(english_lesson_script(source))
    assert [scene["label"] for scene in scenes] == headings
    assert scenes[-1]["text"] == "This is the fact for section 10."


def test_each_stage_reveals_its_own_photo():
    plan = {"labels": ["Seed", "Seedling"], "shapes": ["object", "plant"]}
    stages = {
        0: LessonPhoto(Image.new("RGB", (180, 115), "orange"), "Seed credit"),
        1: LessonPhoto(Image.new("RGB", (180, 115), "green"), "Seedling credit"),
    }
    assert draw_photo_stages(plan, stages, .1).getpixel((454, 160)) == (25, 53, 78)
    assert draw_photo_stages(plan, stages, .9).getpixel((454, 160)) == (0, 128, 0)


def test_preamble_single_word_heading_and_short_question_are_preserved():
    sections, question = lesson_sections(
        "Water can change state.\nEvaporation\nWater can become vapour.\nQuick check\nWhere does the vapour go?"
    )
    assert sections == [("Introduction", "Water can change state."), ("Evaporation", "Water can become vapour.")]
    assert question == "Where does the vapour go?"


def test_long_section_keeps_follow_on_facts_instead_of_truncating_them():
    sections, _ = lesson_sections(
        "Setup\nThe ramp has a fixed base.\nMotion\n"
        "The load starts at the top. It moves down. It reaches the end. It stops on the mat."
    )
    assert sections[-1] == ("Motion - Part 2", "It stops on the mat.")
