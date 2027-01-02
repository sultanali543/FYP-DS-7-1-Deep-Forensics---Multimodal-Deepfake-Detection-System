import pytest

from backend.fusion import combine


def result(visual, audio, baseline=0.99, status="complete", audio_model="rawnet2-test"):
    def model(score, **extra):
        return {"status": "complete" if score is not None else "unavailable", "score": score, **extra}
    return {"status": status, "visual": {"score": baseline, "verdict": "FAKE"},
            "visual_models": {"baseline": model(baseline), "ffpp": model(visual)},
            "audio": model(audio, model_version=audio_model)}


@pytest.mark.parametrize("visual,audio,verdict", [
    (0.10, 0.10, "REAL"), (0.3499, 0.2999, "REAL"),
    (0.35, 0.10, "SUSPICIOUS"), (0.10, 0.30, "SUSPICIOUS"), (0.69, 0.64, "SUSPICIOUS"),
    (0.70, 0.10, "FAKE"), (0.10, 0.65, "SUSPICIOUS"), (0.40, 0.99, "SUSPICIOUS"), (0.90, 0.90, "FAKE"), (0.90, None, "FAKE"), (None, 0.90, "SUSPICIOUS"),
    (0.10, None, "SUSPICIOUS"), (None, 0.10, "SUSPICIOUS"), (None, None, "SUSPICIOUS"),
    (float("nan"), 0.10, "SUSPICIOUS"), (0.10, 1.5, "SUSPICIOUS"),
])
def test_decision_rules(visual, audio, verdict):
    assert combine(result(visual, audio))["verdict"] == verdict


@pytest.mark.parametrize("visual,verdict", [(0.3499, "REAL"), (0.35, "SUSPICIOUS"), (0.5839, "SUSPICIOUS"), (0.584, "FAKE")])
def test_face_crop_model_uses_its_validation_limit(visual, verdict):
    value = result(visual, 0.10)
    value["visual_models"]["ffpp"]["model_version"] = "ffpp-efficientnet-b4-faces"
    assert combine(value)["verdict"] == verdict


def test_reason_names_the_audio_model_when_only_the_voice_looks_fake():
    assert combine(result(0.03, 0.99))["reason"].startswith("RawNet2 found a strong fake signal in the voice.")
    assert combine(result(0.90, 0.99))["reason"] == "EfficientNet-B4 and RawNet2 found a strong fake signal."


def test_visual_baseline_never_changes_the_verdict():
    decisions = [combine(result(0.10, 0.10, baseline=score)) for score in (0.0, 0.5, 1.0)]
    assert decisions[0] == decisions[1] == decisions[2]
    assert decisions[0]["verdict"] == "REAL"


def test_audio_baseline_score_is_not_used():
    decision = combine(result(0.10, 0.99, audio_model="audio-asv19la-baseline"))
    assert decision["audio"]["band"] == "unavailable" and decision["verdict"] == "SUSPICIOUS"


def test_insufficient_or_failed_video_gets_no_verdict():
    assert combine(result(0.10, 0.10, status="insufficient_evidence")) is None
    assert combine({"status": "failed", "error": "bad file"}) is None


@pytest.mark.parametrize("visual,verdict", [(0.03, "REAL"), (0.35, "SUSPICIOUS"), (0.584, "FAKE"), (None, "SUSPICIOUS")])
def test_video_call_is_decided_by_the_picture_and_says_so(visual, verdict):
    value = result(visual, None)
    value["visual_models"]["ffpp"]["model_version"] = "ffpp-efficientnet-b4-faces"
    value["audio"] = {"status": "not_checked", "score": None}
    decision = combine(value)
    assert decision["verdict"] == verdict and decision["audio"]["band"] == "not_checked"
    assert decision["reason"].endswith("Video check only: the voice was not checked.")


def test_wav2vec_voice_model_is_used_and_named():
    version = "antideepfake-w2v-large-test"
    assert combine(result(0.10, 0.10, audio_model=version))["verdict"] == "REAL"
    decision = combine(result(0.10, 0.99, audio_model=version))
    assert decision["verdict"] == "SUSPICIOUS" and decision["audio"]["model"] == "Wav2Vec2"
    assert decision["reason"].startswith("Wav2Vec2 found a strong fake signal in the voice.")
