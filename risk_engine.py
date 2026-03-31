from datetime import datetime
from database import (
    get_push_count,
    get_attempt_count,
    get_recent_results,
    get_user_profile,
)
from config import (
    MAX_PUSHES_PER_HOUR,
    MAX_ATTEMPTS_PER_5_MIN,
    CONSECUTIVE_TIMEOUTS_WARN,
    MIN_LOGINS_FOR_BASELINE,
    UNUSUAL_HOUR_START,
    UNUSUAL_HOUR_END,
    RISK_PROCEED_THRESHOLD,
    RISK_WARN_THRESHOLD,
)
import ml_model


def _hour_sigma(hour: int, profile: dict | None) -> tuple[float, float]:
    """
    Returns (hour_sigma, hour_deviation).
    hour_sigma: how many standard deviations from the user's normal login hour.
    Uses per-user baseline if available, falls back to global 7am-10pm window.
    """
    if profile and profile.get("mean_hour") is not None and profile.get("std_hour"):
        mean = profile["mean_hour"]
        std = profile["std_hour"]
        # Handle 24-hour wraparound (e.g. user logs in at 23 and 1)
        diff = abs(hour - mean)
        diff = min(diff, 24 - diff)
        sigma = diff / std
        return round(sigma, 2), round(diff, 2)

    # Global fallback
    if UNUSUAL_HOUR_END <= hour < UNUSUAL_HOUR_START:
        return 0.0, 0.0
    # Distance from nearest boundary
    dist = min(
        abs(hour - UNUSUAL_HOUR_END),
        abs(hour - UNUSUAL_HOUR_START),
        abs(hour + 24 - UNUSUAL_HOUR_START),
        abs(hour - UNUSUAL_HOUR_END + 24),
    )
    return round(min(dist / 2.0, 3.0), 2), float(dist)


async def assess_risk(user_id: str) -> dict:
    """
    Core risk assessment. Returns a result dict with:
      decision   : "BLOCK" | "WARN" | "PROCEED"
      message    : human-readable reason (empty for PROCEED)
      risk_score : 0.0–1.0
      explanation: plain-English breakdown
      method     : "rules" | "ml"
      signals    : raw signal values for logging
    """
    hour = datetime.now().hour

    # Gather signals concurrently (gather for efficiency)
    import asyncio
    push_count, attempt_count, recent_results, profile = await asyncio.gather(
        get_push_count(user_id, minutes=60),
        get_attempt_count(user_id, minutes=5),
        get_recent_results(user_id, limit=5),
        get_user_profile(user_id),
    )

    hour_sigma, hour_deviation = _hour_sigma(hour, profile)

    consecutive_timeouts = 0
    for r in recent_results:
        if r == "timeout":
            consecutive_timeouts += 1
        else:
            break

    recent_bad_rate = sum(1 for r in recent_results if r in ("deny", "timeout")) / max(len(recent_results), 1)
    is_new_user = profile is None or (profile.get("total_logins") or 0) < MIN_LOGINS_FOR_BASELINE

    signals = {
        "push_count_last_hour":  push_count,
        "attempts_last_5min":    attempt_count,
        "hour_of_day":           hour,
        "hour_sigma":            hour_sigma,
        "hour_deviation":        hour_deviation,
        "recent_bad_rate":       recent_bad_rate,
        "recent_results":        recent_results,
        "consecutive_timeouts":  consecutive_timeouts,
        "is_new_user":           is_new_user,
        "using_personal_baseline": profile is not None and profile.get("mean_hour") is not None,
        "profile":               profile,
    }

    # ── Hard overrides (always enforced) ──────────────────────────────────────
    if push_count >= MAX_PUSHES_PER_HOUR:
        return _result(
            "BLOCK",
            "Too many authentication requests detected in the past hour. Possible MFA fatigue attack.",
            1.0,
            f"MFA fatigue: {push_count} pushes in last 60 min (limit {MAX_PUSHES_PER_HOUR}).",
            "rules",
            signals,
        )

    if attempt_count >= MAX_ATTEMPTS_PER_5_MIN:
        return _result(
            "BLOCK",
            "Too many rapid login attempts. Possible brute force attack.",
            1.0,
            f"Brute force: {attempt_count} attempts in last 5 min (limit {MAX_ATTEMPTS_PER_5_MIN}).",
            "rules",
            signals,
        )

    # ── Risk score (ML or rule-based) ─────────────────────────────────────────
    risk_score, contributions = ml_model.score(signals)
    method = "ml" if ml_model.is_trained() else "rules"

    explanation = _format_explanation(contributions, signals)

    # ── Map score → decision ──────────────────────────────────────────────────
    if risk_score >= RISK_WARN_THRESHOLD:
        decision = "BLOCK"
        message = f"High-risk login detected. {explanation}"
    elif risk_score >= RISK_PROCEED_THRESHOLD:
        decision = "WARN"
        message = f"Unusual activity detected. {explanation} Only approve if this is you."
    else:
        decision = "PROCEED"
        message = ""

    # Consecutive timeouts override to WARN at minimum
    if consecutive_timeouts >= CONSECUTIVE_TIMEOUTS_WARN and decision == "PROCEED":
        decision = "WARN"
        message = "Multiple unanswered authentication requests. Verify this is you."

    return _result(decision, message, risk_score, explanation, method, signals)


def _result(
    decision: str,
    message: str,
    risk_score: float,
    explanation: str,
    method: str,
    signals: dict,
) -> dict:
    return {
        "decision": decision,
        "message": message,
        "risk_score": round(risk_score, 3),
        "explanation": explanation,
        "method": method,
        "signals": signals,
    }


def _format_explanation(contributions: list, signals: dict) -> str:
    """Turn feature contributions into a readable sentence."""
    if not contributions:
        return "No anomalous signals detected."

    # Filter to meaningful contributions (> 0.02)
    notable = [(name, weight, val) for name, weight, val in contributions if abs(weight) > 0.02]
    notable.sort(key=lambda x: -abs(x[1]))

    if not notable:
        return "Login pattern matches normal behaviour."

    parts = []
    label_map = {
        "push_count_last_hour":  lambda v: f"high push frequency ({int(v)}/hr)",
        "attempts_last_5min":    lambda v: f"rapid attempts ({int(v)} in 5 min)",
        "hour_sigma":            lambda v: f"unusual login hour ({signals['hour_of_day']}:00, {v:.1f}σ from normal)",
        "recent_bad_rate":       lambda v: f"recent deny/timeout rate ({int(v*100)}%)",
        "consecutive_timeouts":  lambda v: f"{int(v)} consecutive unanswered pushes",
        "is_new_user":           lambda v: "unrecognised user",
    }
    for name, weight, val in notable[:3]:
        if name in label_map:
            parts.append(label_map[name](val))

    return "Risk factors: " + "; ".join(parts) + "."
