"""Teaching scenes for the ruler experiment and longitudinal sound waves."""

import math
import re

from PIL import Image, ImageDraw, ImageFont

from .action_label import draw_action_label


SOUND_LABELS = ("Ruler vibrates", "Sound through air", "Eardrum vibrates")
_ENGLISH = (
    "Hold one end of a ruler flat on a desk. Gently flick the end sticking out. See it bend up and down? That vibration makes the sound.",
    "The ruler makes nearby air vibrate. Each bit of air moves back and forth. The vibration travels onward through the air.",
    "When the vibration reaches your ear, your eardrum vibrates too. Your brain helps you recognize the sound.",
    "What happens to the sound when the ruler stops vibrating?",
)
_HINGLISH = (
    "Ruler का एक सिरा desk पर पकड़ो। बाहर वाले सिरे को हल्का सा flick करो। देखो, ruler ऊपर नीचे हिलता है। इसी vibration से sound बनती है।",
    "Ruler पास की हवा को हिलाता है। हवा के छोटे हिस्से आगे पीछे हिलते हैं। ये vibration हवा से आगे जाती है।",
    "जब vibration कान तक आती है, तो eardrum भी हिलता है। आपका brain उस sound को पहचानने में मदद करता है।",
    "सोचो, जब ruler हिलना बंद करेगा, तो sound का क्या होगा?",
)


def sound_lesson_script(source: str, language: str) -> str | None:
    if not all(re.search(pattern, source, re.I) for pattern in (
        r"\bruler\b", r"\bflick\b", r"\bair\b", r"\bvibrat\w*\b",
        r"\beardrum\b", r"\bbrain\b", r"up and down",
    )):
        return None
    narration = _HINGLISH if language == "hinglish" else _ENGLISH
    return "\n".join(f"Scene {i} ({label}): {line}" for i, (label, line) in enumerate(
        zip((*SOUND_LABELS, "Quick check"), narration), 1
    ))


def _air_particles(draw, progress, *, left=45, right=585, rows=5):
    """Draw particles oscillating locally as a compression travels right."""
    wavefront = left + (right - left + 120) * progress
    for x in range(left, right, 17):
        distance = wavefront - x
        passing = 0 <= distance <= 115
        displacement = 7 * math.sin(distance * math.tau / 53) if passing else 0
        for row in range(rows):
            y = 140 + row * 23
            center = x + displacement
            color = "#ffd478" if passing else "#7aabc6"
            draw.ellipse((center - 4, y - 4, center + 4, y + 4), fill=color)
    return min(right, wavefront)


def draw_sound_scene(label: str, progress: float) -> Image.Image:
    image = Image.new("RGB", (640, 360), "#10243a")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=22)
    draw.text((29, 21), label, fill="#eef7ff", font=font)
    if label == SOUND_LABELS[0]:
        draw.rectangle((43, 195, 302, 265), fill="#775846")
        draw.rectangle((52, 265, 76, 334), fill="#583e34")
        draw.line((302, 185, 550, 185), fill="#527499", width=2)
        bend = 65 * math.sin(progress * math.tau * 4) * (1 - 0.47 * progress)
        points = [(100, 185), (300, 185)] + [
            (300 + x, 185 + bend * (x / 238) ** 2) for x in range(14, 239, 14)
        ]
        draw.line(points, fill="#f6c36e", width=13, joint="curve")
        for x in range(117, 293, 16):
            draw.line((x, 180, x, 186), fill="#573c29", width=2)
        draw.rectangle((112, 147, 173, 181), fill="#7ba6c0")
        draw_action_label(draw, "Held against desk", (142, 154), (45, 86))
        draw_action_label(draw, "Ruler moves up and down", points[-1], (295, 295))
    elif label == SOUND_LABELS[1]:
        for x in (70, 266, 465):
            draw.line((x, 113, x + 62, 113), fill="#7aabc6", width=3)
            draw.polygon([(x + 62, 113), (x + 51, 107), (x + 51, 119)], fill="#7aabc6")
        wavefront = _air_particles(draw, progress)
        draw_action_label(draw, "Vibration travels through air", (wavefront, 187), (122, 277))
    else:
        wavefront = _air_particles(draw, progress, left=45, right=414, rows=4)
        draw.rounded_rectangle((414, 117, 585, 233), radius=28, outline="#d7a98b", width=8)
        draw.line((416, 133, 505, 148), fill="#e4b693", width=4)
        draw.line((416, 216, 505, 201), fill="#e4b693", width=4)
        bend = 14 * math.sin(progress * math.tau * 16) if wavefront >= 410 else 0
        draw.line([(506, 145), (506 + bend, 177), (506, 206)], fill="#ffd478", width=6)
        draw_action_label(draw, "Eardrum vibrates", (506 + bend, 177), (365, 277))
    return image
