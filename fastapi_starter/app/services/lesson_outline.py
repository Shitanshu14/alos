"""Build ordered lesson sections from the text's actual headings."""
import re

from .linked_motion import plan_linked_motion
from .motion_graph import plan_rotating_attachment
from .scene_facts import has_motion_relationship


def source_sections(source: str) -> tuple[list[tuple[str, str]], str]:
    sections = []
    heading = None
    body = []
    question = ""
    sentence_end = (".", "!", "?", "।", "॥")
    for raw in source.splitlines():
        line = " ".join(raw.split())
        if (not line or re.fullmatch(r"(?:\w+\s*[/|]\s*)?(?:class|grade)\s+\d+", line, re.I)
                or re.fullmatch(r"(?:page\s+)?\d+", line, re.I)):
            continue
        is_heading = (
            len(line) <= 64 and 1 <= len(line.split()) <= 9
            and line[0].isupper() and not line.endswith((*sentence_end, ","))
            and (not body or body[-1].endswith(sentence_end))
        )
        if is_heading:
            if body:
                sections.append((heading or "Introduction", " ".join(body)))
            heading = line
            body = []
        else:
            body.append(line)
    if body:
        sections.append((heading or "Introduction", " ".join(body)))

    teaching = []
    for heading, content in sections:
        if re.match(r"(?:quick check|practice questions?|check your understanding|review questions?)\b", heading, re.I):
            sentences = re.split(r"(?<=[.!?])\s+", content)
            for index, sentence in enumerate(sentences):
                if sentence.endswith("?"):
                    context = sentences[index - 1] if index and sentences[index - 1].startswith("Imagine ") else ""
                    question = " ".join(part for part in (context, sentence) if part)
                    break
        else:
            teaching.append((heading, content))
    return teaching, question


def lesson_sections(source: str) -> tuple[list[tuple[str, str]], str]:
    """Give narration and visual planning the same source fact for each heading."""
    sections, question = source_sections(source)
    if not sections and source.strip():
        facts = re.split(r"(?<=[.!?।])\s+", " ".join(source.split()))
        sections = [(f"Step {i + 1}", fact) for i, fact in enumerate(facts) if fact.strip()]
    elif len(sections) == 1:
        heading, body = sections[0]
        if not (plan_linked_motion(body) or plan_rotating_attachment(body) or has_motion_relationship(body)):
            facts = re.split(r"(?<=[.!?।])\s+", body)
            sections = [(heading if i == 0 else f"Step {i + 1}", fact)
                        for i, fact in enumerate(facts) if fact.strip()]
    expanded = []
    for heading, body in sections:
        facts = re.split(r"(?<=[.!?।])\s+", body)
        for start in range(0, len(facts), 3):
            label = heading if start == 0 else f"{heading} - Part {start // 3 + 1}"
            expanded.append((label, " ".join(facts[start:start+3])))
    used_headings = set()
    ordered = []
    for index, (heading, body) in enumerate(expanded, 1):
        label = heading.replace("(", "").replace(")", "").rstrip("?")
        if label in used_headings or not label:
            label = f"{label or 'Step'} - {index}"
        used_headings.add(label)
        ordered.append((label, body))
    return ordered, question


def english_lesson_script(source: str) -> str | None:
    sections, question = lesson_sections(source)
    if not sections:
        return None
    if question:
        sections.append(("Quick check", question))
    return "\n".join(f"Scene {i} ({heading}): {fact}" for i, (heading, fact) in enumerate(sections, 1))
