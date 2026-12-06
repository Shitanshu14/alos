"""Draw teaching overlays aligned to a verified kite photograph."""
from PIL import Image, ImageDraw, ImageFont

from .action_label import draw_action_label
from .lesson_photos import _commons_photo
from .photosynthesis_animation import _flow

KITE_LABELS = ("Wind", "Lift", "String", "Tail")


def load_kite_photo():
    try:
        return _commons_photo("File:Colorful Kite Clouds Oxwich (Unsplash).jpg", exact=True)
    except (OSError, ValueError, KeyError, TypeError):
        return None


def draw_kite_scene(photo, label, progress):
    if photo:
        # Crop around the actual kite and tails in this specific photograph.
        w, h = photo.image.size
        frame = photo.image.crop((int(w*.38), int(h*.44), int(w*.668), int(h*.55))).resize((640, 360))
    else:
        frame = Image.new("RGB", (640, 360), "#294769")
        draw = ImageDraw.Draw(frame)
        draw.polygon([(430, 109), (484, 155), (442, 194), (409, 153)], fill="#db5d43")
        draw.line([(435, 187), (331, 201), (192, 190), (97, 220)], fill="#f8d591", width=4)
    draw = ImageDraw.Draw(frame)
    draw.rectangle((0, 0, 640, 40), fill="#102034")
    draw.text((15, 8), label, font=ImageFont.load_default(size=21), fill="white")
    if label == "Wind":
        _flow(draw, (70, 110), (465, 156), progress, "#ffe28a")
        draw_action_label(draw, "Wind pushes the kite", (465, 159), (218, 52))
    elif label == "Lift":
        _flow(draw, (494, 226), (494, 93), progress, "#ffe28a")
        draw_action_label(draw, "Lift pushes up", (494, 115), (365, 52))
    elif label == "String":
        # The fine tether is not legible in the source. Show its direction as a diagram overlay.
        draw.line((448, 167, 540, 305), fill="#182438", width=7)
        draw.line((448, 167, 540, 305), fill="#fff5cf", width=3)
        draw_action_label(draw, "String holds the kite", (509, 260), (300, 283))
    else:
        _flow(draw, (409, 179), (127, 188), progress, "#ffe28a")
        draw_action_label(draw, "Tail follows behind", (194, 184), (70, 220))
    if photo:
        draw.rectangle((0, 336, 640, 360), fill="#102034")
        draw.text((12, 342), photo.credit + " | Cropped with teaching overlays",
                  font=ImageFont.load_default(size=12), fill="white")
    return frame
