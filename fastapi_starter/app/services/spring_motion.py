"""Show a hanging spring changing length while its upper endpoint is fixed."""

import math
import re

from PIL import Image, ImageDraw, ImageFont

from .action_label import draw_action_label


def spring_state(source: str) -> str | None:
    text = " ".join(source.lower().split())
    if not re.search(r"\bspring\b", text):
        return None
    if re.search(r"weight (?:off|is removed)|remove (?:the )?weight", text) and re.search(
        r"moves up|original length|shorten", text
    ):
        return "release"
    if re.search(r"\b(?:spring stretches|stretches the spring|spring extends)\b", text) and re.search(
        r"\bweight\b", text
    ) and re.search(r"\b(?:top stays fixed|top is fixed|fixed at the top|upper end stays fixed)\b", text):
        return "load"
    if re.search(r"\b(?:top of the spring|upper end of the spring|spring.s top)\b", text) and re.search(
        r"\bfixed to a stand\b", text
    ):
        return "setup"
    return None


def narrate_spring_fact(source: str) -> str | None:
    """Keep the demonstrated actions and their matching spoken cues together."""
    text = " ".join(source.lower().split())
    return {
        "the top of the spring is fixed to a stand. the lower end can move.":
            "Spring का ऊपर वाला सिरा stand से जुड़ा है और अपनी जगह पर रहता है। नीचे वाला सिरा हिल सकता है।",
        "hang a small weight from the lower end. the weight pulls down, and the spring stretches while its top stays fixed.":
            "नीचे वाले सिरे पर एक छोटा weight लटकाओ। Weight नीचे खींचता है, तो spring लंबी हो जाती है। ऊपर वाला सिरा वहीं रहता है।",
        "take the weight off. the lower end moves up and the spring returns to its original length.":
            "अब weight हटाओ। नीचे वाला सिरा ऊपर जाता है और spring फिर उतनी ही लंबी हो जाती है जितनी पहले थी।",
        "which end of the spring moves when the weight is removed?":
            "जब weight हटाते हैं, तो spring का कौन सा सिरा हिलता है?",
    }.get(text)


def spring_endpoint(state: str, progress: float) -> float:
    t = max(0, min(1, progress))
    t = t*t*(3 - 2*t)
    if state == "load":
        return 194 + 68*t
    if state == "release":
        return 262 - 68*t
    return 194


def draw_spring_scene(state: str, progress: float) -> Image.Image:
    image = Image.new("RGB", (640, 360), "#10243a")
    draw = ImageDraw.Draw(image)
    x, top = 319, 100
    bottom = spring_endpoint(state, progress)
    title = {"setup": "Spring and stand", "load": "Weight stretches the spring",
             "release": "Spring returns to its original length"}[state]
    draw.text((24, 18), title, fill="#eff8ff", font=ImageFont.load_default(size=22))
    draw.line((218, 323, 218, 83, 319, 83, 319, top), fill="#9cafbd", width=10)
    draw.line((185, 324, 252, 324), fill="#9cafbd", width=8)
    points = [(x, top), *(
        (x+24*math.sin(step * math.tau / 13), top + 8 + (bottom-top-16)*step/104)
        for step in range(105)
    ), (x, bottom)]
    draw.line(points, fill="#56788f", width=7)
    draw.line(points, fill="#d7edf8", width=3)
    draw.ellipse((x-5, top-5, x+5, top+5), fill="#ffe196")
    draw_action_label(draw, "Fixed top", (x, top), (391, 70))
    if state == "load":
        draw.line((x, bottom, x, bottom+13), fill="#ffe196", width=4)
        draw.rounded_rectangle((x-29, bottom+13, x+29, bottom+50), radius=6, fill="#e3a451")
        draw_action_label(draw, "Weight pulls down", (x+24, bottom+28), (399, min(294, bottom+18)))
    else:
        draw_action_label(draw, "Lower end moves up" if state == "release" else "Free lower end",
                          (x, bottom), (392, min(285, bottom+12)))
    return image
