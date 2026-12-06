"""Optional offline English-to-Hindi translation with source terms preserved."""

from functools import lru_cache
import logging
import os
from pathlib import Path
import re

from .ai_service import STOPWORDS

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _load_model(path: Path):
    from ctranslate2 import Translator
    from sentencepiece import SentencePieceProcessor

    return (SentencePieceProcessor(model_file=str(path / "sentencepiece.model")),
            Translator(str(path / "model"), device="cpu", intra_threads=2))


def translate_preserving_terms(source: str) -> str | None:
    configured = os.getenv("VIDEO_HINDI_MODEL_DIR")
    local_data = os.getenv("LOCALAPPDATA")
    if not configured and not local_data:
        return None
    path = Path(configured) if configured else Path(local_data) / "ALOS" / "models" / "en_hi"
    if not (path / "sentencepiece.model").is_file() or not (path / "model" / "model.bin").is_file():
        return None

    # Spell out physical rotation and where the force is applied before translation.
    normalized = source
    if re.search(r"\b(?:pivot|axle|axis|fixed support)\b", source, re.I):
        normalized = re.sub(r"\bturn(s?) around\b", r"rotate\1 around", normalized, flags=re.I)
        normalized = re.sub(r"\bpush farther from\b", "apply the push at a point farther away from", normalized, flags=re.I)
        normalized = re.sub(r"\bturn (the [a-z]+)\b", r"rotate \1", normalized, flags=re.I)
    normalized = re.sub(r"\b(?:goes|moves) up\b", "moves in an upward direction", normalized, flags=re.I)
    normalized = re.sub(r"\b(?:goes|moves) down\b", "moves in a downward direction", normalized, flags=re.I)
    normalized = re.sub(r"\bmove(s?) (left|right)\b", r"move\1 toward the \2 side", normalized, flags=re.I)
    normalized = re.sub(
        r"\bA longer distance gives your push more turning effect\b",
        "The push has a greater turning effect at a greater distance", normalized, flags=re.I,
    )
    terms = dict.fromkeys(word.lower() for word in re.findall(
        r"\b(?:a|an|the|its|your|that|one|other)\s+(?:(?:fixed|longer|shorter)\s+)?([a-z]{3,})\b",
        source, re.I,
    ) if word.lower() not in STOPWORDS and word.lower() != "fixed")
    markers = {f"ZZZTERM{i}": word for i, word in enumerate(terms)}
    if not markers:
        return None
    terms_pattern = re.compile(r"\b(" + "|".join(map(re.escape, terms)) + r")\b", re.I)
    by_term = {word: marker for marker, word in markers.items()}
    marked = terms_pattern.sub(lambda match: by_term[match[0].lower()], normalized)
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z])", marked)
    try:
        tokenizer, model = _load_model(path)
        predictions = model.translate_batch(tokenizer.encode(sentences, out_type=str), beam_size=4)
        translated = " ".join(tokenizer.decode(result.hypotheses[0]) for result in predictions)
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        logger.info("Offline Hindi translator unavailable: %s", type(exc).__name__)
        return None
    if set(re.findall(r"ZZZTERM\d+", translated)) != set(markers):
        return None
    result = re.sub(r"ZZZTERM\d+", lambda match: markers[match[0]], translated)
    result = result.replace("निश्चित support", "fixed support").replace("निश्चित wheel", "fixed wheel")
    result = result.replace("कहा जाता है", "कहते हैं").replace("दोनों तरफ दाहिने तरफ", "दोनों दाईं तरफ")
    return result
