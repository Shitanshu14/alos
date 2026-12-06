"""Animate a cropped photograph of a bar magnet to show pole interactions."""
from PIL import Image, ImageDraw, ImageFont

from .lesson_photos import _commons_photo



def load_magnet_photo():
    try:
        return _commons_photo("File:Feeling magnetic repulsion.JPG", exact=True)
    except (OSError, ValueError, KeyError, TypeError):
        return None


def magnet_sprite(photo):
    image = photo.image.convert("RGBA")
    # These points trace the lower bar in this specific source photo.
    outline = [(140, 261), (498, 294), (487, 359), (139, 324), (135, 307)]
    mask = Image.new("L", image.size)
    ImageDraw.Draw(mask).polygon(
        [(x * image.width / 720, y * image.height / 482) for x, y in outline], fill=255
    )
    image.putalpha(mask)
    return image.crop(mask.getbbox()).resize((196, 54), Image.Resampling.LANCZOS)


def draw_magnets(photo, sprite, label, progress):
    frame = Image.new("RGB", (640, 360), "#12253b")
    draw = ImageDraw.Draw(frame)
    bold = ImageFont.load_default(size=25)
    regular = ImageFont.load_default(size=17)
    draw.text((24, 22), label, font=bold, fill="white")
    actual = label
    if label == "Magnet recap":
        actual = "Opposite poles attract" if progress < .5 else "Same poles repel"
        progress = (progress * 2) % 1
    if actual == "Magnet poles":
        frame.paste(sprite, (222, 147), sprite)
        draw.text((256, 213), "N - North", font=regular, fill="white", anchor="mt")
        draw.text((385, 213), "S - South", font=regular, fill="white", anchor="mt")
        message = "A magnet has two ends called poles"
    else:
        repel = actual == "Same poles repel"
        moving = min(1, max(0, (progress - .14) / .66))
        eased = moving * moving * (3 - 2 * moving)
        gap = 26 + 166 * (eased if repel else 1 - eased)
        left = round(320 - gap / 2 - sprite.width)
        right = round(320 + gap / 2)
        # Red ends are labeled N for this visual demonstration.
        left_sprite = sprite.transpose(Image.Transpose.FLIP_LEFT_RIGHT) if repel else sprite
        frame.paste(left_sprite, (left, 144), left_sprite)
        frame.paste(sprite, (right, 144), sprite)
        draw.text((left + sprite.width - 20, 124), "N" if repel else "S", font=bold, fill="#fff1a3", anchor="mm")
        draw.text((right + 20, 124), "N", font=bold, fill="#fff1a3", anchor="mm")
        message = "Same poles push apart" if repel else "Opposite poles pull together"
    draw.rounded_rectangle((104, 268, 536, 307), radius=10, fill="#22465e")
    draw.text((320, 287), message, font=regular, fill="white", anchor="mm")
    draw.text((16, 339), photo.credit + " | Photo cropped and duplicated", font=ImageFont.load_default(size=13), fill="#d5e4f2")
    return frame
