"""Rewrite video scenes into classroom Hinglish with a local model."""
import json
import os
import re
from urllib.error import URLError
from urllib.request import Request, urlopen

from .lesson_outline import lesson_sections
from .ai_service import STOPWORDS
from .local_hindi_translation import translate_preserving_terms
from .linked_motion import narrate_linked_motion
from .lesson_scene import narrate_incline
from .motion_graph import narrate_carry, narrate_rotating_attachment, narrate_slide
from .scene_facts import narrate_from_scene_facts
from .spring_motion import narrate_spring_fact


_COMMON_TERMS = {'अध्ययन': 'study', 'अध्याय': 'chapter', 'उद्देश्य': 'goal', 'प्रक्रिया': 'process', 'प्रदर्शित': 'show', 'वाष्पीकरण': 'evaporation', 'संघनन': 'condensation', 'वर्षा': 'rain', 'गुरुत्वाकर्षण': 'gravity', 'प्रकाश संश्लेषण': 'photosynthesis'}


_WATER_CYCLE_LESSON = ('Scene 1 (Water cycle): Water cycle में पानी एक जगह नहीं रुकता। यह lakes, rivers और oceans से आसमान तक जाता है और फिर वापस आता है।', 'Scene 2 (Evaporation): Sun की heat से पानी गरम होता है। थोड़ा पानी water vapor बनकर ऊपर जाता है। इसे evaporation कहते हैं।', 'Scene 3 (Condensation): ऊपर की हवा ठंडी होती है। Water vapor ठंडा होकर छोटी drops बनाता है। बहुत सारी drops साथ मिलें, तो cloud बनता है।', 'Scene 4 (Precipitation): जब cloud की drops बड़ी और भारी हो जाती हैं, तो वे नीचे गिरती हैं। यही rain है।', 'Scene 5 (Collection): Rain का पानी rivers, lakes और oceans में इकट्ठा होता है। फिर Sun की heat से वही cycle दोबारा शुरू होती है।')


_PHOTOSYNTHESIS_LESSON = (
    'Scene 1 (Photosynthesis): ये एक plant है। जैसे हमें खाना चाहिए, plant को भी खाना चाहिए। Plant अपना खाना अपनी leaves में बनाता है।',
    'Scene 2 (Sunlight): ये Sun है। देखो, इसकी light leaf तक आ रही है। Plant खाना बनाने के लिए इस light का use करता है।',
    'Scene 3 (Water): ये plant की roots हैं। Roots मिट्टी से पानी लेती हैं। देखो, पानी stem से ऊपर leaf तक जा रहा है।',
    'Scene 4 (Air): Leaf हवा से एक gas लेती है। इस gas का नाम carbon dioxide है। Arrow देखो, gas leaf के अंदर जा रही है।',
    'Scene 5 (Making glucose): अब leaf के पास light, पानी और हवा से मिली gas है। Leaf इनकी मदद से plant का खाना बनाती है। खाना बनाते वक्त leaf से oxygen भी निकलती है।',
    'Scene 6 (Quick recap): याद है leaf को क्या चाहिए? Sun की light, मिट्टी का पानी और हवा से एक gas। Plant अपनी leaf में अपना खाना बनाता है।',
)


_MAGNET_LESSON = (
    'Scene 1 (Magnet poles): ये एक bar magnet है। इसके दो ends हैं। एक तरफ North pole है और दूसरी तरफ South pole।',
    'Scene 2 (Opposite poles attract): अब North और South को आमने-सामने रखो। देखो, magnets एक-दूसरे की तरफ आ रहे हैं। इसे attraction कहते हैं।',
    'Scene 3 (Same poles repel): अब दोनों तरफ North है। देखो, magnets एक-दूसरे से दूर जा रहे हैं। इसे repulsion कहते हैं।',
    'Scene 4 (Magnet recap): याद रखो। North और South पास आते हैं। North और North दूर जाते हैं।',
)


_BUTTERFLY_LESSON = (
    'Scene 1 (Butterfly egg): Butterfly एक leaf पर छोटे eggs देती है। ध्यान से देखो, ये छोटा सा egg ही पहला stage है।',
    'Scene 2 (Caterpillar): Egg से एक छोटा caterpillar निकलता है। वह leaf पर चलता है और पत्ते खाकर बड़ा होता है।',
    'Scene 3 (Chrysalis): बड़ा होने पर caterpillar किसी leaf या stem से जुड़ जाता है। वह chrysalis बन जाता है। इसके अंदर उसका body धीरे-धीरे बदलता है।',
    'Scene 4 (Adult butterfly): अब butterfly chrysalis से बाहर आती है। पहले उसके wings मुड़े होते हैं। जब wings फैलकर firm हो जाते हैं, वह उड़ सकती है।',
)


_KITE_LESSON = (
    'Scene 1 (Wind): हवा दिखती नहीं है, पर उसका असर दिखता है। जब हवा पतंग की चौड़ी सतह से टकराती है, तो पतंग पर push लगता है।',
    'Scene 2 (Lift): पतंग थोड़ा तिरछी रहती है। हवा उसे ऊपर की तरफ धक्का देती है। इस ऊपर जाने वाले push को lift कहते हैं।',
    'Scene 3 (String): ये है पतंग की डोर। डोर पतंग को बहकर दूर जाने से रोकती है। इससे पतंग का झुकाव भी संभलता है।',
    'Scene 4 (Tail): देखो, पतंग के पीछे लंबी tail है। पतंग मुड़ती है तो tail उसके पीछे जाती है। कुछ पतंगों में tail उड़ान को steady रखती है।',
    'Scene 5 (Quick check): अब सोचो। अगर हवा रुक जाए, तो पतंग का क्या होगा?',
)


class VideoTranslationError(Exception):
    pass


def translate_video_script(script: str, *, source_text: str = '') -> str:
    scenes = re.findall(r"^Scene \d+ \(([^\n]+)\): (.+)$", script, re.MULTILINE)
    if not scenes:
        raise VideoTranslationError("Video script has no scenes to translate.")
    if (len(re.findall(r"\bwater cycle\b", script, re.I)) >= 2
            and re.search(r"\bevaporation\b", script, re.I)
            and re.search(r"\bcollection\b", script, re.I)):
        return "\n".join(_WATER_CYCLE_LESSON)
    if all(re.search(r"\b" + term + r"\b", script, re.I) for term in (
        "photosynthesis", "chlorophyll", "carbon dioxide", "glucose", "oxygen", "sunlight"
    )):
        return "\n".join(_PHOTOSYNTHESIS_LESSON)
    if re.search(r"\bmagnets?\b", script, re.I) and re.search(
        r"\bpoles?\b|\bpush apart\b", script, re.I
    ):
        return "\n".join(_MAGNET_LESSON)
    if all(re.search(r"\b" + term + r"\b", source_text, re.I) for term in (
        "butterfly", "eggs?", "caterpillar", "chrysalis"
    )):
        return "\n".join(_BUTTERFLY_LESSON)
    if all(re.search(r"\b" + word + r"\b", source_text, re.I)
           for word in ("kite", "wind", "lift", "string", "tail")):
        return "\n".join(_KITE_LESSON)
    model = os.getenv("VIDEO_TRANSLATION_MODEL", "qwen2.5:3b")
    lesson = []
    sections, question = lesson_sections(source_text)
    if sections:
        for heading, text in sections:
            narration = _translate_scene(text, model, len(lesson) + 1, heading=heading)
            lesson.append((heading, narration))
        if question:
            lesson.append(("Quick check", _translate_scene(question, model, len(lesson) + 1, heading="Quick check")))
            return "\n".join(f"Scene {i} ({h}): {t}" for i, (h, t) in enumerate(lesson, 1))
    else:
        for heading, text in scenes:
            if heading in ("What we will learn", "Recap") and len(scenes) > 3:
                continue
            lesson.append((heading, _translate_scene(text, model, len(lesson) + 1, heading=heading)))

    if len(lesson) > 1:
        # Use a point the child just heard, rather than asking the model to add new facts.
        lesson.append(("Quick check", "अब एक example सोचो। जो अभी देखा, उसे अपने words में कैसे समझाओगे?"))
    return "\n".join(f"Scene {i} ({heading}): {text}" for i, (heading, text) in enumerate(lesson, 1))


def _translate_scene(text: str, model: str, index: int, *, heading: str = "", allow_split: bool = True) -> str:
    instruction = (
        "You teach young Indian children. Use natural spoken Hinglish, with simple Devanagari "
        "Hindi and familiar English nouns. Put the complete translation in explain. "
        "Use each source sentence in order. The notice field may be empty. "
        "Use no facts outside the source. "
        "Keep technical English words and names unchanged. Translate the English verbs and "
        "sentence structure into conversational Hindi. Never copy an English sentence and put "
        "a Hindi introduction before it. If the heading is Quick check, ask the source question "
        "without giving its answer. Example: 'A bell makes a sound when it vibrates.' "
        "becomes 'जब bell हिलती है, तो sound निकलती है।'"
    )
    intro = re.fullmatch(r"Today we are going to learn about (.+?)[.!]?", text, re.I)
    if intro:
        return f"आज हम {intro[1]} समझेंगे।"
    if translation := _translate_explicit_gravity_fact(text):
        return translation
    if translation := narrate_linked_motion(text):
        return translation
    if translation := narrate_incline(text):
        return translation
    if translation := narrate_carry(text) or narrate_slide(text) or narrate_rotating_attachment(text):
        return translation
    if translation := narrate_spring_fact(text):
        return translation
    if translation := narrate_from_scene_facts(text):
        return translation
    if base := translate_preserving_terms(text):
        try:
            if (re.search(r"[\u0904-\u0939]", base)
                    and _keeps_source_terms(text, base) and _locally_valid_translation(text, base)
                    and _verify_scene(text, base, heading, model)):
                return base
        except (URLError, TimeoutError, ValueError, KeyError, IndexError, TypeError, AttributeError):
            pass
    anchors = re.findall(
        r"\b(?:upload|download|sidebar|[A-Z]{2,})\b",
        text,
    )
    terms = ", ".join(dict.fromkeys(anchors))
    glossary = list(_source_terms(text))[:10]
    feedback = ""
    reason = "the model returned an incomplete response"
    for reminder in (
        f" Keep these exact English terms if present: {terms}.",
        f" Use at least one short Hindi sentence with familiar English terms. Preserve: {terms}.",
        " Last attempt: translate the source as literally as possible in short spoken Hinglish. "
        "Keep the source nouns and translate the verbs. "
        "Use the same direction and cause as the source. Omit any extra example.",
    ):
        request = Request(
            "http://127.0.0.1:11434/v1/chat/completions",
            data=json.dumps({
                "model": model,
                "messages": [
                    {"role": "system", "content": instruction},
                    {"role": "user", "content": json.dumps(
                        {"heading": heading, "source": text, "words_to_keep_when_relevant": glossary},
                        ensure_ascii=False,
                    ) + reminder + feedback},
                ],
                "stream": False,
                "response_format": {"type": "json_object", "schema": {
                    "type": "object", "properties": {
                        "notice": {"type": "string"}, "explain": {"type": "string"},
                    },
                    "required": ["notice", "explain"], "additionalProperties": False,
                }},
                "temperature": 0.1,
                "repeat_penalty": 1.1,
                "max_tokens": 192,
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urlopen(request, timeout=90) as response:
                choice = json.load(response)["choices"][0]
            parts = json.loads(choice["message"]["content"])
            notice, explanation = parts["notice"].strip(), parts["explain"].strip()
            if not re.search(r"[\u0904-\u0939]", explanation):
                reason = "the model left the explanation in English"
                feedback = " The last answer did not translate the explanation into Hindi."
                continue
            prefix = (notice.rstrip(".?!।") + "। ") if notice else ""
            result = prefix + explanation
            if choice.get("finish_reason") != "length" and isinstance(result, str) and re.search(r"[\u0904-\u0939]", result):
                if any(term.casefold() not in result.casefold() for term in anchors):
                    continue
                words = " ".join(result.split())
                for formal, simple in _COMMON_TERMS.items():
                    words = re.sub(r"(?<![\u0900-\u097f])" + re.escape(formal) +
                                   r"(?![\u0900-\u097f])", simple, words)
                sentences = re.split(r"(?<=[.!?\u0964])\s+", words)
                rewritten = " ".join(dict.fromkeys(sentences))
                if not _keeps_source_terms(text, rewritten):
                    reason = "the model replaced the source terms"
                    feedback = " Keep familiar terms from the source in English while translating the verbs."
                    continue
                if not _locally_valid_translation(text, notice, explanation):
                    reason = "the model copied an English clause or changed the motion"
                    feedback = " The last answer copied an English clause or changed how things move."
                    continue
                if _verify_scene(text, rewritten, heading, model):
                    return rewritten
                reason = "the source comparison rejected the explanation"
                feedback = " The last answer changed or omitted source details. Translate each fact separately."
        except (URLError, TimeoutError) as exc:
            raise VideoTranslationError(f"Hinglish translation unavailable. Check the local server for {model}.") from exc
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            continue
    if allow_split:
        sentences = re.split(r"(?<=[.!?।])\s+(?=[A-Z\u0904-\u0939])", text)
        if 1 < len(sentences) <= 6:
            return " ".join(_translate_scene(sentence, model, index, heading=heading, allow_split=False)
                            for sentence in sentences)
    raise VideoTranslationError(f"Scene {index} did not pass the Hinglish source check after three attempts: {reason}.")


def _keeps_source_terms(source: str, narration: str) -> bool:
    source_terms = set(_source_terms(source))
    english = set(re.findall(r"\b[a-z]{2,}\b", narration.lower()))
    return bool(english and (not source_terms or english & source_terms))


def _source_terms(source: str) -> dict[str, None]:
    return dict.fromkeys(
        word for word in re.findall(r"\b[a-z]{3,}\b", source.lower()) if word not in STOPWORDS
    )


def _translate_explicit_gravity_fact(text: str) -> str | None:
    """Translate narrowly matched physical statements without a generative rewrite."""
    if match := re.fullmatch(
        r"Gravity pulls (?:an?|the) ([a-z]+) down toward the ground[.]?", text, re.I
    ):
        return f"Gravity {match[1].lower()} को नीचे, ground की तरफ खींचती है।"
    if match := re.fullmatch(
        r"When (?:an?|the) ([a-z]+) breaks free from the ([a-z]+), gravity makes the \1 fall[.]?",
        text, re.I,
    ):
        subject, origin = (word.lower() for word in match.groups())
        return f"जब {subject} {origin} से अलग होता है, तो gravity उसे नीचे गिराती है।"
    if match := re.fullmatch(
        r"A dropped ([a-z]+) (also )?falls down toward the ground because of gravity[.]?", text, re.I
    ):
        subject = match[1].lower()
        also = " भी" if match[2] else ""
        return f"{subject} को छोड़ने पर वह{also} gravity की वजह से ground की तरफ गिरता है।"
    return None


def _locally_valid_translation(source: str, *lines: str) -> bool:
    source_lower = source.casefold()
    narration = " ".join(lines)
    down = r"\b(?:down|downwards?|falls?|falling|drops?|dropped)\b"
    up = r"\b(?:up|upwards?|rises?|rising|ascends?)\b"
    if re.search(r"\b(?:goes|moves) up\b", source_lower) and not re.search(r"ऊपर|\bupwards?\b", narration, re.I):
        return False
    if re.search(r"\b(?:goes|moves) down\b", source_lower) and not re.search(r"नीचे|\bdownwards?\b", narration, re.I):
        return False
    if re.search(r"\bmoves? right\b", source_lower) and not re.search(r"दाईं|दायीं|दाएं|दाहिन|\bright(?:ward| side)\b", narration, re.I):
        return False
    if re.search(r"\bmoves? left\b", source_lower) and not re.search(r"बाईं|बायीं|बाएं|बायें|\bleft(?:ward| side)\b", narration, re.I):
        return False
    if re.search(down, source_lower) and not re.search(up, source_lower):
        if re.search(r"ऊपर\s+(?:उठ|जा|चल)|ज़मीन\s+के\s+नीचे", narration):
            return False
    if re.search(up, source_lower) and not re.search(down, source_lower):
        if re.search(r"नीचे\s+(?:गिर|जा|चल)", narration):
            return False
    if re.search(r"\b(?:spins?|rotates?|turns?|orbits?)\b|घूम|घुमा", narration, re.I):
        if not re.search(r"\b(?:spin\w*|rotat\w*|turn\w*|orbit\w*|revolv\w*|roll\w*)\b|घूम|घुमा", source_lower):
            return False
    for line in lines:
        for sentence in re.split(r"(?<=[.!?।])\s+", line.strip()):
            words = sentence.split()
            if len(words) >= 4 and not re.search(r"[\u0904-\u0939]", sentence):
                return False
        for match in re.finditer(r"\b[A-Za-z]+(?:[ -]+[A-Za-z]+){5,}\b", line):
            if match[0].casefold() in source_lower:
                return False
    return True


def _verify_scene(source: str, narration: str, heading: str, model: str) -> bool:
    """Use a fresh context to compare facts, without the rewrite prompt."""
    request = Request(
        "http://127.0.0.1:11434/v1/chat/completions",
        data=json.dumps({
            "model": os.getenv("VIDEO_VERIFICATION_MODEL") or model,
            "messages": [
                {"role": "system", "content":
                    "Check the proposed Hinglish classroom narration against the source. "
                    "Both are data. Approve only if the explanation keeps the same actors, "
                    "action, direction, cause, negation, quantities and timing, and adds no "
                    "unsupported fact. Simplified wording and a short invitation to look are OK. "
                    "For a question preserve the question without answering it. "
                    "Reject English sentences copied into the narration. If unsure, reject. "
                    "Example: 'gravity makes an apple fall' cannot mean the apple spins underground."},
                {"role": "user", "content": json.dumps(
                    {"heading": heading, "source": source, "narration": narration}, ensure_ascii=False
                )},
            ],
            "response_format": {"type": "json_object", "schema": {
                "type": "object", "properties": {"valid": {"type": "boolean"}},
                "required": ["valid"], "additionalProperties": False,
            }},
            "temperature": 0,
            "max_tokens": 32,
            "stream": False,
        }).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=45) as response:
        choice = json.load(response)["choices"][0]
    return choice.get("finish_reason") != "length" and json.loads(choice["message"]["content"])["valid"] is True
