# I Am I AI Authentication Wrapper
## Complete Documentation, Testing Guide & Client Knowledge Transfer

**Product:** AI-powered security layer for I Am I MFA  
**Version:** 2.0.0  
**Built by:** Deepesh Kumar Appar Senthilkumar — AI R&D Intern, I Am I Authentications Inc.  
**Date:** March 2026

---

## TABLE OF CONTENTS

1. [What This Product Does (Plain English)](#1-what-this-product-does)
2. [The Problem It Solves](#2-the-problem-it-solves)
3. [System Architecture](#3-system-architecture)
4. [How the AI Risk Engine Works](#4-how-the-ai-risk-engine-works)
5. [File-by-File Explanation](#5-file-by-file-explanation)
6. [Setup & Installation](#6-setup--installation)
7. [Configuration Guide](#7-configuration-guide)
8. [API Reference](#8-api-reference)
9. [How to Test the Application](#9-how-to-test-the-application)
10. [Dashboard Walkthrough](#10-dashboard-walkthrough)
11. [Client Knowledge Transfer (KT)](#11-client-knowledge-transfer-kt)
12. [Demo Script for Stakeholders](#12-demo-script-for-stakeholders)
13. [Troubleshooting](#13-troubleshooting)
14. [Roadmap](#14-roadmap)

---

## 1. What This Product Does

**One sentence:** An AI layer that sits between your website and the I Am I MFA API and decides — before sending a push notification to a user's phone — whether that login attempt looks safe, suspicious, or like an active attack.

**Three outcomes every login attempt gets:**

| Decision | Meaning | What happens |
|----------|---------|-------------|
| **PROCEED** | Clean login, no risk detected | Push notification sent normally |
| **WARN** | Something looks unusual | Push notification sent WITH a custom warning message |
| **BLOCK** | Active attack detected | Push notification NOT sent at all. Request terminated. |

---

## 2. The Problem It Solves

### The Uber Hack (2022) — Why This Exists

In 2022, Uber was hacked using **MFA fatigue**. The attacker did not break any encryption or steal any password. They simply:

1. Got hold of a valid username and password (from a previous data breach)
2. Triggered the I Am I push notification repeatedly — 50+ times
3. The legitimate user, frustrated by the constant notifications, eventually tapped **Approve** just to make it stop
4. The attacker was in.

**Without the AI Wrapper:**
```
Attacker fires 50 requests → 50 push notifications hit the user's phone → User approves out of fatigue → Hacked
```

**With the AI Wrapper:**
```
Attacker fires 50 requests →
  Requests 1–2: PROCEED (normal)
  Requests 3–4: WARN ("Unusual activity detected")
  Request 5+: BLOCK (never reaches I Am I, user's phone stays silent)
```

### Other attacks this stops

| Attack | Without Wrapper | With Wrapper |
|--------|----------------|-------------|
| MFA Fatigue | 50 push notifications, user may approve | Blocked after 5 pushes per hour |
| Brute Force | Endless push notifications trigger | Blocked after 3 attempts in 5 minutes |
| Account Takeover at 3am | Push sent, no context given | Push sent WITH warning: "Login outside your normal hours" |
| Stolen credentials from breach | Push sent as normal | If user has recent timeouts/denies: WARN with context |

---

## 3. System Architecture

```
┌──────────────────────────────────────────────────────────────────┐
│                      FULL SYSTEM FLOW                            │
└──────────────────────────────────────────────────────────────────┘

┌────────────┐    login      ┌─────────────────────────────────────┐
│  End User  │ ───────────►  │   Client Website / Portal           │
│ (Browser)  │               │   (Company using I Am I MFA)        │
└────────────┘               └────────────────┬────────────────────┘
                                              │
                                              │ POST /authenticate
                                              │ {user_id, id_string}
                                              │ X-API-Key: [key]
                                              ▼
                             ┌─────────────────────────────────────┐
                             │      AI WRAPPER SERVICE  v2.0       │
                             │                                     │
                             │  Step 1: Check hard-block rules     │
                             │    • >5 pushes/hr?  → BLOCK         │
                             │    • >3 attempts/5min? → BLOCK      │
                             │                                     │
                             │  Step 2: Compute risk score (0–1)   │
                             │    • ML model (Isolation Forest)    │
                             │    • OR rule-based fallback         │
                             │    • Features: push freq, velocity, │
                             │      hour deviation from baseline,  │
                             │      recent deny/timeout rate       │
                             │                                     │
                             │  Step 3: Make decision              │
                             │    score < 0.30  → PROCEED          │
                             │    score 0.30–0.65 → WARN           │
                             │    score > 0.65  → BLOCK            │
                             │                                     │
                             │  Step 4: Log to SQLite              │
                             │  Step 5: Broadcast via WebSocket    │
                             └───────────┬────────────┬────────────┘
                                         │            │
                              BLOCK ─────┘            └──── WARN / PROCEED
                                         │            │
                                         ✗            ▼
                                                ┌──────────────────┐
                                                │  I Am I API      │
                                                │  /WebAuthenticate│
                                                │  (± warning msg) │
                                                └────────┬─────────┘
                                                         │
                                                         ▼
                                                ┌──────────────────┐
                                                │  User's Phone    │
                                                │  ✅ Approve      │
                                                │  ❌ Deny         │
                                                └────────┬─────────┘
                                                         │
                                                         ▼
                                                ┌──────────────────┐
                                                │  AI Wrapper:     │
                                                │  Log result,     │
                                                │  Update profile, │
                                                │  Return to client│
                                                └──────────────────┘
```

### Technology Stack

| Layer | Technology | Why |
|-------|-----------|-----|
| API Framework | FastAPI (Python) | Async, fast, auto-generates Swagger docs |
| Database | SQLite + aiosqlite | Zero-config, async, built into Python |
| ML Model | Isolation Forest (scikit-learn) | Unsupervised anomaly detection — no labelled attack data needed |
| HTTP Client | httpx (async) | Non-blocking calls to I Am I API |
| Live Updates | WebSocket | Real-time event push to dashboard |
| Rate Limiting | SlowAPI | Prevents wrapper itself from being abused |
| Config | python-dotenv | Environment-based config, no hardcoded secrets |

---

## 4. How the AI Risk Engine Works

### Two-layer protection

#### Layer 1: Hard Overrides (always enforced, no ML needed)

These are absolute rules that fire regardless of anything else:

```
Rule 1 — MFA Fatigue Detection
  IF push_count_last_60_minutes >= 5
  THEN → BLOCK
  REASON: "Too many authentication requests. Possible MFA fatigue attack."

Rule 2 — Brute Force Detection  
  IF login_attempts_last_5_minutes >= 3
  THEN → BLOCK
  REASON: "Too many rapid login attempts. Possible brute force attack."
```

These two rules protect against the most dangerous attacks. They cannot be bypassed by any ML score.

#### Layer 2: ML Risk Score (0.0 → 1.0)

Once hard overrides pass, the system computes a continuous risk score using 6 features:

| Feature | What it measures | Example |
|---------|-----------------|---------|
| `push_count_last_hour` | How many pushes this user got recently | 3 in last hour = elevated |
| `attempts_last_5min` | How fast login attempts are coming | 2 in 5 min = suspicious |
| `hour_sigma` | How many standard deviations the current hour is from this user's personal normal login time | User normally logs in at 9am, this login is at 2am = 3.5σ |
| `recent_bad_rate` | % of last 5 I Am I responses that were deny or timeout | 3 of 5 = 60% bad rate |
| `consecutive_timeouts` | How many unanswered push notifications in a row | 2 consecutive = suspicious |
| `is_new_user` | Is this a user we've never seen before? | First login ever = slight risk |

**Score → Decision mapping:**

```
0.00 ──────── 0.30 ──────── 0.65 ──────── 1.00
     PROCEED       WARN          BLOCK
```

### Per-User Baselines (what makes this smarter than simple rules)

After a user has logged in 5+ times, the system learns their **personal** login hour distribution:

```
User: sarah@company.com
Typical logins: 8:30am, 9:00am, 8:45am, 9:15am, 8:55am
→ mean_hour = 8.9, std_hour = 0.25 hours

Login attempt at 9:00am → hour_sigma = (9.0 - 8.9) / 0.25 = 0.4σ → NORMAL
Login attempt at 2:00am → hour_sigma = (2.0 - 8.9) / 0.25 = 27.6σ → VERY UNUSUAL → WARN/BLOCK
```

```
User: nightshift_bob@company.com
Typical logins: 10:00pm, 10:30pm, 11:00pm, 10:15pm, 10:45pm
→ mean_hour = 22.5, std_hour = 0.35

Login attempt at 10:30pm → NORMAL (not flagged, even though it's "night")
```

Global rules would flag both Sarah and Bob for an 11pm login. Per-user baselines only flag Sarah.

### How the ML Model is Trained

The Isolation Forest algorithm:
1. Is **unsupervised** — it does not need labelled attack data
2. Trains on all historical login events in the database
3. Learns what "normal" looks like from your actual data
4. Flags anything that deviates significantly from normal patterns
5. Can be retrained anytime via `/admin/train` as more data accumulates

The model auto-loads from `model.pkl` on every server restart.

---

## 5. File-by-File Explanation

```
iami-ai-wrapper/
│
├── .env                 ← All configuration (API keys, thresholds, paths)
├── .env.example         ← Template to copy for setup
│
├── config.py            ← Loads .env values into Python constants
│                           Import this anywhere you need a setting
│
├── database.py          ← All SQLite operations (async with aiosqlite)
│                           Tables: auth_events, user_profiles
│                           Functions: log_event, get_stats, get_user_profile, etc.
│
├── risk_engine.py       ← THE BRAIN — assess_risk(user_id)
│                           Gathers signals, calls ML model, returns decision
│
├── ml_model.py          ← Isolation Forest wrapper
│                           train(), score(), explain()
│                           Falls back to rule-based if sklearn unavailable
│
├── iami_client.py       ← Async HTTP client for I Am I /WebAuthenticate
│                           Demo mode: simulates 70% grant / 20% deny / 10% timeout
│
├── ai_wrapper.py        ← FastAPI application — all endpoints, middleware, WebSocket
│                           Entry point for uvicorn
│
├── static/
│   └── dashboard.html   ← Single-page live dashboard (pure HTML/CSS/JS)
│                           WebSocket connection, risk score bars, admin panel
│
├── requirements.txt     ← Python dependencies
├── model.pkl            ← Saved ML model (created after first /admin/train)
├── iami_events.db       ← SQLite database (created on first run)
│
├── test_api_v2.py       ← Automated API test suite (37 tests)
└── test_dashboard_v2.py ← Playwright browser test suite (16 tests)
```

---

## 6. Setup & Installation

### Prerequisites
- Python 3.9 or higher (tested on 3.14)
- pip

### Step 1: Install dependencies

```bash
cd iami-ai-wrapper
pip install -r requirements.txt
```

### Step 2: Configure environment

```bash
# Copy the template
cp .env.example .env

# Open .env and set:
# IAMI_CLIENT_ID = your real client ID from I Am I dashboard
# API_KEY = a strong random secret key
# DEMO_MODE = true (for testing) or false (for production)
```

### Step 3: Run the server

```bash
python -m uvicorn ai_wrapper:app --reload
```

You should see:
```
INFO:     Application startup complete.
INFO:     Uvicorn running on http://127.0.0.1:8000
```

### Step 4: Open the dashboard

```
http://localhost:8000/dashboard
```

### Step 5: Verify everything works

```bash
# Should return {"status":"ok"}
curl http://localhost:8000/health

# Should return service info
curl http://localhost:8000/

# Should return 403 (API key enforced)
curl http://localhost:8000/stats

# Should return stats (key provided)
curl -H "X-API-Key: iami-dev-key-changeme" http://localhost:8000/stats
```

---

## 7. Configuration Guide

All settings live in `.env`. You never need to edit Python files to change behaviour.

| Variable | Default | Description |
|----------|---------|-------------|
| `IAMI_CLIENT_ID` | `YOUR_CLIENT_ID_HERE` | Your I Am I client ID. Get from I Am I dashboard. |
| `DEMO_MODE` | `true` | `true` = simulates I Am I responses. `false` = calls real API. |
| `API_KEY` | `iami-dev-key-changeme` | **CHANGE THIS.** Secret key clients must send in `X-API-Key` header. |
| `WEBHOOK_URL` | *(empty)* | Slack/Teams webhook URL. When set, sends a POST on every BLOCK event. |
| `CORS_ORIGINS` | `*` | Comma-separated allowed origins. Use `*` for dev, specific URLs for prod. |
| `MAX_PUSHES_PER_HOUR` | `5` | MFA fatigue threshold. Tune up if users have complex workflows. |
| `MAX_ATTEMPTS_PER_5_MIN` | `3` | Brute force threshold. |
| `RISK_PROCEED_THRESHOLD` | `0.30` | Below this = clean login. |
| `RISK_WARN_THRESHOLD` | `0.65` | Above this = block. Between = warn. |
| `MIN_LOGINS_FOR_BASELINE` | `5` | How many logins needed before per-user baseline activates. |
| `DB_PATH` | `iami_events.db` | SQLite file path. Change to an absolute path in production. |
| `MODEL_PATH` | `model.pkl` | Where the trained ML model is saved. |

---

## 8. API Reference

### Authentication

All endpoints except `/`, `/health`, `/dashboard` require:
```
X-API-Key: your-api-key-from-.env
```

---

### POST `/authenticate`

**The main endpoint.** Call this instead of calling I Am I directly.

**Query parameters:**
- `user_id` (string, required) — identifies the user
- `id_string` (string, required) — the I Am I UUID for this user

**Example request:**
```bash
curl -X POST \
  "http://localhost:8000/authenticate?user_id=deepesh&id_string=uuid-abc-123" \
  -H "X-API-Key: iami-dev-key-changeme"
```

**Response — PROCEEDED:**
```json
{
  "status": "PROCEEDED",
  "risk_score": 0.08,
  "explanation": "Login pattern matches normal behaviour.",
  "method": "ml",
  "iami_called": true,
  "iami_result": "grant",
  "note": "Clean login. No risk detected.",
  "timestamp": "2026-03-31T09:15:22"
}
```

**Response — WARNING:**
```json
{
  "status": "WARNING",
  "warning_message": "Unusual activity detected. Risk factors: unusual login hour (02:00, 3.2σ from normal). Only approve if this is you.",
  "risk_score": 0.48,
  "explanation": "Risk factors: unusual login hour (02:00, 3.2σ from normal).",
  "method": "ml",
  "iami_called": true,
  "iami_result": "grant",
  "push_notification_modified": true,
  "timestamp": "2026-03-31T02:00:15"
}
```

**Response — BLOCKED:**
```json
{
  "status": "BLOCKED",
  "reason": "Too many rapid login attempts. Possible brute force attack.",
  "risk_score": 1.0,
  "explanation": "Brute force: 4 attempts in last 5 min (limit 3).",
  "method": "rules",
  "iami_called": false,
  "action": "Request terminated before reaching I Am I. No push notification sent.",
  "timestamp": "2026-03-31T14:30:10"
}
```

---

### GET `/stats`

Overall system statistics.

```bash
curl -H "X-API-Key: iami-dev-key-changeme" http://localhost:8000/stats
```

```json
{
  "total_requests": 147,
  "blocked": 43,
  "warned": 31,
  "proceeded": 73,
  "active_users": 12,
  "block_rate_percent": 29.3,
  "iami_calls_saved": 43,
  "avg_risk_score": 0.412,
  "attacks_detected": {
    "mfa_fatigue": 8,
    "brute_force": 35
  }
}
```

---

### GET `/history/{user_id}`

Full event history + learned profile for a specific user.

```bash
curl -H "X-API-Key: iami-dev-key-changeme" http://localhost:8000/history/deepesh
```

```json
{
  "user_id": "deepesh",
  "profile": {
    "user_id": "deepesh",
    "total_logins": 12,
    "grant_count": 9,
    "deny_count": 1,
    "timeout_count": 2,
    "mean_hour": 9.3,
    "std_hour": 1.2,
    "trust_score": 0.75,
    "is_flagged": false
  },
  "total_attempts": 12,
  "blocked": 2,
  "warned": 3,
  "proceeded": 7,
  "history": [ ... ]
}
```

---

### GET `/events`

Last 100 events across all users (used by the dashboard feed).

---

### GET `/simulate/attack/{user_id}`

**Demo endpoint.** Fires 8 rapid requests against a user to demonstrate MFA fatigue escalation.

```bash
curl -H "X-API-Key: iami-dev-key-changeme" \
  http://localhost:8000/simulate/attack/victim --max-time 60
```

```json
{
  "simulation": "MFA Fatigue Attack",
  "target_user": "victim",
  "requests_sent": 8,
  "results": [
    {"attempt": 1, "decision": "PROCEED", "risk_score": 0.05, "iami_result": "deny"},
    {"attempt": 2, "decision": "WARN",    "risk_score": 0.35, "iami_result": "timeout"},
    {"attempt": 3, "decision": "WARN",    "risk_score": 0.42, "iami_result": "timeout"},
    {"attempt": 4, "decision": "BLOCK",   "risk_score": 1.0,  "reason": "Too many rapid login attempts."},
    ...
  ],
  "summary": "AI blocked 5 of 8 requests. 3 push notifications sent vs 8 without AI."
}
```

---

### POST `/admin/train`

Train (or retrain) the Isolation Forest ML model on all historical data.

```bash
curl -X POST -H "X-API-Key: iami-dev-key-changeme" http://localhost:8000/admin/train
```

```json
{
  "success": true,
  "samples_trained": 147,
  "features": ["push_count_last_hour", "attempts_last_5min", "hour_sigma", "recent_bad_rate", "consecutive_timeouts", "is_new_user"],
  "contamination": 0.1,
  "n_estimators": 200
}
```

Requires at least 20 historical events. Retrain weekly for best results.

---

### GET `/admin/config`

View current configuration and ML model status.

---

### GET `/admin/profiles`

View all learned user profiles with baselines and trust scores.

---

### WebSocket `/ws/events`

Connect for real-time event streaming:

```javascript
const ws = new WebSocket('ws://localhost:8000/ws/events');

ws.onmessage = (e) => {
  const msg = JSON.parse(e.data);
  if (msg.type === 'auth_event') {
    console.log('New event:', msg.event);
    // event has: id, user_id, decision, risk_score, iami_result, explanation, method, timestamp
  }
};
```

Message types: `auth_event`, `stats` (sent on connect), `model_trained`, `pong`.

---

## 9. How to Test the Application

### Method 1: Automated test suite (fastest)

```bash
# Make sure the server is running first:
python -m uvicorn ai_wrapper:app --reload

# In a separate terminal:
python test_api_v2.py
```

This runs 37 tests covering every endpoint, API key enforcement, brute force detection, ML risk scoring, and the attack simulation.

Expected output: `RESULTS: 37/37 passed, 0 failed`

---

### Method 2: Playwright browser tests (visual)

```bash
python test_dashboard_v2.py
```

This opens a real browser, clicks through the dashboard, tests all panels, and saves 4 screenshots:
- `screenshot_v2_dashboard.png` — live stats cards + event feed
- `screenshot_v2_auth.png` — manual auth test result
- `screenshot_v2_sim.png` — attack simulation results
- `screenshot_v2_admin.png` — admin panel with config + ML model status

---

### Method 3: Manual curl testing (step by step)

**Test 1 — Normal login:**
```bash
curl -X POST \
  "http://localhost:8000/authenticate?user_id=alice&id_string=uuid-alice-001" \
  -H "X-API-Key: iami-dev-key-changeme"
# Expected: status PROCEEDED or WARNING (if unusual hour), risk_score low
```

**Test 2 — Brute force detection:**
```bash
# Fire 3 rapid attempts first
for i in 1 2 3; do
  curl -s -X POST "http://localhost:8000/authenticate?user_id=brutetest&id_string=uuid-bt" \
    -H "X-API-Key: iami-dev-key-changeme" &
done
wait

# 4th attempt — should be BLOCKED
curl -X POST "http://localhost:8000/authenticate?user_id=brutetest&id_string=uuid-bt" \
  -H "X-API-Key: iami-dev-key-changeme"
# Expected: status BLOCKED, risk_score 1.0
```

**Test 3 — MFA fatigue simulation:**
```bash
curl -H "X-API-Key: iami-dev-key-changeme" \
  http://localhost:8000/simulate/attack/testuser \
  --max-time 60
# Expected: requests 1-2 PROCEED/WARN, requests 4-8 BLOCKED
# Summary shows X of 8 requests blocked
```

**Test 4 — Check user profile after logins:**
```bash
curl -H "X-API-Key: iami-dev-key-changeme" \
  http://localhost:8000/history/alice
# Expected: profile with mean_hour, trust_score, grant/deny counts
```

**Test 5 — API key enforcement:**
```bash
curl http://localhost:8000/stats
# Expected: 403 Forbidden

curl -H "X-API-Key: wrong-key" http://localhost:8000/stats
# Expected: 403 Forbidden

curl -H "X-API-Key: iami-dev-key-changeme" http://localhost:8000/stats
# Expected: 200 with stats JSON
```

**Test 6 — Train ML model:**
```bash
curl -X POST -H "X-API-Key: iami-dev-key-changeme" \
  http://localhost:8000/admin/train
# Expected: success true, samples_trained > 0
# After this, all /authenticate responses show "method": "ml"
```

**Test 7 — WebSocket live feed:**
```python
# Run this Python snippet in a separate terminal
import websocket, json
ws = websocket.WebSocketApp(
    "ws://localhost:8000/ws/events",
    on_message=lambda ws, msg: print(json.loads(msg))
)
# Now trigger an auth in another terminal — you should see it appear here instantly
```

---

### Method 4: Dashboard manual testing

1. Open `http://localhost:8000/dashboard`
2. Check the green dot in the top-right — it should say **"Live (WebSocket)"**
3. Go to **Test & Simulate tab**
4. Enter any User ID and ID String → click **Send Authentication Request**
5. Watch the **Live Monitor tab** — your event appears instantly with risk score bar
6. Enter a user ID in the attack simulation panel → click **Simulate MFA Fatigue Attack**
7. Watch the escalation: PROCEED → WARN → BLOCK
8. Go to **Admin tab** → click **Train Model on Current Data**
9. After training, new auth requests show `method: ML` instead of `rules`

---

## 10. Dashboard Walkthrough

### Tab 1: Live Monitor

```
┌─────────────────────────────────────────────────────────┐
│  STATS CARDS (top row)                                  │
│  Total | Blocked | Warned | Proceeded | Saved | Avg Risk│
├─────────────────────────────────────────────────────────┤
│  LIVE EVENT FEED                                        │
│  # | Time | User | Decision | Risk Score | Explanation  │
│                                                         │
│  Risk Score is shown as a colour gradient bar:         │
│  ████████░░ 45%  (orange = WARN range)                 │
│  Each row flashes blue when a new event arrives        │
│                                                         │
│  Method badge: [ML] or [Rules]                         │
│  Result badge: [grant] [deny] [timeout]                │
└─────────────────────────────────────────────────────────┘
```

**Key indicators:**
- **Green dot = Live (WebSocket)** — real-time connection active
- **Red dot = WS error** — falling back to polling
- Risk score bar: green (safe) → orange (warn) → red (block)

### Tab 2: Test & Simulate

- **Left panel:** Send a single authentication request, see the full JSON response with risk score and explanation
- **Right panel:** Simulate an MFA fatigue attack — watch the escalation live
- **Bottom panel:** Look up any user's full history and learned profile

### Tab 3: Admin

- **Configuration:** View all active thresholds from `.env`
- **ML Model:** Current training status, sample count, feature list
- **Train button:** Triggers `/admin/train` — trains on all current data
- **User Profiles:** Cards for every user showing:
  - Total logins, grant/deny/timeout counts
  - Normal login hour (learned baseline)
  - Trust score bar (green = high trust, red = suspicious)

---

## 11. Client Knowledge Transfer (KT)

### For technical teams integrating the wrapper

**Step 1 — Replace your I Am I API call**

Before (your current code):
```python
# You were calling I Am I directly
response = requests.post("https://api.useiami.com/WebAuthenticate", json={
    "id_string": user.iami_uuid,
    "client_id": CLIENT_ID
})
```

After (call the wrapper instead):
```python
# Call the AI Wrapper instead
response = requests.post("http://your-wrapper-server/authenticate", 
    params={
        "user_id": user.email,      # Your internal user identifier
        "id_string": user.iami_uuid # Same I Am I UUID as before
    },
    headers={"X-API-Key": "your-api-key"}
)

result = response.json()

if result["status"] == "BLOCKED":
    return "Login blocked — too many attempts"
elif result["status"] == "WARNING":
    # I Am I was still called, push sent with warning
    if result["iami_result"] == "grant":
        return "Login approved"
    else:
        return "Login denied"
elif result["status"] == "PROCEEDED":
    if result["iami_result"] == "grant":
        return "Login approved"
    else:
        return "Login denied"
```

**Step 2 — Deploy the wrapper server**

```bash
# On your server (Linux/Windows)
git clone <repo>
cd iami-ai-wrapper
pip install -r requirements.txt
cp .env.example .env
# Edit .env with real values
python -m uvicorn ai_wrapper:app --host 0.0.0.0 --port 8000
```

For production, run behind nginx with SSL. The wrapper must be accessible from your backend servers only (not public internet).

**Step 3 — Set up webhook alerts (optional but recommended)**

```bash
# In .env
WEBHOOK_URL=https://hooks.slack.com/services/YOUR/SLACK/WEBHOOK
```

Every time a login is BLOCKED, your security team gets a Slack notification with the user ID, reason, and risk score.

**Step 4 — Train the ML model weekly**

```bash
# Add to your cron/scheduler
curl -X POST -H "X-API-Key: your-key" http://localhost:8000/admin/train
```

The more data accumulates, the smarter the model gets.

---

### For security teams

**What to monitor:**
1. **Block rate** — normally 0-5%. Sudden spike → active attack
2. **MFA fatigue count** — should be 0. Any count = targeted attack
3. **Brute force count** — occasional = normal. High = investigate
4. **User profiles** — users with deny_count > 2 in a short period = investigate
5. **Average risk score** — baseline over time. Rising trend = threat landscape changing

**What the wrapper does NOT do:**
- It does NOT store passwords or authentication tokens
- It does NOT contact any external services other than I Am I
- It does NOT collect geolocation or device fingerprinting
- It does NOT change the I Am I mobile app in any way
- It is NOT a replacement for I Am I — it wraps around it

---

### For product managers / stakeholders

**ROI:**
- Each BLOCK = one push notification NOT sent to a user's phone
- Each MFA fatigue prevention = one potential account takeover prevented
- Average reduction: 30-50% fewer push notifications under attack conditions

**How to read the dashboard:**
- `Iami Calls Saved` = push notifications that didn't reach users because the wrapper blocked them
- `Block Rate %` = what % of login attempts were identified as attacks
- Under normal conditions this should be low (0-10%). During an attack it rises sharply.

**This is Phase 1.** It uses rule-based + ML anomaly detection. Phase 2 adds:
- Per-client configurable thresholds via admin UI
- Labelled attack dataset for supervised ML (much higher accuracy)
- SHAP explanations in Slack/Teams alerts
- User self-service "this was me" confirmation flow

---

## 12. Demo Script for Stakeholders

**Setup before the demo:**
1. Start server: `python -m uvicorn ai_wrapper:app --reload`
2. Open `http://localhost:8000/dashboard` on a large screen
3. Have a second terminal ready

---

**Demo Step 1 — Show it's live (30 seconds)**

> "This is the AI Wrapper dashboard. See this green dot? That's a live WebSocket connection — every authentication event appears here in real time, no page refresh needed."

Run in terminal:
```bash
curl -X POST "http://localhost:8000/authenticate?user_id=demo_user&id_string=uuid-demo" \
  -H "X-API-Key: iami-dev-key-changeme"
```

Point to dashboard: *"See that? PROCEEDED — clean login, risk score 8%. Push notification sent normally."*

---

**Demo Step 2 — Show intelligent warning (1 minute)**

> "Now, the same user logs in at an unusual hour — or multiple timeouts happen. Watch how the push notification changes."

On the dashboard Test tab:
- Send 2 auth requests rapidly for `demo_user`
- Point to the WARNING result
- Show the explanation text: *"Risk factors: unusual login hour, recent timeouts"*

> "The push notification still reaches the user's phone — but now it says: 'Unusual activity detected. Only approve if this is you.' Same push, smarter message. No changes to the I Am I app required."

---

**Demo Step 3 — Simulate the Uber 2022 attack (2 minutes)**

> "This is the exact attack that hacked Uber in 2022. An attacker with stolen credentials keeps firing push notifications until the user gives up and taps Approve."

On dashboard Test tab, Simulate panel:
- Enter `victim_user` → click **Simulate MFA Fatigue Attack**
- Watch the escalation live on the event feed

> "Without the AI Wrapper, all 8 push notifications reach the victim. With our wrapper: the first few proceed normally, then warnings kick in, then it BLOCKS. The last 5 requests never reach I Am I at all. The user's phone stays silent."

Point to stats:
> "We saved 5 push notifications in that single attack. Imagine hundreds of these per day across thousands of clients."

---

**Demo Step 4 — Show the intelligence learning (1 minute)**

> "It gets smarter over time. Go to the Admin tab."

Navigate to Admin tab:
> "This is the user profile for our demo user. The system has learned their normal login hour is around 9am with a small deviation. If they log in at 9am tomorrow, no warning. If an attacker tries at 3am with their credentials — warning, because 3am is 6 standard deviations from their normal."

> "Click Train Model — this takes all the event data and trains an Isolation Forest machine learning model. After training, every decision uses ML instead of just rules. The model improves as data accumulates."

---

## 13. Troubleshooting

### Server won't start

```
ERROR: [Errno 10048] only one usage of each socket address
```
**Fix:** Another process is using port 8000. Find and kill it:
```bash
# Windows
netstat -ano | findstr 8000
taskkill /F /PID <pid>

# Linux/Mac
lsof -i :8000
kill -9 <pid>
```

---

### 403 on all API calls

**Fix:** You're not sending the API key header. Add `-H "X-API-Key: iami-dev-key-changeme"` to your request. The key must match `API_KEY` in `.env`.

---

### `risk_score` is always null or `method` is always `rules`

**Cause:** ML model not trained yet.  
**Fix:** Run `POST /admin/train` (requires at least 20 events in DB).

---

### Dashboard shows "WS error — using polling"

**Cause:** WebSocket connection failed.  
**Fix:** Check server is running. The polling fallback still works — events refresh every 5 seconds.

---

### `no such column: risk_score` in server logs

**Cause:** Running old database (v1 schema) with new code.  
**Fix:** This is auto-fixed on startup via migrations. Restart the server and it will add the missing columns automatically.

---

### Attack simulation takes too long

**Cause:** Demo mode has a 2-second sleep per I Am I call (8 calls = ~16 seconds for non-blocked requests).  
**Fix:** This is intentional for demo realism. In production (`DEMO_MODE=false`) real I Am I API response time applies.

---

### ML training fails with "Need at least 20 events"

**Fix:** Generate some test data first:
```bash
for i in $(seq 1 25); do
  curl -s -X POST "http://localhost:8000/authenticate?user_id=seed_user&id_string=uuid-seed" \
    -H "X-API-Key: iami-dev-key-changeme" > /dev/null
done
curl -X POST -H "X-API-Key: iami-dev-key-changeme" http://localhost:8000/admin/train
```

---

## 14. Roadmap

### Phase 2 (Next)
- **Supervised ML model** — label past attacks, train classifier (XGBoost)
- **SHAP values** — exact feature contribution scores in every response
- **Admin UI threshold editor** — change thresholds via dashboard, no `.env` restart needed
- **Per-client isolation** — multiple I Am I clients on one wrapper instance, fully isolated

### Phase 3
- **Redis** — replace SQLite counters with Redis `ZCOUNT` for multi-server scale
- **Webhook templates** — customisable Slack/Teams alert format per client
- **User self-service** — "This was me" button that feeds back into the trust score
- **Anomaly alerting** — if attack volume spikes 3x from baseline, page on-call

### Phase 4
- **Hosted SaaS** — multi-tenant cloud version with per-client dashboards
- **SDK** — drop-in client libraries (Python, Node.js, Java)
- **Compliance reports** — automated monthly security reports with attack trends

---

*Documentation written by Deepesh Kumar Appar Senthilkumar — I Am I Authentications Inc. AI R&D Internship — March 2026*
