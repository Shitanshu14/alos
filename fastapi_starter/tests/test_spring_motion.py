import json
from io import BytesIO

from PIL import Image

from app.services import lesson_photos
from app.services.spring_motion import spring_endpoint
from app.services.visual_scene import _grounded_stage_query, draw_diagram, plan_visual


def test_spring_keeps_top_fixed_and_lower_end_follows_the_load():
    source = "The weight pulls down, and the spring stretches while its top stays fixed."
    plan = plan_visual("Weight on spring", source=source)
    assert plan["layout"] == "spring"
    start = draw_diagram(plan, 0)
    end = draw_diagram(plan, 1)
    assert start.getpixel((319, 100)) == end.getpixel((319, 100))
    assert spring_endpoint(plan["state"], 1) > spring_endpoint(plan["state"], 0)
    assert spring_endpoint("release", 1) == spring_endpoint("setup", 0)


def test_unrelated_photo_title_is_rejected_before_image_download(monkeypatch):
    def commons(url):
        assert "api.php" in url, "Unrelated photo must not be downloaded"
        response = {"query": {"pages": [{
            "title": "File:Down For The Moment.jpg",
            "imageinfo": [{"mime": "image/jpeg", "extmetadata": {
                "ImageDescription": {"value": "A picture from spring training with a metal coil mentioned."}
            }}],
        }]}}
        return json.dumps(response).encode()

    monkeypatch.setattr(lesson_photos, "_request", commons)
    assert lesson_photos.find_scene_photo("spring coil", strict_title=True) is None
    assert lesson_photos.find_scene_photo("spring coil") is None
    assert lesson_photos.find_scene_photo("spring isolated", isolated=True) is None
    assert _grounded_stage_query("spring training", {"spring", "weight", "fixed"}) == ""
    assert _grounded_stage_query("spring coil", {"spring", "coil", "weight"}) == "spring coil"


def test_matching_photo_is_kept_after_unrelated_search_result(monkeypatch):
    data = BytesIO()
    Image.new("RGB", (320, 240), "#d7e5ec").save(data, format="JPEG")
    example_url = "https://upload.wikimedia.org/example.jpg"
    pages = [{"title": title, "index": index, "imageinfo": [{
        "mime": "image/jpeg",
        "extmetadata": {"License": {"value": "cc0"}, "ImageDescription": {"value": "spring coil"}},
        "descriptionurl": f"https://commons.wikimedia.org/wiki/{title.replace(' ', '_')}",
        "url": example_url,
    }]} for index, title in enumerate(("File:Spring training.jpg", "File:Metal spring coil.jpg"))]
    monkeypatch.setattr(lesson_photos, "_request", lambda url: (
        json.dumps({"query": {"pages": pages}}).encode() if "api.php" in url else data.getvalue()
    ))
    photo = lesson_photos.find_scene_photo("spring coil")
    assert photo.source.endswith("Metal_spring_coil.jpg")
