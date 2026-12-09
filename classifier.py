"""Loads the trained model and returns a risk result. Raw text never leaves this machine."""
import os
import joblib
from redaction import redact
from scam_rules import find_flags

_MODEL_PATH = os.path.join(os.path.dirname(__file__), "models", "scam_classifier.joblib")
_model = joblib.load(_MODEL_PATH) if os.path.exists(_MODEL_PATH) else None


def analyze(text: str) -> dict:
    clean = redact(text)
    flags = find_flags(text)
    prob = float(_model.predict_proba([clean])[0][1]) if _model else 0.0
    # Blend ML probability with rule evidence so obvious cases are not missed.
    score = min(1.0, 0.75 * prob + 0.08 * len(flags))
    level = "HIGH" if score >= 0.65 else "MEDIUM" if score >= 0.35 else "LOW"
    return {"redacted_text": clean, "ml_probability": round(prob, 3),
            "red_flags": flags, "risk_score": round(score, 3), "risk_level": level}
