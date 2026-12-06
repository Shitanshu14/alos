import json
from io import BytesIO

import pytest

from app.services import video_translation_service as service


SOURCE = "The force of gravity pulls the apple down toward the ground."


def local_model(monkeypatch, *replies):
    remaining = iter(replies)
    calls = []

    def respond(request, timeout):
        properties = json.loads(request.data)["response_format"]["schema"]["properties"]
        calls.append(tuple(properties))
        content = json.dumps(next(remaining))
        return BytesIO(json.dumps({"choices": [{"message": {"content": content}}]}).encode())

    monkeypatch.setattr(service, "urlopen", respond)
    return calls


def test_scene_retries_after_source_rejection(monkeypatch):
    correct = {"notice": "Apple को देखो।", "explain": "Gravity apple को नीचे खींचती है।"}
    calls = local_model(
        monkeypatch,
        {"notice": "देखो।", "explain": SOURCE},
        {"notice": "Apple देखो।", "explain": "Gravity apple को जमीन से दूर खींचती है।"},
        {"valid": False},
        correct,
        {"valid": True},
    )
    result = service._translate_scene(SOURCE, "test", 1)
    assert correct["explain"] in result
    assert calls == [("notice", "explain"), ("notice", "explain"), ("valid",),
                     ("notice", "explain"), ("valid",)]


def test_scene_fails_instead_of_publishing_unsupported_motion(monkeypatch):
    incorrect = {"notice": "Apple देखो।", "explain": "Gravity apple को नीचे घुमाती है।"}
    calls = local_model(monkeypatch, incorrect, incorrect, incorrect)
    with pytest.raises(service.VideoTranslationError, match="Scene 2 did not pass"):
        service._translate_scene(SOURCE, "test", 2)
    assert calls == [("notice", "explain")] * 3


def test_explicit_fall_is_translated_without_model():
    result = service._translate_scene("Gravity pulls the marble down toward the ground.", "test", 1)
    assert result == "Gravity marble को नीचे, ground की तरफ खींचती है।"
    assert service._translate_explicit_gravity_fact("Gravity sometimes pulls the marble up.") is None


def test_rejected_section_retries_each_sentence_without_filler(monkeypatch):
    first = "A seesaw is a lever."
    second = "The board turns around a pivot."
    copied = {"notice": "", "explain": first + " " + second}
    local_model(
        monkeypatch, copied, copied, copied,
        {"notice": "", "explain": "Seesaw एक lever है।"}, {"valid": True},
        {"notice": "", "explain": "Board pivot के चारों ओर घूमता है।"}, {"valid": True},
    )
    assert service._translate_scene(first + " " + second, "test", 1) == (
        "Seesaw एक lever है। Board pivot के चारों ओर घूमता है।"
    )


def test_unrelated_technical_term_cannot_pass_the_model_verifier(monkeypatch):
    unrelated = {"notice": "", "explain": "यह panel के साथ लगता है।"}
    calls = local_model(monkeypatch, unrelated, unrelated, unrelated)
    with pytest.raises(service.VideoTranslationError, match="replaced the source terms"):
        service._translate_scene("A seesaw is a lever.", "test", 1)
    assert calls == [("notice", "explain")] * 3


def test_offline_translation_still_requires_source_verification(monkeypatch):
    candidate = "Seesaw एक lever है।"
    monkeypatch.setattr(service, "translate_preserving_terms", lambda source: candidate)
    calls = local_model(monkeypatch, {"valid": True})
    assert service._translate_scene("A seesaw is a lever.", "test", 1) == candidate
    assert calls == [("valid",)]


def test_source_check_requires_upward_movement_to_be_explained():
    assert not service._locally_valid_translation("The board goes up.", "Board चला जाता है।")
    assert service._locally_valid_translation("The board goes up.", "Board ऊपर जाता है।")
