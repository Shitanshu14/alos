"""Illustrated ALOS upload walkthrough for procedural narration."""
import re

from PIL import Image, ImageDraw, ImageFont


def upload_step(text: str) -> str | None:
    if re.search(r"\b(?:upload|submit)\b.*\b(?:complete|success\w*|confirm\w*)\b|\buploaded successfully\b", text, re.I):
        return "complete"
    if re.search(r"\bchoose file\b|\bopen file picker\b", text, re.I):
        return "choose"
    if re.search(r"\bupload pdf\b|\b(?:press|click|tap) (?:the )?upload\b", text, re.I):
        return "submit"
    if re.search(r"\b(?:PDF|file)\b", text, re.I):
        if re.search(r"\b(?:choose|select|pick)\b", text, re.I):
            return "select"
        if re.search(r"\bupload\b", text, re.I):
            return "submit"
    if re.search(r"\bvideo labs\b", text, re.I) and re.search(
        r"\b(?:open|click|tap|sidebar)\b|\u0916\u094b\u0932", text, re.I
    ):
        return "open"
    return None


def draw_upload_step(step: str, progress: float) -> Image.Image:
    frame = Image.new("RGB", (640, 360), "#edf2f8")
    draw = ImageDraw.Draw(frame)
    regular = ImageFont.load_default(size=15)
    bold = ImageFont.load_default(size=19)

    draw.rectangle((0, 0, 640, 42), fill="#17263c")
    draw.text((22, 11), "ALOS", font=bold, fill="white")
    draw.text((616, 21), "Illustrated walkthrough", font=regular, fill="#c4d5e9", anchor="rm")
    draw.rectangle((0, 43, 157, 360), fill="#dce6f2")
    draw.text((17, 63), "Workspace", font=regular, fill="#3e526b")
    draw.rounded_rectangle((12, 94, 146, 132), radius=8, fill="#ffffff")
    draw.text((23, 105), "Video Labs", font=regular, fill="#17263c")
    draw.text((181, 64), "Content Uploader", font=bold, fill="#17263c")
    draw.rounded_rectangle((179, 102, 613, 298), radius=14, fill="#ffffff", outline="#c4d5e9")
    draw.text((199, 121), "Upload a chapter", font=bold, fill="#17263c")
    draw.text((199, 155), "Chapter PDF", font=regular, fill="#3e526b")
    if step in ("choose", "select", "submit"):
        selected = step == "submit"
        draw.rounded_rectangle((199, 178, 342, 215), radius=7, fill="#e4efff")
        draw.text((212, 188), "Choose file", font=regular, fill="#164481")
        draw.text((355, 188), "chapter.pdf" if selected else "No file selected", font=regular, fill="#3e526b")
        draw.rounded_rectangle((199, 235, 342, 271), radius=7, fill="#245ccd" if selected else "#66788e")
        draw.text((211, 245), "Upload PDF", font=regular, fill="white")
        if step == "select":
            draw.rounded_rectangle((228, 111, 588, 282), radius=12, fill="white", outline="#4b6380", width=2)
            draw.rectangle((230, 124, 586, 151), fill="#17263c")
            draw.text((245, 128), "Choose your PDF", font=regular, fill="white")
            draw.text((247, 162), "Documents", font=regular, fill="#3e526b")
            draw.rounded_rectangle((247, 186, 564, 223), radius=6, fill="#e4efff")
            draw.text((261, 196), "chapter.pdf", font=regular, fill="#164481")
            draw.rounded_rectangle((470, 236, 564, 269), radius=6, fill="#245ccd")
            draw.text((517, 252), "Open", font=regular, fill="white", anchor="mm")
            target = (243, 182, 568, 227) if progress < 0.6 else (466, 232, 568, 273)
            cue = "Select chapter.pdf, then click Open"
        elif step == "submit":
            target = (196, 232, 345, 274)
            cue = "Check the file name, then click Upload PDF"
        else:
            target = (196, 175, 345, 218)
            cue = "Click Choose file"
    elif step == "complete":
        draw.rounded_rectangle((199, 177, 547, 245), radius=10, fill="#d7f6e8")
        draw.text((213, 189), "Upload complete", font=bold, fill="#12563b")
        draw.text((213, 219), "Video is being prepared", font=regular, fill="#12563b")
        target = (195, 173, 551, 249)
        cue = "Check the upload confirmation"
    else:
        draw.text((199, 184), "Open Video Labs from the sidebar.", font=regular, fill="#3e526b")
        target = (9, 91, 149, 135)
        cue = "Click Video Labs in the sidebar"

    draw.rounded_rectangle(target, radius=9, outline="#de6800", width=4)
    pointer_x = target[2] - 12
    pointer_y = target[3] - 8 + max(0, 1 - progress * 4) * 20
    draw.polygon([(pointer_x, pointer_y), (pointer_x + 5, pointer_y + 22),
                  (pointer_x + 10, pointer_y + 14), (pointer_x + 19, pointer_y + 13)],
                 fill="#17263c", outline="white", width=2)
    draw.text((181, 320), cue, font=regular, fill="#17263c")
    return frame
