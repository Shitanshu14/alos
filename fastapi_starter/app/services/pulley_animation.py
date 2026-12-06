"""A fixed pulley demonstration with one continuous rope."""

import math
import re

from PIL import Image, ImageDraw, ImageFont

from .action_label import draw_action_label


PULLEY_LABELS = ("Wheel and rope", "Bucket goes up", "Pull down, lift up")
_ENGLISH = (
    "Look at the wheel. The rope sits in the groove around its edge. When the rope moves, the wheel turns.",
    "One end of the rope is tied to the bucket. Pull the other end down. Watch the bucket go up.",
    "The wheel stays in the same place while it turns. The pulley changes the direction of your pull. You pull down and the bucket goes up.",
    "Which way does the bucket move when you pull the rope down?",
)
_HINGLISH = (
    "Wheel के किनारे पर एक खाँचा है। Rope उसी खाँचे में रहती है। जब rope चलती है, तो wheel घूमता है।",
    "Rope का एक सिरा bucket से बँधा है। दूसरा सिरा नीचे खींचो। देखो, bucket ऊपर जाती है।",
    "Wheel घूमता है, पर उसकी जगह नहीं बदलती। Pulley खींचने की direction बदल देती है। तुम नीचे खींचते हो और bucket ऊपर जाती है।",
    "अब बताओ। Rope को नीचे खींचोगे तो bucket किस तरफ जाएगी?",
)


def pulley_lesson_script(source: str, language: str) -> str | None:
    source = " ".join(source.lower().split())
    if not all(re.search(pattern, source) for pattern in (
        r"\bpulley\b", r"\bgroove\b", r"\bwheel turns\b", r"rope.{0,45}tied to a bucket",
        r"pull the other end down and the bucket moves up", r"\bstays fixed\b",
        r"changes the direction of your pull",
    )):
        return None
    narration = _HINGLISH if language == "hinglish" else _ENGLISH
    return "\n".join(f"Scene {index} ({label}): {text}" for index, (label, text) in enumerate(
        zip((*PULLEY_LABELS, "Quick check"), narration), 1
    ))


def draw_pulley_scene(label: str, progress: float) -> Image.Image:
    image = Image.new("RGB", (640, 360), "#10243a")
    draw = ImageDraw.Draw(image)
    draw.text((22, 16), label, fill="#e9f6ff", font=ImageFont.load_default(size=22))

    x, y, radius = 320, 143, 50
    movement = round(71 * max(0, min(1, (progress - .10) / .78)))
    bucket_y, rope_end_y = 259 - movement, 200 + movement
    left, right = x - radius, x + radius
    draw.line((x, 68, x, y), fill="#7193ac", width=10)
    draw.line((x - 65, 70, x + 65, 70), fill="#aec4d1", width=7)
    draw.ellipse((left, y - radius, right, y + radius), fill="#193e56", outline="#7fb5d0", width=5)
    for spoke in range(6):
        angle = spoke * math.tau / 6 + movement / radius
        draw.line((x, y, x + 42*math.cos(angle), y + 42*math.sin(angle)), fill="#6fa4c0", width=4)
    draw.ellipse((x-7, y-7, x+7, y+7), fill="#d9ebf3")
    rope_color = "#ffd085"
    draw.arc((left, y - radius, right, y + radius), 180, 360, fill=rope_color, width=5)
    draw.line((left, y, left, bucket_y - 15), fill=rope_color, width=5)
    draw.line((right, y, right, rope_end_y), fill=rope_color, width=5)
    draw.arc((left - 19, bucket_y - 16, left + 19, bucket_y + 15), 180, 360, fill="#88d2ef", width=4)
    draw.polygon(((left - 31, bucket_y), (left + 31, bucket_y),
                  (left + 23, bucket_y + 39), (left - 23, bucket_y + 39)), fill="#65c5e5")

    if label == PULLEY_LABELS[0]:
        draw_action_label(draw, "Rope sits in the groove", (x + 27, y - 42), (405, 86))
        draw_action_label(draw, "Wheel turns", (x, y), (69, 112))
    else:
        draw_action_label(draw, "Bucket goes up", (left, bucket_y + 18), (44, bucket_y + 30))
        draw_action_label(draw, "Pull rope down", (right, rope_end_y), (423, rope_end_y - 14))
        if label == PULLEY_LABELS[2]:
            draw_action_label(draw, "Axle stays fixed", (x, y), (411, 78))
    return image
