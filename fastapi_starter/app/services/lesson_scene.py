"""Bind the source, narration, visual plan and action timing for a lesson scene."""

from dataclasses import dataclass
import re

from .visual_scene import plan_incline, plan_visual


@dataclass(frozen=True)
class LessonScene:
    heading: str
    narration: str
    source: str
    visual: dict | None

    @classmethod
    def plan(cls, heading: str, narration: str, source: str) -> "LessonScene":
        visual = plan_visual(f"{heading}: {narration}", source=source)
        if visual and visual["layout"] in ("incline", "motion_graph") and re.match(r"^[A-Za-z ]+ को देखो। ", narration):
            visual = {**visual, "action_sentence": 1}
        if visual and visual["layout"] == "motion_graph" and re.match(r"^[A-Za-z ]+ अपनी जगह पर रहता है। ", narration):
            visual = {**visual, "action_sentence": 1}
        if visual and visual["layout"] == "linked_motion":
            sentences = re.split(r"(?<=[.!?।])\s+", narration)
            for index, sentence in enumerate(sentences):
                if re.search(r"नीचे|ऊपर|दाईं|बाईं|घूम|\b(?:move|moves|slides|turns|rotates)\b", sentence):
                    if visual["relationship"].connector == "cable_over_wheel" and not re.search(
                        r"नीचे|\bdown\b", sentence
                    ):
                        continue
                    visual = {**visual, "action_sentence": index}
                    break
        return cls(heading, narration, source, visual)

    def action_parts(self) -> tuple[str, str] | None:
        if not self.visual or self.visual.get("layout") == "static" or self.visual.get("action_sentence", 0) <= 0:
            return None
        sentences = re.split(r"(?<=[.!?।])\s+", self.narration.strip())
        index = self.visual["action_sentence"]
        if index >= len(sentences):
            return None
        return " ".join(sentences[:index]), " ".join(sentences[index:])

    def visual_progress(self, progress: float, action_start: float | None = None) -> float:
        parts = self.action_parts()
        if not parts:
            return progress
        lead, action = parts
        start = action_start if action_start is not None else len(lead.split()) / (
            len(lead.split()) + len(action.split())
        )
        return min(1.0, max(0.0, (progress - start) / (1.0 - start)))


def narrate_incline(source: str) -> str | None:
    """Verbalize a single trajectory without changing the object, mechanism or direction."""
    if not re.fullmatch(
        r"(?:a|an|the) [a-z]+(?: [a-z]+)? (?:rolls|slides) down "
        r"(?:a|an|the) (?:sloping |inclined )?(?:ramp|slope|hill|board)\.",
        source.strip(), re.I,
    ):
        return None
    plan = plan_incline(source)
    if not plan:
        return None
    subject, surface = plan["labels"]
    action = "लुढ़कते हुए" if plan["rolls"] else "फिसलते हुए"
    return f"{surface} को देखो। {subject} उस पर {action} नीचे जाता है।"
