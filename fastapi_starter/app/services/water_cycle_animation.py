"""Draw the physical processes in a water-cycle lesson."""
import math
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .action_label import draw_action_label


_PHASES = {
    "Evaporation": r"\bevapor\w*|\bbhaap\b|भाप|वाष्पीकरण",
    "Condensation": r"\bcondens\w*|\bclouds? form\b|संघनन|बादल बन",
    "Precipitation": r"\bprecipitat\w*|\brain(?:s|fall|ing)?\b|बारिश|वर्षा",
}


def water_phases(text: str) -> list[str]:
    matches = []
    for phase, pattern in _PHASES.items():
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            matches.append((match.start(), phase))
    if matches:
        return [phase for _, phase in sorted(matches)]
    if re.search(r"\bvapou?r\b", text, re.IGNORECASE):
        return ["Evaporation"]
    if re.search(r"\bwater cycle\b|जल चक्र|जलचक्र", text, re.IGNORECASE):
        return list(_PHASES)
    return []


def draw_water_cycle(phase: str, elapsed: float) -> Image.Image:
    frame = Image.new("RGB", (640, 360), "#102b46")
    draw = ImageDraw.Draw(frame)
    draw.rectangle((0, 0, 640, 45), "#102034")
    draw.text((24, 12), phase, font=ImageFont.load_default(size=22), fill="#ffffff")
    draw.ellipse((520, 70, 575, 125), fill="#ffd478")
    draw.polygon([(0, 250), (130, 140), (245, 250), (380, 155), (640, 249), (640, 360), (0, 360)],
                 fill="#315e60")
    draw.ellipse((-90, 250, 585, 435), fill="#127ea8")
    for index in range(5):
        x = 40 + 88 * index
        y = 276 + 11 * (index % 3)
        shift = 5 * math.sin(elapsed * 3 + index)
        draw.arc((x + shift, y, x + shift + 65, y + 16), 15, 165, fill="#69cce4", width=2)

    if phase == "Evaporation":
        wisps = Image.new("RGBA", frame.size)
        vapor = ImageDraw.Draw(wisps)
        for index in range(30):
            age = (elapsed * 0.43 + index * 0.137) % 1
            y = 256 - age * 150
            x = 120 + index % 7 * 52 + age * 25 * math.sin(index * 1.7 + elapsed)
            radius = 3 + age * 15
            vapor.ellipse((x-radius, y-radius, x+radius, y+radius),
                          fill=(211, 247, 255, int(135 * math.sin(math.pi * age))))
        frame = Image.alpha_composite(frame.convert("RGBA"), wisps).convert("RGB")
        draw_action_label(ImageDraw.Draw(frame), "Water vapor rises", (366, 162), (407, 165))
        return frame

    cloud_progress = min(1, elapsed / 1.5) if phase == "Condensation" else 1
    for x, y, radius in ((220, 110, 36), (260, 94, 47), (307, 112, 41), (349, 119, 32)):
        r = max(4, radius * cloud_progress)
        draw.ellipse((x-r, y-r, x+r, y+r), fill="#c4dce8")
    if phase == "Condensation":
        for index in range(18):
            age = (elapsed * 0.65 + index / 18) % 1
            x = 285 + (index % 7 - 3) * 29 * (1 - age)
            y = 100 + (1 - age) * 100
            radius = 2 + age * 4
            draw.ellipse((x-radius, y-radius, x+radius, y+radius), fill="#76dafa")
    else:
        for index in range(27):
            x = 194 + index * 7
            y = 137 + ((elapsed * 155 + index * 27) % 126)
            draw.line((x, y, x - 4, y + 13), fill="#83dbff", width=2)
    if phase == "Condensation":
        draw_action_label(draw, "Droplets form a cloud", (337, 114), (395, 136))
    else:
        draw_action_label(draw, "Rain falls down", (363, 197), (410, 166))
    return frame


def write_water_frames(folder: Path, phases: list[str], duration: float, fps: int) -> str:
    folder.mkdir()
    count = max(1, math.ceil(duration * fps))
    for index in range(count):
        phase_position = index * len(phases) / count
        phase_index = int(phase_position)
        elapsed = (phase_position - phase_index) * duration / len(phases)
        draw_water_cycle(phases[phase_index], elapsed).save(folder / f"{index:06d}.png", compress_level=1)
    return str(folder / "%06d.png")
