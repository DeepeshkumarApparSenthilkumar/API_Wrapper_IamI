# I Am I — AI Authentication Wrapper

> **AI-powered security middleware that stops MFA fatigue attacks, brute force, and suspicious logins before they reach users' phones.**

Built as part of the AI R&D Internship at **I Am I Authentications Inc.**  
Author: **Deepesh Kumar Appar Senthilkumar**

---

## The Problem

In 2022, Uber was hacked using **MFA fatigue** — an attacker repeatedly triggered push notifications until a frustrated employee tapped *Approve*. No passwords were cracked. No systems were exploited. Just 50 push notifications and human fatigue.

**I Am I has zero intelligence between a login attempt and the push notification it sends.**  
Any request — legitimate or attacker — immediately triggers a push to the user's phone.

---

## The Solution

An AI wrapper that sits between your backend and the I Am I API. Every login attempt is analysed before it reaches the user's phone:

```
Client Backend  →  AI Wrapper  →  (maybe)  I Am I API  →  User's Phone
```

| Decision | Meaning | What happens |
|----------|---------|-------------|
| **PROCEED** | Clean login | Push notification sent normally |
| **WARN** | Unusual activity | Push sent with warning message: *"Only approve if this is you"* |
| **BLOCK** | Active attack | Push NOT sent. Request terminated. User's phone stays silent. |

---

## Features

### Security
- **MFA Fatigue Protection** — blocks after 5 pushes/hour (the Uber attack vector)
- **Brute Force Detection** — blocks after 3 rapid attempts in 5 minutes
- **ML Risk Scoring** — Isolation Forest model, continuous 0.0–1.0 risk score
- **Per-user behavioural baselines** — learns each user's normal login hour; a night-shift worker won't be flagged for logging in at 2am
- **Feedback loop** — deny/timeout responses update the user's trust score

### Infrastructure
- **Async throughout** — FastAPI + aiosqlite + httpx (non-blocking, production-grade)
- **API key enforcement** — `X-API-Key` header required on all endpoints
- **CORS + rate limiting** — SlowAPI protects the wrapper itself
- **WebSocket live feed** — real-time event streaming (no polling)
- **Webhook alerts** — POST to Slack/Teams on every BLOCK event

### Intelligence
- **Isolation Forest ML model** — trains on your historical login data, no labelled attacks needed
- **Plain-English explanations** — every decision includes a human-readable reason
- **Admin panel** — view config, user profiles, trigger model retraining in the dashboard

---

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Configure
cp .env.example .env
# Edit .env — set your IAMI_CLIENT_ID and change API_KEY

# 3. Run
python -m uvicorn ai_wrapper:app --reload

# 4. Open dashboard
# http://localhost:8000/dashboard
```

---

## Integration (2 lines of change)

**Before** (calling I Am I directly):
```python
response = requests.post("https://api.useiami.com/WebAuthenticate",
    json={"id_string": user.iami_uuid, "client_id": CLIENT_ID})
```

**After** (calling the AI Wrapper):
```python
response = requests.post("http://your-wrapper/authenticate",
    params={"user_id": user.email, "id_string": user.iami_uuid},
    headers={"X-API-Key": "your-api-key"})
# Response includes: status, risk_score, explanation, iami_result
```

---

## API Endpoints

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/` | Public | Service info + ML model status |
| GET | `/health` | Public | Health check |
| POST | `/authenticate` | Key | Main auth endpoint — AI decision + I Am I call |
| GET | `/stats` | Key | Aggregate statistics |
| GET | `/history/{user_id}` | Key | Per-user history + learned profile |
| GET | `/events` | Key | Last 100 events |
| GET | `/simulate/attack/{user_id}` | Key | Demo: MFA fatigue attack simulation |
| GET | `/admin/config` | Key | Current thresholds + ML status |
| POST | `/admin/train` | Key | Train Isolation Forest on historical data |
| GET | `/admin/profiles` | Key | All user profiles and baselines |
| WS | `/ws/events` | Public | Real-time event WebSocket stream |
| GET | `/dashboard` | Public | Live monitoring dashboard |

---

## Dashboard

A single-page live dashboard with three tabs:

**Live Monitor** — Real-time event feed with risk score bars, method badges (ML/Rules), SHAP-style explanations  
**Test & Simulate** — Manual auth testing + MFA fatigue attack simulation with live escalation  
**Admin** — Config viewer, ML model status, train button, per-user profile cards with trust scores

---

## Risk Engine

### Hard overrides (always enforced)
```
push_count_last_hour  >= 5  →  BLOCK  (MFA fatigue)
attempts_last_5min    >= 3  →  BLOCK  (brute force)
```

### ML risk score (0.0 → 1.0)
```
score < 0.30   →  PROCEED
score 0.30–0.65 → WARN
score > 0.65   →  BLOCK
```

### Features
| Feature | What it detects |
|---------|----------------|
| `push_count_last_hour` | Push notification frequency |
| `attempts_last_5min` | Login velocity |
| `hour_sigma` | Deviation from user's personal normal login hour |
| `recent_bad_rate` | Deny/timeout rate in last 5 results |
| `consecutive_timeouts` | Unanswered push streak |
| `is_new_user` | Unrecognised user flag |

---

## Configuration

All settings in `.env` — no code changes needed:

```env
IAMI_CLIENT_ID=your-client-id
DEMO_MODE=true                    # false = calls real I Am I API
API_KEY=change-this-secret        # Required on all API requests
WEBHOOK_URL=https://hooks.slack.com/...  # Optional: Slack alerts on BLOCK
MAX_PUSHES_PER_HOUR=5
MAX_ATTEMPTS_PER_5_MIN=3
RISK_PROCEED_THRESHOLD=0.30
RISK_WARN_THRESHOLD=0.65
MIN_LOGINS_FOR_BASELINE=5         # Logins needed for per-user baseline
```

---

## Testing

```bash
# Automated API test suite (37 tests)
python test_api_v2.py

# Playwright browser tests (16 tests, 4 screenshots)
python test_dashboard_v2.py
```

---

## Project Structure

```
iami-ai-wrapper/
├── .env.example          # Config template
├── config.py             # Loads .env into constants
├── database.py           # Async SQLite (aiosqlite) — events + user profiles
├── risk_engine.py        # Core AI decision logic
├── ml_model.py           # Isolation Forest model (train/score/explain)
├── iami_client.py        # Async I Am I API client (httpx)
├── ai_wrapper.py         # FastAPI app — all endpoints, middleware, WebSocket
├── static/
│   └── dashboard.html    # Live dashboard (pure HTML/CSS/JS)
├── requirements.txt
├── test_api_v2.py        # API test suite
├── DOCUMENTATION.md      # Full technical documentation & client KT
└── README.md
```

---

## Documentation

Full documentation including architecture, testing guide, API reference, client KT, and demo script:  
**[DOCUMENTATION.md](./DOCUMENTATION.md)**

---

## What This Is NOT

- Not a change to the I Am I mobile app
- Not collecting geolocation or device data
- Not replacing I Am I — it wraps around it
- Not production-hardened yet — this is a working proof of concept / internship project

---

## Roadmap

- **Phase 2:** Supervised ML (XGBoost), SHAP values, per-client threshold editor
- **Phase 3:** Redis counters for multi-server scale, webhook templates, user self-service confirmation
- **Phase 4:** Hosted SaaS, multi-tenant, SDK (Python/Node/Java)

---

*I Am I Authentications Inc. — AI R&D Internship — March 2026*  
*Built by Deepesh Kumar Appar Senthilkumar*
