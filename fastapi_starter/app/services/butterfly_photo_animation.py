"""Keep the butterfly lesson focused on visible parts of each real photo."""
import math

from PIL import Image, ImageDraw, ImageFont, ImageOps

from .action_label import draw_action_label

_STAGES = {
    "Butterfly egg": ("Egg", (0.37, 0.32), "Tiny egg on the leaf", "The butterfly lays an egg on a leaf."),
    "Caterpillar": ("Caterpillar", (0.59, 0.67), "Striped caterpillar", "It hatches, eats leaves and grows."),
    "Chrysalis": ("Chrysalis", (0.31, 0.54), "Chrysalis hangs under the leaf", "The caterpillar changes inside."),
    "Adult butterfly": ("Butterfly", (0.64, 0.41), "Adult butterfly wings", "Once the wings become firm, it can fly."),
}


def draw_butterfly_stage(photo, label, progress):
    name, (x, y), callout, explanation = _STAGES[label]
    frame = Image.new("RGB", (640, 360), "#101f31")
    image = ImageOps.contain(photo.image, (610, 257))
    left = (640 - image.width) // 2
    top = 32 + (257 - image.height) // 2
    frame.paste(image, (left, top))
    draw = ImageDraw.Draw(frame)
    font = ImageFont.load_default(size=14)
    tx, ty = left + image.width * x, top + image.height * y
    ring = 9 + 3 * math.sin(progress * math.tau * 2)
    draw.ellipse((tx-ring, ty-ring, tx+ring, ty+ring), outline="#ffe28a", width=3)
    draw_action_label(draw, callout, (tx, ty), (tx+32, ty-47))
    if label == "Butterfly egg":
        px, py = round(x * photo.image.width), round(y * photo.image.height)
        radius = max(12, round(min(photo.image.size) * .055))
        crop = photo.image.crop((px-radius, py-radius, px+radius, py+radius))
        zoom = crop.resize((84,84), Image.Resampling.LANCZOS)
        frame.paste(zoom,(24,114))
        draw.rectangle((23,113,109,199),outline="#ffe28a",width=2)
        draw.text((25,202),"Close-up",font=font,fill="#fff5cf")
    draw.text((15, 6), name, font=ImageFont.load_default(size=19), fill="white")
    draw.text((320, 298), explanation, font=font, anchor="mm", fill="#e4edf8")
    for i, (_, stage) in enumerate(_STAGES.items()):
        left = 13 + i * 157
        active = stage[0] == name
        draw.rounded_rectangle((left, 310, left+145, 334), radius=6,
                               fill="#ffe28a" if active else "#263e55")
        draw.text((left+72, 322), f"{i+1}. {stage[0]}", font=font, anchor="mm",
                  fill="#162638" if active else "#e4edf8")
    draw.text((12, 343), photo.credit[:95], font=ImageFont.load_default(size=11), fill="#c6d7e8")
    return frame
