import pytest
from PIL import Image, ImageDraw

from app.services import scene_facts
from app.services.lesson_photos import LessonPhoto, isolate_photo_subject
from app.services.lesson_scene import LessonScene
from app.services.motion_graph import MotionObject, object_transforms
from app.services.scene_facts import compile_motion_facts


@pytest.mark.parametrize(("source", "direction"), [
    ("A cart carries an apple to the right.", 1),
    ("A sled carries a parcel to the left.", -1),
])
def test_load_stays_attached_to_different_carriers(source, direction):
    scene = LessonScene.plan("Transport", "Transport को देखो। चीज़ साथ जाती है।", source)
    assert scene.visual["layout"] == "motion_graph"
    start = object_transforms(scene.visual["objects"], 0)
    end = object_transforms(scene.visual["objects"], 1)
    assert direction * (end[0][0] - start[0][0]) > 0
    assert end[0][0] - start[0][0] == end[1][0] - start[1][0]
    assert start[1][1] - start[0][1] == end[1][1] - end[0][1]


def test_attachment_follows_a_rotating_parent():
    fixed_center = (200, 170)
    fingertip = (260, 170)
    objects = (
        MotionObject("Arm", "rotate", fixed_center, fixed_center, "bar", turn=90),
        MotionObject("Tool", "attach", fingertip, fingertip, "block", parent=0),
    )
    poses = object_transforms(objects, 1)
    assert poses[0][:2] == fixed_center
    assert poses[1] == pytest.approx((200, 230, 90))


def test_source_describes_rotation_and_attached_tool():
    source = "A robotic arm turns clockwise at its base. A gripper attached to the robotic arm moves with it."
    scene = LessonScene.plan("Turning arm", "इस arm को देखो।", source)
    poses = object_transforms(scene.visual["objects"], 1)
    assert poses == pytest.approx([(320, 205, 90), (420, 205, 90)])


def test_attached_tool_traces_a_circle_when_source_says_so():
    source = "A long arm rotates about its fixed axle. A pen fixed to the end traces a circle as the arm turns."
    scene = LessonScene.plan("Drawing a circle", "Pen घूमता है।", source)
    arm, pen = scene.visual["objects"]
    assert arm.turn == 360 and pen.trace
    assert object_transforms((arm, pen), 1)[1][:2] == pytest.approx((320, 105))


def test_sliding_part_moves_relative_to_a_moving_frame():
    objects = (
        MotionObject("Housing", "translate", (120, 200), (240, 200), "bar"),
        MotionObject("Slider", "slide", (150, 200), (190, 200), "block", parent=0),
    )
    assert object_transforms(objects, 1) == [(240, 200, 0), (310, 200, 0)]


def test_fact_compiler_resolves_objects_in_dependency_order():
    source = "The dial turns clockwise. A marker fastened to the dial follows it."
    objects = compile_motion_facts(source, [
        {"object": "marker", "action": "attach", "relative_to": "dial", "direction": "unspecified",
         "source_phrase": "A marker fastened to the dial follows it."},
        {"object": "dial", "action": "rotate", "relative_to": "", "direction": "clockwise",
         "source_phrase": "The dial turns clockwise."},
    ])
    assert [node.label for node in objects] == ["dial", "marker"]
    assert objects[1].parent == 0
    assert object_transforms(objects, 1)[1] == pytest.approx((287, 185, 90))


def test_fact_compiler_rejects_unstated_direction():
    with pytest.raises(ValueError, match="direction is absent"):
        compile_motion_facts("The dial turns clockwise, with a marker fastened to the dial.", [
            {"object": "dial", "action": "rotate", "relative_to": "", "direction": "counterclockwise",
             "source_phrase": "The dial turns clockwise"},
            {"object": "marker", "action": "attach", "relative_to": "dial", "direction": "unspecified",
             "source_phrase": "a marker fastened to the dial"},
        ])


def test_compiled_connection_can_drive_both_narration_and_animation(monkeypatch):
    source = "The dial turns clockwise. A marker fastened to the dial follows it."
    objects = (
        MotionObject("dial", "rotate", (220, 185), (220, 185), "round", turn=90),
        MotionObject("marker", "attach", (220, 118), (220, 118), "block", parent=0),
    )
    monkeypatch.setattr(scene_facts, "_try_scene_facts", lambda _: (objects, tuple(source.split(". "))))
    assert scene_facts.plan_from_scene_facts(source) == objects
    assert scene_facts.narrate_from_scene_facts(source) == (
        "Dial clockwise घूमता है। Marker उससे जुड़ा है और उसके साथ घूमता है।"
    )
    assert scene_facts.narrate_from_scene_facts(source + " The marker makes a noise.") is None


def test_explicit_rotation_and_attachment_use_the_same_facts_without_model(monkeypatch):
    def no_model(*args, **kwargs):
        raise AssertionError("An explicit connection should be compiled locally")

    monkeypatch.setattr(scene_facts, "urlopen", no_model)
    source = "The drum rotates counterclockwise. A tab attached to the drum turns with it."
    objects = scene_facts.plan_from_scene_facts(source)
    assert objects[1].parent == 0 and objects[0].turn == -90
    assert "Drum counterclockwise घूमता है।" in scene_facts.narrate_from_scene_facts(source)


def test_moving_photo_preserves_an_existing_transparent_background():
    photo = Image.new("RGBA", (240, 180))
    ImageDraw.Draw(photo).ellipse((70, 30, 170, 130), fill="red")
    subject = isolate_photo_subject(LessonPhoto(photo, "Photo credit"))
    assert subject.mode == "RGBA"
    assert subject.getpixel((0, 0))[3] == 0
    assert subject.getpixel((subject.width // 2, subject.height // 2)) == (255, 0, 0, 255)
