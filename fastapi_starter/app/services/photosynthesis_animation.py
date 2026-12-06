"""An annotated plant diagram for photosynthesis lesson scenes."""
import math

from PIL import Image, ImageDraw, ImageFont

from .action_label import draw_action_label


def _flow(draw, start, end, progress, color):
    x, y = end
    angle = math.atan2(y - start[1], x - start[0])
    draw.line((start, end), fill=color, width=3)
    draw.polygon([(x, y), *[
        (x - 11 * math.cos(angle + offset), y - 11 * math.sin(angle + offset))
        for offset in (-0.5, 0.5)
    ]], fill=color)
    for offset in (0, 0.33, 0.66):
        t = (progress * 2 + offset) % 1
        px, py = (a + (b - a) * t for a, b in zip(start, end))
        draw.ellipse((px - 4, py - 4, px + 4, py + 4), fill="white")


def draw_photosynthesis(label: str, progress: float) -> Image.Image:
    frame = Image.new("RGB", (640, 360), "#142c41")
    draw = ImageDraw.Draw(frame)
    draw.rectangle((0, 0, 640, 46), fill="#101f31")
    draw.text((19, 11), label, font=ImageFont.load_default(size=23), fill="white")
    draw.rectangle((0, 274, 640, 360), fill="#5b4438")
    draw.line((314, 282, 314, 142), fill="#76bd58", width=13)
    for root in ((250, 339), (289, 347), (345, 343), (389, 332)):
        draw.line(((314, 277), root), fill="#e7b478", width=4)
    draw.ellipse((205, 121, 313, 172), fill="#56ad64")
    draw.ellipse((312, 137, 414, 188), fill="#65c774")
    draw.line((219, 145, 306, 156), fill="#b4e782", width=2)
    draw.line((321, 167, 401, 154), fill="#b4e782", width=2)
    draw.ellipse((73, 62, 130, 119), fill="#ffdd72")

    if label in ("Sunlight", "Quick recap"):
        _flow(draw, (132, 108), (237, 131), progress, "#f6c754")
        draw_action_label(draw, "Light reaches the leaf", (179, 119), (145, 64))
    if label in ("Water", "Quick recap"):
        _flow(draw, (313, 304), (313, 180), progress, "#79ddff")
        draw_action_label(draw, "Water goes up", (312, 249), (104, 225))
    if label in ("Air", "Quick recap"):
        _flow(draw, (516, 118), (408, 147), progress, "#7fd8ba")
        draw_action_label(draw, "Gas from air goes in", (494, 124), (427, 70))
    if label == "Photosynthesis":
        draw_action_label(draw, "Leaf makes food", (279, 147), (102, 180))
    elif label == "Chlorophyll":
        _flow(draw, (132, 108), (249, 143), progress, "#f6c754")
        draw_action_label(draw, "Sunlight", (161, 116), (150, 65))
        draw_action_label(draw, "Chlorophyll in leaves", (271, 148), (237, 217))
    if label in ("Making glucose", "Quick recap"):
        _flow(draw, (414, 174), (530, 196), progress, "#c5ebff")
        draw_action_label(draw, "Oxygen out", (488, 187), (463, 216))
        draw_action_label(draw, "Food for the plant", (341, 171), (369, 270))
    detail_font = ImageFont.load_default(size=15)
    if label == "Water":
        draw.text((22, 314), "Roots take in water", font=detail_font, fill="#fff1da")
        _flow(draw, (176, 330), (259, 335), progress, "#79ddff")
        draw_action_label(draw, "Stem carries water", (314, 210), (365, 218))
    elif label == "Chlorophyll":
        draw.line((386, 157, 445, 139), fill="#b4e782", width=2)
        draw.rounded_rectangle((445, 59, 620, 207), radius=13, fill="#213c4d", outline="#b4e782", width=2)
        draw.text((459, 71), "Inside the leaf", font=detail_font, fill="white")
        for row in range(2):
            for column in range(3):
                x, y = 469 + 48 * column, 100 + 36 * row
                draw.ellipse((x, y, x + 30, y + 22), fill="#68c56c", outline="#b4e782")
        draw.text((459, 173), "Green chlorophyll", font=detail_font, fill="#dcf7c9")
        draw.text((459, 190), "captures light energy", font=detail_font, fill="#dcf7c9")
    elif label == "Making glucose":
        draw.rounded_rectangle((20, 52, 619, 105), radius=9, fill="#213c4d")
        draw.text((320, 76), "Light + water + gas from air help the leaf make food",
                  anchor="mm", font=detail_font, fill="#fff5cf")
    elif label == "Quick recap":
        draw.rounded_rectangle((19, 311, 620, 346), radius=9, fill="#213c4d")
        draw.text((320, 329), "Light + water + gas from air  >  food for the plant",
                  anchor="mm", font=detail_font, fill="#fff5cf")
    return frame
