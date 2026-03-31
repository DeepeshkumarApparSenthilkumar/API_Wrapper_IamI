"""
Isolation Forest ML model for risk scoring.
Falls back gracefully if scikit-learn is not available.
"""

import os
import pickle
from config import MODEL_PATH

try:
    import numpy as np
    from sklearn.ensemble import IsolationForest
    from sklearn.preprocessing import StandardScaler
    ML_AVAILABLE = True
except ImportError:
    ML_AVAILABLE = False

# Feature names — order must match extract_features()
FEATURE_NAMES = [
    "push_count_last_hour",
    "attempts_last_5min",
    "hour_sigma",
    "recent_bad_rate",
    "consecutive_timeouts",
    "is_new_user",
]

_model: "IsolationForest | None" = None
_scaler: "StandardScaler | None" = None
_trained = False
_training_size = 0


def is_trained() -> bool:
    return _trained and ML_AVAILABLE


def get_model_info() -> dict:
    return {
        "ml_available": ML_AVAILABLE,
        "trained": _trained,
        "training_samples": _training_size,
        "model_path": MODEL_PATH,
        "model_exists_on_disk": os.path.exists(MODEL_PATH),
        "features": FEATURE_NAMES,
    }


def extract_features(signals: dict) -> list:
    """Convert a signals dict into a flat feature vector."""
    return [
        signals.get("push_count_last_hour", 0),
        signals.get("attempts_last_5min", 0),
        signals.get("hour_sigma", 0.0),
        signals.get("recent_bad_rate", 0.0),
        signals.get("consecutive_timeouts", 0),
        1.0 if signals.get("is_new_user", False) else 0.0,
    ]


def score(signals: dict) -> tuple[float, list]:
    """
    Returns (risk_score, feature_contributions).
    risk_score: 0.0 (clean) → 1.0 (high risk)
    feature_contributions: list of (name, weight, value) tuples
    """
    if not is_trained():
        return _rule_score(signals)

    features = extract_features(signals)
    X = np.array([features])
    X_scaled = _scaler.transform(X)

    # decision_function: negative = anomalous, positive = normal
    raw = _model.decision_function(X_scaled)[0]

    # Normalize to 0–1: typical range is roughly -0.5 to 0.5
    risk = float(1.0 - (raw + 0.5))
    risk = max(0.0, min(1.0, risk))

    # Feature contribution: perturb each feature, measure score change
    contributions = []
    for i, name in enumerate(FEATURE_NAMES):
        perturbed = X_scaled.copy()
        perturbed[0, i] = 0.0  # zero out feature
        perturbed_raw = _model.decision_function(perturbed)[0]
        perturbed_risk = float(1.0 - (perturbed_raw + 0.5))
        perturbed_risk = max(0.0, min(1.0, perturbed_risk))
        contribution = risk - perturbed_risk
        contributions.append((name, round(contribution, 3), features[i]))

    return risk, contributions


def _rule_score(signals: dict) -> tuple[float, list]:
    """Weighted rule-based score when no ML model is available."""
    weights = {
        "push_count_last_hour": (0.35, 5),
        "attempts_last_5min":   (0.30, 3),
        "hour_sigma":           (0.20, 2.5),
        "recent_bad_rate":      (0.10, 1.0),
        "is_new_user":          (0.05, 1.0),
    }
    total_score = 0.0
    contributions = []
    for name, (weight, max_val) in weights.items():
        val = float(signals.get(name, 0))
        normed = min(val / max_val, 1.0)
        contrib = weight * normed
        total_score += contrib
        contributions.append((name, round(contrib, 3), val))
    return round(min(total_score, 1.0), 3), contributions


def train(events: list) -> dict:
    """
    Train (or retrain) the Isolation Forest on historical auth events.
    events: list of dicts from get_all_events_for_training()
    Returns training summary.
    """
    global _model, _scaler, _trained, _training_size

    if not ML_AVAILABLE:
        return {"success": False, "error": "scikit-learn not installed"}

    if len(events) < 20:
        return {"success": False, "error": f"Need at least 20 events, have {len(events)}"}

    # Build feature matrix from historical events
    rows = []
    for e in events:
        hour_sigma = 0.0
        if e.get("hour_deviation") is not None:
            # Approximate sigma using stored deviation
            hour_sigma = min(e["hour_deviation"] / 2.0, 3.0)

        bad_outcomes = ("deny", "timeout")
        rows.append([
            e.get("push_count_last_hour", 0),
            e.get("attempts_last_5min", 0),
            hour_sigma,
            1.0 if e.get("iami_result") in bad_outcomes else 0.0,
            0,   # consecutive_timeouts not stored per-event, default 0
            0,   # is_new_user — training data assumed established users
        ])

    X = np.array(rows, dtype=float)

    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    model = IsolationForest(
        n_estimators=200,
        contamination=0.1,
        random_state=42,
        n_jobs=-1,
    )
    model.fit(X_scaled)

    _model = model
    _scaler = scaler
    _trained = True
    _training_size = len(rows)

    # Persist
    with open(MODEL_PATH, "wb") as f:
        pickle.dump({"model": model, "scaler": scaler, "size": len(rows)}, f)

    return {
        "success": True,
        "samples_trained": len(rows),
        "features": FEATURE_NAMES,
        "contamination": 0.1,
        "n_estimators": 200,
    }


def load_model():
    """Load persisted model from disk at startup."""
    global _model, _scaler, _trained, _training_size
    if not ML_AVAILABLE or not os.path.exists(MODEL_PATH):
        return
    try:
        with open(MODEL_PATH, "rb") as f:
            data = pickle.load(f)
        _model = data["model"]
        _scaler = data["scaler"]
        _training_size = data.get("size", 0)
        _trained = True
    except Exception:
        _trained = False


# Auto-load at import
load_model()
