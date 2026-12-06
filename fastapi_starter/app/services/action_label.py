"""Readable labels that point to an action in the video frame."""
from PIL import ImageFont


def draw_action_label(draw, text: str, target: tuple[float, float], position: tuple[float, float]) -> None:
    font = ImageFont.load_default(size=17)
    width = draw.textlength(text, font=font) + 24
    x = min(max(position[0], 10), 630 - width)
    y = min(max(position[1], 54), 315)
    draw.line((x + width / 2, y + 15, *target), fill="#ffe28a", width=2)
    draw.rounded_rectangle((x, y, x + width, y + 30), radius=8, fill="#142439",
                           outline="#ffe28a", width=2)
    draw.text((x + 12, y + 15), text, font=font, anchor="lm", fill="#fff5cf")
