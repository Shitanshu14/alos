"""Motion overlays aligned to two inspected Commons photographs."""
from urllib.error import URLError

from PIL import Image, ImageDraw, ImageFont, ImageOps

from .action_label import draw_action_label
from .lesson_photos import _commons_photo
from .photosynthesis_animation import _flow

_LEAF = "File:Leaf 1 web.jpg"
_PLANT = "File:Pinto Bean Plant.jpg"
_SUN = "File:The Sun by the Atmospheric Imaging Assembly of NASA's Solar Dynamics Observatory - 20100819.jpg"
_ROOTS = "File:Dipping roots of seedlings to be planted on the Tahoe NF (3820687747).jpg"


def load_plant_photos():
    photos = {}
    for key, title in (("leaf", _LEAF), ("roots", _ROOTS), ("plant", _PLANT), ("sun", _SUN)):
        try:
            image = _commons_photo(title, exact=True)
            if image:
                photos[key] = image
        except (OSError, URLError, ValueError, KeyError, TypeError):
            continue
    return photos


def plant_photo_scene(label, photos):
    if label == "Water":
        key = "roots"
    elif label in ("Photosynthesis", "Sunlight", "Quick recap"):
        key = "plant"
    else:
        key = "leaf"
    return photos.get(key)


def draw_plant_photo(label, photo, progress, *, sun=None):
    frame = Image.new("RGB", (640, 360), "#101f31")
    contained = ImageOps.contain(photo.image, (640, 300))
    x0 = 355 if label in ("Sunlight", "Quick recap") and sun else (640 - contained.width) // 2
    y0 = 34 + (300 - contained.height) // 2
    frame.paste(contained, (x0, y0))
    draw = ImageDraw.Draw(frame)
    draw.text((14, 5), label, font=ImageFont.load_default(size=21), fill="white")

    def point(x, y):
        return x0 + x * contained.width, y0 + y * contained.height

    if label in ("Photosynthesis", "Sunlight", "Quick recap", "Water in stem"):
        draw_action_label(draw, "Leaves", point(.73,.32), (x0 + contained.width + 14, 94))
        draw_action_label(draw, "Stem", point(.53,.52), (x0 - 109, 213))
        if label in ("Sunlight", "Quick recap"):
            if sun:
                sun_image = ImageOps.contain(sun.image, (152, 140))
                frame.paste(sun_image, (24, 65))
                draw.text((25, 48), "Sun", font=ImageFont.load_default(size=16), fill="white")
                _flow(draw, (168, 110), point(.28,.28), progress, "#ffe07c")
            else:
                _flow(draw, (70, 73), point(.28,.28), progress, "#ffe07c")
            draw_action_label(draw, "Light reaches leaves", point(.28,.28), (175, 70))
        if label == "Water in stem":
            _flow(draw, point(.535,.63), point(.526,.36), progress, "#62d6ff")
            draw_action_label(draw, "Water moves up the stem", point(.53,.50), (35, 133))
    elif label == "Water":
        _flow(draw, point(.45,.63), point(.42,.38), progress, "#62d6ff")
        draw_action_label(draw, "Water enters roots", point(.44,.46), (395, 166))
    elif label == "Water in leaf":
        _flow(draw, point(.08,.66), point(.83,.57), progress, "#62d6ff")
        draw_action_label(draw, "Water reaches the leaf", point(.57,.59), (30, 100))
    elif label == "Air":
        _flow(draw, point(.91,.12), point(.68,.37), progress, "#81f6ca")
        draw_action_label(draw, "Carbon dioxide goes in", point(.68,.37), (397, 68))
    elif label == "Making glucose":
        _flow(draw, point(.68,.44), point(.93,.16), progress, "#a9e6ff")
        draw_action_label(draw, "Oxygen goes out", point(.82,.27), (399, 67))
        draw_action_label(draw, "Leaf makes plant food", point(.46,.55), (27, 244))
    else:
        _flow(draw, point(.08,.66), point(.83,.57), progress, "#7be5ff")
        draw_action_label(draw, "Leaf makes plant food", point(.57,.48), (26, 92))

    draw.rectangle((0, 334, 640, 360), fill="#101f31")
    credit = photo.credit if not sun else f"{photo.credit} | Sun: {sun.credit}"
    draw.text((12, 340), credit[:85], font=ImageFont.load_default(size=13), fill="#e4edf8")
    return frame
