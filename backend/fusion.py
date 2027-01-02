"""Final REAL / SUSPICIOUS / FAKE decision from the two main models.

Only FF++ EfficientNet-B4 (visual) and RawNet2 (audio) can affect the verdict.
The ResNet18 and log-mel baselines are shown for comparison and never used here.
The face-crop EfficientNet-B4 uses limits chosen on FF++ validation videos; see
ml/experiments/ffpp_b4_faces_2026-12-29.md. The other limits are the proposal's
preliminary values. Choose new values on validation data, never on test clips.

RawNet2 alone cannot give FAKE: room echo in real calls often makes it score real
speech as fake. See audio/experiments/rawnet2_call_conditions_2026-12-29.md.
For the same reason the voice of a video call is not checked at all: the picture
decides, and the reason always says that the voice was not checked.
"""
import math

RULE_VERSION = "fusion-rules-v4"
VISUAL_REAL_BELOW, VISUAL_FAKE_FROM = 0.35, 0.70
FACE_CROP_MODEL, FACE_CROP_FAKE_FROM = "ffpp-efficientnet-b4-faces", 0.584
AUDIO_REAL_BELOW, AUDIO_FAKE_FROM = 0.30, 0.65
NOT_CHECKED = "not_checked"  # left out on purpose, unlike a score that is missing
VISUAL_NAME, AUDIO_NAME = "EfficientNet-B4", "RawNet2"


def _channel(name, score, real_below, fake_from):
    if not isinstance(score, (int, float)) or isinstance(score, bool) or not math.isfinite(score) or not 0 <= score <= 1:
        return {"model": name, "score": None, "band": "unavailable"}
    band = "fake" if score >= fake_from else "real" if score < real_below else "borderline"
    return {"model": name, "score": score, "band": band, "real_below": real_below, "fake_from": fake_from}


def combine(result):
    """Return the final decision, or None when the video had too little evidence."""
    if result.get("status") != "complete":
        return None
    ffpp = (result.get("visual_models") or {}).get("ffpp") or {}
    audio = result.get("audio") or {}
    visual_score = ffpp.get("score") if ffpp.get("status") == "complete" else None
    main_audio = audio.get("status") == "complete" and str(audio.get("model_version", "")).startswith("rawnet2")
    fake_from = FACE_CROP_FAKE_FROM if ffpp.get("model_version") == FACE_CROP_MODEL else VISUAL_FAKE_FROM
    visual = _channel(VISUAL_NAME, visual_score, VISUAL_REAL_BELOW, fake_from)
    sound = _channel(AUDIO_NAME, audio.get("score") if main_audio else None, AUDIO_REAL_BELOW, AUDIO_FAKE_FROM)
    voice_skipped = audio.get("status") == NOT_CHECKED
    if voice_skipped:
        sound["band"] = NOT_CHECKED
    channels = (visual,) if voice_skipped else (visual, sound)
    fake = [item["model"] for item in channels if item["band"] == "fake"]
    missing = [item["model"] for item in channels if item["band"] == "unavailable"]
    unsure = [item["model"] for item in channels if item["band"] == "borderline"]
    if visual["band"] == "fake":
        verdict, reason = "FAKE", f"{' and '.join(fake)} found a strong fake signal."
    elif fake:
        verdict, reason = "SUSPICIOUS", f"{AUDIO_NAME} found a strong fake signal in the voice. It can also flag real calls, so a person should review this video."
    elif missing:
        verdict, reason = "SUSPICIOUS", f"No {' or '.join(missing)} score, so the video cannot be cleared as real."
    elif unsure:
        verdict, reason = "SUSPICIOUS", f"{' and '.join(unsure)} gave a borderline score. A person should review this video."
    else:
        verdict, reason = "REAL", f"{VISUAL_NAME} gave a low fake signal." if voice_skipped else "Both main models gave a low fake signal."
    if voice_skipped:
        reason += " Video check only: the voice was not checked."
    return {"verdict": verdict, "reason": reason, "visual": visual, "audio": sound,
            "rule_version": RULE_VERSION, "calibrated": False}
