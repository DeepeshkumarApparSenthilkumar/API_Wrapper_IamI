import asyncio
import time
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional

import httpx
from fastapi import (
    FastAPI, HTTPException, Request, Security, WebSocket, WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.security import APIKeyHeader
from fastapi.staticfiles import StaticFiles
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from config import (
    API_KEY, CORS_ORIGINS, DEMO_MODE, WEBHOOK_URL,
)
from database import (
    get_all_events, get_all_events_for_training, get_all_profiles,
    get_stats, get_user_events, get_user_profile, init_db, log_event,
    update_event_result, upsert_user_profile,
)
from iami_client import call_web_authenticate
from risk_engine import assess_risk
import ml_model

# ── WebSocket connection manager ──────────────────────────────────────────────

class ConnectionManager:
    def __init__(self):
        self._connections: list[WebSocket] = []

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self._connections.append(ws)

    def disconnect(self, ws: WebSocket):
        if ws in self._connections:
            self._connections.remove(ws)

    async def broadcast(self, data: dict):
        dead = []
        for ws in self._connections:
            try:
                await ws.send_json(data)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)


ws_manager = ConnectionManager()

# ── Lifecycle ─────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield

# ── Rate limiter (no default_limits — avoids conflicts on routes without Request) ──

limiter = Limiter(key_func=get_remote_address)

# ── App ───────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="I Am I AI Authentication Wrapper",
    description="AI-powered wrapper with ML risk scoring, per-user baselines, and real-time WebSocket events",
    version="2.0.0",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="static"), name="static")

# ── API key middleware (proper async decorator) ───────────────────────────────

_PUBLIC_PATHS = {"/", "/health", "/dashboard", "/docs", "/openapi.json", "/redoc"}


@app.middleware("http")
async def api_key_middleware(request: Request, call_next):
    path = request.url.path
    # Allow public paths and WebSocket upgrades through without a key
    if path in _PUBLIC_PATHS or path.startswith("/ws") or path.startswith("/static"):
        return await call_next(request)
    if request.headers.get("X-API-Key") != API_KEY:
        return JSONResponse(
            status_code=403,
            content={"detail": "Invalid or missing X-API-Key header"},
        )
    return await call_next(request)

# ── Webhook ───────────────────────────────────────────────────────────────────

async def _send_webhook(event_type: str, payload: dict):
    if not WEBHOOK_URL:
        return
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            await client.post(WEBHOOK_URL, json={
                "type": event_type,
                "timestamp": datetime.now().isoformat(),
                "payload": payload,
            })
    except Exception:
        pass

# ── Public endpoints ──────────────────────────────────────────────────────────

@app.get("/")
async def home():
    return {
        "service": "I Am I AI Authentication Wrapper",
        "version": "2.0.0",
        "built_by": "Deepesh Kumar Appar Senthilkumar",
        "company": "I Am I Authentications Inc.",
        "status": "running",
        "demo_mode": DEMO_MODE,
        "ml_model": ml_model.get_model_info(),
        "description": "AI-powered wrapper with ML risk scoring, per-user baselines, and real-time WebSocket events",
    }


@app.get("/health")
async def health():
    return {"status": "ok", "timestamp": datetime.now().isoformat()}


@app.get("/dashboard", response_class=HTMLResponse, include_in_schema=False)
async def dashboard():
    with open("static/dashboard.html", "r", encoding="utf-8") as f:
        return f.read()

# ── Core API ──────────────────────────────────────────────────────────────────

@app.post("/authenticate")
@limiter.limit("60/minute")
async def authenticate(request: Request, user_id: str, id_string: str):
    result = await assess_risk(user_id)

    decision    = result["decision"]
    message     = result["message"]
    risk_score  = result["risk_score"]
    explanation = result["explanation"]
    method      = result["method"]
    signals     = result["signals"]

    block_reason = message if decision == "BLOCK" else None
    warn_reason  = message if decision == "WARN"  else None
    now = datetime.now().isoformat(timespec="seconds")

    event_id = await log_event(
        user_id=user_id,
        id_string=id_string,
        decision=decision,
        block_reason=block_reason,
        warn_reason=warn_reason,
        iami_called=False,
        push_count_last_hour=signals["push_count_last_hour"],
        attempts_last_5min=signals["attempts_last_5min"],
        risk_score=risk_score,
        hour_deviation=signals.get("hour_deviation"),
        explanation=explanation,
        method=method,
    )

    iami_result = None

    if decision == "BLOCK":
        response = {
            "status": "BLOCKED",
            "reason": message,
            "risk_score": risk_score,
            "explanation": explanation,
            "method": method,
            "iami_called": False,
            "action": "Request terminated before reaching I Am I. No push notification sent.",
            "timestamp": now,
        }
        asyncio.create_task(_send_webhook("BLOCK", {
            "user_id": user_id, "reason": message, "risk_score": risk_score,
        }))
    else:
        iami_result = await call_web_authenticate(
            id_string=id_string,
            message=message if decision == "WARN" else None,
        )
        await update_event_result(event_id, iami_result)
        await upsert_user_profile(user_id, iami_result)

        if decision == "WARN":
            response = {
                "status": "WARNING",
                "warning_message": message,
                "risk_score": risk_score,
                "explanation": explanation,
                "method": method,
                "iami_called": True,
                "iami_result": iami_result,
                "push_notification_modified": True,
                "timestamp": now,
            }
        else:
            response = {
                "status": "PROCEEDED",
                "risk_score": risk_score,
                "explanation": explanation,
                "method": method,
                "iami_called": True,
                "iami_result": iami_result,
                "note": "Clean login. No risk detected.",
                "timestamp": now,
            }

    asyncio.create_task(ws_manager.broadcast({
        "type": "auth_event",
        "event": {
            "id": event_id,
            "user_id": user_id,
            "decision": decision,
            "risk_score": risk_score,
            "iami_result": iami_result,
            "iami_called": decision != "BLOCK",
            "explanation": explanation,
            "method": method,
            "timestamp": now,
        },
    }))

    return response


@app.get("/stats")
async def stats():
    s = await get_stats()
    total   = s["total"]
    blocked = s["blocked"]
    return {
        "total_requests": total,
        "blocked": blocked,
        "warned": s["warned"],
        "proceeded": s["proceeded"],
        "active_users": s["active_users"],
        "block_rate_percent": round(blocked / total * 100, 1) if total else 0.0,
        "iami_calls_saved": blocked,
        "avg_risk_score": s["avg_risk_score"],
        "attacks_detected": {
            "mfa_fatigue": s["mfa_fatigue"],
            "brute_force": s["brute_force"],
        },
    }


@app.get("/history/{user_id}")
async def user_history(user_id: str):
    events  = await get_user_events(user_id)
    profile = await get_user_profile(user_id)
    return {
        "user_id": user_id,
        "profile": profile,
        "total_attempts": len(events),
        "blocked":   sum(1 for e in events if e["decision"] == "BLOCK"),
        "warned":    sum(1 for e in events if e["decision"] == "WARN"),
        "proceeded": sum(1 for e in events if e["decision"] == "PROCEED"),
        "history": events,
    }


@app.get("/events")
async def events():
    return {"events": await get_all_events(limit=100)}


@app.get("/simulate/attack/{user_id}")
@limiter.limit("10/minute")
async def simulate_attack(request: Request, user_id: str):
    """Simulates an MFA fatigue attack — 8 rapid requests (demo)."""
    sim_id  = f"sim-{user_id}-{int(time.time())}"
    results = []

    for attempt in range(1, 9):
        r        = await assess_risk(user_id)
        decision = r["decision"]
        message  = r["message"]
        signals  = r["signals"]

        event_id = await log_event(
            user_id=user_id,
            id_string=sim_id,
            decision=decision,
            block_reason=message if decision == "BLOCK" else None,
            warn_reason=message  if decision == "WARN"  else None,
            push_count_last_hour=signals["push_count_last_hour"],
            attempts_last_5min=signals["attempts_last_5min"],
            risk_score=r["risk_score"],
            hour_deviation=signals.get("hour_deviation"),
            explanation=r["explanation"],
            method=r["method"],
        )

        entry = {"attempt": attempt, "decision": decision, "risk_score": r["risk_score"]}

        if decision == "BLOCK":
            entry["reason"] = message
        else:
            await asyncio.sleep(0.05)
            iami_result = await call_web_authenticate(sim_id, message=message or None)
            await update_event_result(event_id, iami_result)
            await upsert_user_profile(user_id, iami_result)
            entry["iami_result"] = iami_result
            if decision == "WARN":
                entry["warning"] = message

        asyncio.create_task(ws_manager.broadcast({
            "type": "auth_event",
            "event": {
                "id": event_id,
                "user_id": user_id,
                "decision": decision,
                "risk_score": r["risk_score"],
                "iami_result": entry.get("iami_result"),
                "iami_called": decision != "BLOCK",
                "explanation": r["explanation"],
                "method": r["method"],
                "timestamp": datetime.now().isoformat(timespec="seconds"),
            },
        }))
        results.append(entry)

    blocked_count = sum(1 for r in results if r["decision"] == "BLOCK")
    return {
        "simulation": "MFA Fatigue Attack",
        "target_user": user_id,
        "requests_sent": 8,
        "results": results,
        "summary": (
            f"AI blocked {blocked_count} of 8 requests. "
            f"{8 - blocked_count} push notifications sent vs 8 without AI."
        ),
    }

# ── Admin ─────────────────────────────────────────────────────────────────────

@app.get("/admin/config")
async def admin_config():
    from config import (
        MAX_PUSHES_PER_HOUR, MAX_ATTEMPTS_PER_5_MIN,
        UNUSUAL_HOUR_START, UNUSUAL_HOUR_END,
        RISK_PROCEED_THRESHOLD, RISK_WARN_THRESHOLD,
        MIN_LOGINS_FOR_BASELINE, CONSECUTIVE_TIMEOUTS_WARN,
    )
    return {
        "thresholds": {
            "MAX_PUSHES_PER_HOUR":       MAX_PUSHES_PER_HOUR,
            "MAX_ATTEMPTS_PER_5_MIN":    MAX_ATTEMPTS_PER_5_MIN,
            "UNUSUAL_HOUR_START":        UNUSUAL_HOUR_START,
            "UNUSUAL_HOUR_END":          UNUSUAL_HOUR_END,
            "RISK_PROCEED_THRESHOLD":    RISK_PROCEED_THRESHOLD,
            "RISK_WARN_THRESHOLD":       RISK_WARN_THRESHOLD,
            "MIN_LOGINS_FOR_BASELINE":   MIN_LOGINS_FOR_BASELINE,
            "CONSECUTIVE_TIMEOUTS_WARN": CONSECUTIVE_TIMEOUTS_WARN,
        },
        "demo_mode":           DEMO_MODE,
        "webhook_configured":  bool(WEBHOOK_URL),
        "ml_model":            ml_model.get_model_info(),
    }


@app.post("/admin/train")
async def admin_train():
    events = await get_all_events_for_training()
    result = ml_model.train(events)
    if result["success"]:
        asyncio.create_task(ws_manager.broadcast({
            "type": "model_trained",
            "info": ml_model.get_model_info(),
        }))
    return result


@app.get("/admin/model")
async def admin_model():
    return ml_model.get_model_info()


@app.get("/admin/profiles")
async def admin_profiles():
    return {"profiles": await get_all_profiles()}

# ── WebSocket ─────────────────────────────────────────────────────────────────

@app.websocket("/ws/events")
async def ws_events(websocket: WebSocket):
    await ws_manager.connect(websocket)
    try:
        s = await get_stats()
        await websocket.send_json({"type": "stats", "stats": s})
    except Exception:
        pass
    try:
        while True:
            data = await asyncio.wait_for(websocket.receive_text(), timeout=30)
            if data == "ping":
                await websocket.send_json({"type": "pong"})
    except (WebSocketDisconnect, asyncio.TimeoutError, Exception):
        ws_manager.disconnect(websocket)
