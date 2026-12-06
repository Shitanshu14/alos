"""Mechanical scene plans for objects connected by a rod or a cable."""

from dataclasses import dataclass
import math
import re

from PIL import Image, ImageDraw, ImageFont

from .action_label import draw_action_label

_LINK_EVIDENCE = {
    "cable_over_wheel": (r"\b(?:rope|cord|cable|string)\b", r"\b(?:wheel|pulley)\b", r"\bdown\b", r"\bup\b"),
    "rigid_link": (r"\b(?:rod|bar)\b", r"\b(?:linked|connected|joined)\b", r"\bboth\b"),
    "meshed_gears": (r"\bgears?\b", r"\b(?:mesh\w*|interlock\w*)\b", r"\bopposite\b"),
}

@dataclass(frozen=True)
class LinkedMotion:
    left: str
    right: str
    connector: str
    direction: int

    def points(self, progress: float) -> tuple[tuple[int, int], tuple[int, int]]:
        t = max(0, min(1, (progress - .12) / .72))
        distance = round(62 * t) * self.direction
        if self.connector == "cable_over_wheel":
            return (264, 214 + distance), (376, 214 - distance)
        if self.connector == "meshed_gears":
            return (242, 176), (398, 176)
        return (161 + distance, 202), (411 + distance, 202)


def linked_from_scene(source: str, labels: list[str], connector: str, direction: str) -> LinkedMotion | None:
    evidence = _LINK_EVIDENCE.get(connector)
    if not evidence or len(labels) != 2 or labels[0].casefold() == labels[1].casefold():
        return None
    if not all(re.search(required, source, re.I) for required in evidence):
        return None
    positive, negative = {
        "cable_over_wheel": ("down", "up"),
        "rigid_link": ("right", "left"),
        "meshed_gears": ("clockwise", "counterclockwise"),
    }[connector]
    if direction not in (positive, negative):
        return None
    if connector != "meshed_gears" and not re.search(r"\b" + direction + r"\b", source, re.I):
        return None
    return LinkedMotion(labels[0], labels[1], connector, 1 if direction == positive else -1)


def plan_linked_motion(source: str) -> LinkedMotion | None:
    source = " ".join(source.split())
    connection = re.search(
        r"\b(?:connected|joined|linked|tied|attached)\b[^.!?]{0,120}"
        r"\b(?:rope|cord|cable|string)\b[^.!?]{0,90}\b(?:over|around)\b[^.!?]{0,70}"
        r"\b(?:wheel|pulley)\b",
        source, re.I,
    )
    motions = re.findall(
        r"\b(?:the\s+)?([a-z]+(?:[ -][a-z]+){0,2}?)\s+"
        r"(?:moves?|travels?|goes?|slides?)\s+(down(?:wards?)?|up(?:wards?)?)\b",
        source, re.I,
    )
    if connection and len(motions) >= 2:
        (first, first_direction), (second, second_direction) = motions[:2]
        if first.casefold() != second.casefold() and first_direction[0].lower() != second_direction[0].lower():
            return LinkedMotion(first.capitalize(), second.capitalize(), "cable_over_wheel",
                                1 if first_direction.lower().startswith("down") else -1)
    rod = re.search(
        r"\b(?:the\s+)?([a-z]+(?: [a-z]+)?) and (?:the\s+)?([a-z]+(?: [a-z]+)?) "
        r"are (?:connected|joined|linked) by a (?:rigid )?(?:rod|bar)\b",
        source, re.I,
    )
    same_direction = re.search(r"\bboth\s+(?:\w+\s+)?(?:move|slide|travel)\s+(left|right)\b", source, re.I)
    if rod and same_direction:
        return LinkedMotion(rod[1].capitalize(), rod[2].capitalize(), "rigid_link",
                            1 if same_direction[1].lower() == "right" else -1)
    if all(re.search(required, source, re.I) for required in _LINK_EVIDENCE["meshed_gears"]):
        driver = re.search(r"\b(?:first|driving) gear (?:turns|rotates) (clockwise|counterclockwise)\b", source, re.I)
        if driver:
            return LinkedMotion("First gear", "Second gear", "meshed_gears",
                                1 if driver[1].lower() == "clockwise" else -1)
    return None


def narrate_linked_motion(source: str) -> str | None:
    """Verbalize a fully matched pair of mechanical facts from the scene plan."""
    source = " ".join(source.split())
    plan = plan_linked_motion(source)
    if not plan:
        return None
    if plan.connector == "cable_over_wheel" and (match := re.fullmatch(
        r"The [a-z]+ are (?:connected|joined|linked) by a (rope|cord|cable|string) over a fixed (wheel|pulley)\. "
        r"The [a-z -]+ moves? (?:down|up) and the [a-z -]+ moves? (?:down|up)\.?",
        source, re.I,
    )):
        left, right = ("नीचे", "ऊपर") if plan.direction == 1 else ("ऊपर", "नीचे")
        connector, support = (word.lower() for word in match.groups())
        return (f"दोनों एक {connector} से जुड़े हैं। {connector.capitalize()} fixed {support} के ऊपर से जाती है। "
                f"{plan.left} {left} जाता है और {plan.right} {right} जाता है।")
    if plan.connector == "rigid_link" and (match := re.fullmatch(
        r"The [a-z ]+ and the [a-z ]+ are (?:connected|joined|linked) by a rigid (rod|bar)\. Both move (?:left|right)\.?",
        source, re.I,
    )):
        direction = "दाईं" if plan.direction == 1 else "बाईं"
        return (f"{plan.left} और {plan.right} एक rigid {match[1].lower()} से जुड़े हैं। "
                f"दोनों साथ-साथ {direction} तरफ जाते हैं।")
    if plan.connector == "meshed_gears" and re.fullmatch(
        r"Two gears mesh\. The first gear (?:turns|rotates) (?:clockwise|counterclockwise) "
        r"and the second gear turns in the opposite direction\.?",
        source, re.I,
    ):
        first, second = ("clockwise", "counterclockwise") if plan.direction == 1 else ("counterclockwise", "clockwise")
        return (f"दोनों gears के दाँत एक दूसरे में फिट होते हैं। "
                f"पहला gear {first} घूमता है और दूसरा gear {second} घूमता है।")
    return None


def draw_linked_motion(plan: LinkedMotion, progress: float) -> Image.Image:
    image = Image.new("RGB", (640, 360), "#10243a")
    draw = ImageDraw.Draw(image)
    (x1, y1), (x2, y2) = plan.points(progress)
    gold = "#ffd483"
    if plan.connector == "meshed_gears":
        turn = plan.direction * math.tau * max(0, min(1, (progress - .12) / .72))
        teeth = 18
        pitch = math.tau / teeth
        for x, label, spin, color in (
            (x1, plan.left, turn, "#75cce8"),
            (x2, plan.right, .5*pitch - turn, "#8bdba9"),
        ):
            points = []
            for tooth in range(teeth):
                for offset, radius in ((-.5, 73), (-.27, 84), (.27, 84), (.5, 73)):
                    angle = spin + (tooth + offset) * pitch
                    points.append((x + radius * math.cos(angle), y1 + radius * math.sin(angle)))
            draw.polygon(points, fill=color, outline="#e8f4ff")
            draw.ellipse((x-26, y1-26, x+26, y1+26), fill="#264d68")
            draw.line((x, y1, x + 55*math.cos(spin), y1 + 55*math.sin(spin)), fill="#10243a", width=7)
            draw.text((x, 282), label, anchor="mm", fill="#edf6fc", font=ImageFont.load_default(size=17))
        draw_action_label(draw, "Teeth mesh", (320, 176), (262, 62))
        draw.text((320, 327), "The gears turn in opposite directions", anchor="mm",
                  fill="#edf6fc", font=ImageFont.load_default(size=18))
        return image
    if plan.connector == "cable_over_wheel":
        center, top, radius = 320, 131, 56
        draw.line((center, 57, center, top), fill="#a3bdd0", width=9)
        draw.ellipse((x1, top-radius, x2, top+radius), fill="#264d68", outline="#80b0c9", width=4)
        angle = -(y1 - 214) / radius
        for spoke in range(6):
            spin = angle + spoke * math.tau / 6
            draw.line((center, top, center + 48*math.cos(spin), top + 48*math.sin(spin)),
                      fill="#81aac0", width=4)
        draw.arc((x1, top-radius, x2, top+radius), 180, 360, fill=gold, width=4)
        draw.line((x1, top, x1, y1-15), fill=gold, width=4)
        draw.line((x2, top, x2, y2-15), fill=gold, width=4)
        draw.ellipse((314, 125, 326, 137), fill="#edf6fc")
        draw_action_label(draw, "Fixed axle", (center, top), (418, 60))
        title = "One cable, opposite movement"
    else:
        draw.line((72, 239, 557, 239), fill="#5c819a", width=3)
        draw.line((x1, y1, x2, y2), fill=gold, width=8)
        near = (x1 + x2) // 2
        draw_action_label(draw, "Rigid connector", (near, y1), (near - 92, 91))
        title = "One link, same movement"
    draw.text((25, 20), title, fill="#edf6fc", font=ImageFont.load_default(size=23))
    for (x, y), label, color in (((x1, y1), plan.left, "#75cce8"), ((x2, y2), plan.right, "#8bdba9")):
        draw.rounded_rectangle((x-25, y-15, x+25, y+16), radius=5, fill=color)
        place = (x-185, y+22) if x < 320 else (x+30, y+22)
        draw_action_label(draw, label, (x, y), place)
    return image
