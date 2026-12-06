"""Resolve and draw connected objects from a declarative scene plan."""

from dataclasses import dataclass
import math
import re

from PIL import Image, ImageDraw, ImageFont

from .action_label import draw_action_label

OPERATIONS = ("fixed", "translate", "rotate", "attach", "slide", "orbit", "swing")


@dataclass(frozen=True)
class MotionObject:
    label: str
    operation: str
    start: tuple[float, float]
    end: tuple[float, float]
    shape: str
    parent: int = -1
    turn: int = 0
    photo_query: str = ""
    trace: bool = False


def _carrying_terms(source: str):
    return re.fullmatch(
        r"(?:A|An|The) ([a-z]+(?: [a-z]+){0,2}) carries (?:a|an|the) "
        r"([a-z]+(?: [a-z]+){0,2}) to the (left|right)\.?",
        source.strip(), re.I,
    )


def plan_carry(source: str) -> tuple[MotionObject, ...] | None:
    if not (match := _carrying_terms(source)):
        return None
    carrier, load, direction = match.groups()
    start, end = (159, 471) if direction.lower() == "right" else (471, 159)
    return (
        MotionObject(carrier.capitalize(), "translate", (start, 225), (end, 225), "bar",
                     photo_query=f"{carrier} isolated"),
        MotionObject(load.capitalize(), "attach", (start, 164), (start, 164), "round",
                     parent=0, photo_query=f"{load} isolated"),
    )


def narrate_carry(source: str) -> str | None:
    if not (match := _carrying_terms(source)):
        return None
    carrier, load, direction = match.groups()
    side = "दाईं" if direction.lower() == "right" else "बाईं"
    return (
        f"{carrier.capitalize()} को देखो। "
        f"{carrier.capitalize()} {load} को साथ लेकर {side} तरफ जाता है।"
    )


def _sliding_terms(source: str):
    return re.fullmatch(
        r"(?:A|An|The) ([a-z]+(?: [a-z]+){0,2}) slides (left|right|up|down) "
        r"(?:inside|along) (?:a|an|the) fixed ([a-z]+(?: [a-z]+){0,2})\.?",
        source.strip(), re.I,
    )


def plan_slide(source: str) -> tuple[MotionObject, ...] | None:
    if not (match := _sliding_terms(source)):
        return None
    slider, direction, housing = match.groups()
    center = (320, 191)
    start, end = {
        "right": ((228, 191), (412, 191)), "left": ((412, 191), (228, 191)),
        "up": ((320, 253), (320, 129)), "down": ((320, 129), (320, 253)),
    }[direction.lower()]
    return (
        MotionObject(housing.capitalize(), "fixed", center, center,
                     "rail_h" if direction.lower() in ("left", "right") else "rail_v"),
        MotionObject(slider.capitalize(), "slide", start, end, "block", parent=0,
                     photo_query=f"{slider} isolated"),
    )


def narrate_slide(source: str) -> str | None:
    if not (match := _sliding_terms(source)):
        return None
    slider, direction, housing = match.groups()
    side = {"right": "दाईं ओर", "left": "बाईं ओर", "up": "ऊपर", "down": "नीचे"}[direction.lower()]
    location = "अंदर" if re.search(r"\binside\b", source, re.I) else "साथ"
    return f"{housing.capitalize()} अपनी जगह पर रहता है। {slider.capitalize()} उसके {location} {side} खिसकता है।"


def _rotating_attachment_terms(source: str):
    return re.fullmatch(
        r"(?:A|An|The) ([a-z]+(?: [a-z]+){0,2}) (?:turns|rotates) (clockwise|counterclockwise) at its base\. "
        r"(?:A|An|The) ([a-z]+(?: [a-z]+){0,2}) attached to the \1 moves with it\.?",
        " ".join(source.split()), re.I,
    )


def _tracing_attachment_terms(source: str):
    match = re.fullmatch(
        r"(?:A|An|The) ([a-z]+(?: [a-z]+){0,2}) rotates about its fixed (?:axle|pivot)\. "
        r"(?:A|An|The) ([a-z]+(?: [a-z]+){0,2}) fixed to the end traces a circle as the ([a-z]+) turns\.?",
        " ".join(source.split()), re.I,
    )
    if match and match[1].split()[-1].casefold() == match[3].casefold():
        return match[1], match[2]


def plan_rotating_attachment(source: str) -> tuple[MotionObject, ...] | None:
    trace = False
    if match := _rotating_attachment_terms(source):
        parent, direction, child = match.groups()
        turn = 90 if direction.lower() == "clockwise" else -90
    elif match := _tracing_attachment_terms(source):
        parent, child = match
        turn = 360
        trace = True
    else:
        return None
    anchor, endpoint = (320, 205), (320, 105)
    return (
        MotionObject(parent.capitalize(), "rotate", anchor, anchor, "round", turn=turn),
        MotionObject(child.capitalize(), "attach", endpoint, endpoint, "block", parent=0,
                     photo_query=f"{child} isolated", trace=trace),
    )


def narrate_rotating_attachment(source: str) -> str | None:
    if match := _tracing_attachment_terms(source):
        parent, child = match
        pivot = "axle" if re.search(r"\baxle\b", source, re.I) else "pivot"
        return (
            f"{parent.capitalize()} fixed {pivot} के चारों ओर घूमता है। "
            f"{child.capitalize()} उसके सिरे से जुड़ा है और घूमते हुए एक circle बनाता है।"
        )
    if not (match := _rotating_attachment_terms(source)):
        return None
    parent, direction, child = match.groups()
    return (
        f"{parent.capitalize()} अपने base पर {direction.lower()} घूमता है। "
        f"{child.capitalize()} उससे जुड़ा है, इसलिए साथ में घूमता है।"
    )


def object_transforms(objects: tuple[MotionObject, ...], progress: float) -> list[tuple[float, float, float]]:
    t = max(0, min(1, (progress - .08) / .81))
    t = t * t * (3 - 2 * t)
    poses = []
    for node in objects:
        x, y = node.start
        angle = 0.0
        if node.operation == "translate":
            x += (node.end[0] - x) * t
            y += (node.end[1] - y) * t
        elif node.operation == "rotate":
            angle = node.turn * t
        elif node.parent >= 0:
            anchor_x, anchor_y, angle = poses[node.parent]
            parent_x, parent_y = objects[node.parent].start
            dx, dy = x - parent_x, y - parent_y
            if node.operation == "slide":
                dx += (node.end[0] - x) * t
                dy += (node.end[1] - y) * t
            elif node.operation == "orbit":
                angle += node.turn * t
            elif node.operation == "swing":
                angle += node.turn * math.sin(t * math.tau)
            radians = math.radians(angle)
            x = anchor_x + dx * math.cos(radians) - dy * math.sin(radians)
            y = anchor_y + dx * math.sin(radians) + dy * math.cos(radians)
        poses.append((x, y, angle))
    return poses


def draw_motion_graph(
    objects: tuple[MotionObject, ...],
    progress: float,
    photos: dict[int, tuple[Image.Image, str]] | None = None,
) -> Image.Image:
    photos = photos or {}
    stage = Image.new("RGB", (640, 360), "#10243a")
    draw = ImageDraw.Draw(stage)
    poses = object_transforms(objects, progress)
    for index, node in enumerate(objects):
        if node.trace and progress > .08:
            path = [object_transforms(objects, progress * step / 60)[index][:2] for step in range(61)]
            draw.line(path, fill="#92d7a8", width=3)
    for node, (x, y, _) in zip(objects, poses):
        if node.parent >= 0:
            width = 12 if objects[node.parent].operation == "rotate" else 3
            draw.line(((x, y), poses[node.parent][:2]), fill="#f5cc82", width=width)
        elif node.operation == "translate":
            draw.line((node.start, node.end), fill="#426789", width=2)
    for index, (node, (x, y, angle)) in enumerate(zip(objects, poses)):
        if index in photos:
            foreground = photos[index][0]
        else:
            size = {"bar": (108, 47), "rail_h": (260, 65), "rail_v": (65, 195)}.get(node.shape, (51, 51))
            foreground = Image.new("RGBA", size)
            painter = ImageDraw.Draw(foreground)
            box = (0, 0, size[0]-1, size[1]-1)
            color = ("#79c5e6", "#fed18a", "#a1dfb7")[index % 3]
            if node.shape == "round":
                painter.ellipse(box, fill=color)
                painter.line((size[0]/2, size[1]/2, size[0]-4, size[1]/2), fill="#16314b", width=3)
            elif node.shape in ("rail_h", "rail_v"):
                painter.rounded_rectangle(box, radius=10, fill="#254762", outline=color, width=4)
            else:
                painter.rounded_rectangle(box, radius=7, fill=color)
        if angle:
            foreground = foreground.rotate(-angle, Image.Resampling.BICUBIC, expand=True)
        stage.paste(foreground, (round(x-foreground.width/2), round(y-foreground.height/2)), foreground)
    for index, (node, (x, y, _)) in enumerate(zip(objects, poses)):
        label_y = y + 36 if index % 2 == 0 else y - 51
        draw_action_label(draw, node.label, (x, y), (x - 40, label_y))
    if photos:
        draw.rectangle((0, 333, 640, 360), fill="#102034")
        credits = list(dict.fromkeys(credit for _, credit in photos.values()))
        for i, credit in enumerate(credits[:2]):
            draw.text((9 + i*310, 341), credit[:48], font=ImageFont.load_default(size=11), fill="#e4edf8")
    return stage
