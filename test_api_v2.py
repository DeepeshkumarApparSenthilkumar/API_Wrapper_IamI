import requests, json, sys

BASE = "http://localhost:8000"
KEY  = {"X-API-Key": "iami-dev-key-changeme"}
OK   = "[PASS]"; FAIL = "[FAIL]"
results = []

def check(name, cond, detail=""):
    s = OK if cond else FAIL
    results.append((s, name, detail))
    print(f"{s} {name}" + (f" — {detail}" if detail else ""))

# 1. Public endpoints (no key needed)
r = requests.get(f"{BASE}/")
check("GET / — 200", r.status_code == 200)
check("GET / — version 2.0.0", r.json().get("version") == "2.0.0")
check("GET / — ml_model present", "ml_model" in r.json())

r = requests.get(f"{BASE}/health")
check("GET /health — 200", r.status_code == 200)
check("GET /health — status ok", r.json().get("status") == "ok")

# 2. API key enforcement
r = requests.get(f"{BASE}/stats")
check("GET /stats without key — 403", r.status_code == 403)
r = requests.get(f"{BASE}/stats", headers=KEY)
check("GET /stats with key — 200", r.status_code == 200)

# 3. Admin config
r = requests.get(f"{BASE}/admin/config", headers=KEY)
check("GET /admin/config — 200", r.status_code == 200)
d = r.json()
check("Admin config has thresholds", "thresholds" in d)
check("Admin config has ml_model", "ml_model" in d)
check("sklearn available", d["ml_model"]["ml_available"] == True)

# 4. Authenticate — risk score present
r = requests.post(f"{BASE}/authenticate?user_id=v2test&id_string=uuid-v2", headers=KEY)
check("POST /authenticate — 200", r.status_code == 200)
d = r.json()
check("Has risk_score", "risk_score" in d, str(d.get("risk_score")))
check("Has explanation", "explanation" in d)
check("Has method field", "method" in d)
check("Valid decision", d.get("status") in ("BLOCKED","WARNING","PROCEEDED"))

# 5. User profile created after auth
r = requests.get(f"{BASE}/history/v2test", headers=KEY)
d = r.json()
check("History has profile field", "profile" in d)

# 6. Admin profiles
r = requests.get(f"{BASE}/admin/profiles", headers=KEY)
check("GET /admin/profiles — 200", r.status_code == 200)

# 7. Brute force BLOCK
for _ in range(3):
    requests.post(f"{BASE}/authenticate?user_id=bfv2&id_string=uuid-bf", headers=KEY)
r = requests.post(f"{BASE}/authenticate?user_id=bfv2&id_string=uuid-bf", headers=KEY)
check("Brute force BLOCK", r.json().get("status") == "BLOCKED")
check("BF BLOCK has risk_score 1.0", r.json().get("risk_score") == 1.0)
check("BF BLOCK has explanation", bool(r.json().get("explanation")))

# 8. Events have new fields
r = requests.get(f"{BASE}/events", headers=KEY)
evs = r.json().get("events", [])
if evs:
    e = evs[0]
    check("Event has risk_score column", "risk_score" in e)
    check("Event has explanation column", "explanation" in e)
    check("Event has method column", "method" in e)
else:
    check("Events returned", False, "no events")

# 9. Stats has avg_risk_score
r = requests.get(f"{BASE}/stats", headers=KEY)
d = r.json()
check("Stats has avg_risk_score", "avg_risk_score" in d)
check("Stats has block_rate_percent", "block_rate_percent" in d)

# 10. Train ML model
r = requests.post(f"{BASE}/admin/train", headers=KEY)
d = r.json()
# May fail if < 20 events — that's fine
check("POST /admin/train — 200", r.status_code == 200)
check("Train response has success key", "success" in d, json.dumps(d))

# 11. Simulate attack
r = requests.get(f"{BASE}/simulate/attack/simv2", headers=KEY, timeout=60)
check("Simulate — 200", r.status_code == 200)
d = r.json()
check("Simulate — 8 results", len(d.get("results",[])) == 8)
check("Sim results have risk_score", all("risk_score" in x for x in d["results"]))
blocked = sum(1 for x in d["results"] if x["decision"] == "BLOCK")
check("Sim — at least 1 blocked", blocked >= 1, f"blocked={blocked}")

# 12. Dashboard HTML
r = requests.get(f"{BASE}/dashboard")
check("Dashboard — 200", r.status_code == 200)
check("Dashboard — text/html", "text/html" in r.headers.get("content-type",""))
check("Dashboard — WebSocket code", "ws_events" in r.text or "WebSocket" in r.text)
check("Dashboard — risk score bar", "risk-bar" in r.text)
check("Dashboard — admin tab", "admin" in r.text)

print(f"\n{'='*55}")
total = len(results); passed = sum(1 for s,_,_ in results if s==OK)
print(f"RESULTS: {passed}/{total} passed, {total-passed} failed")
if total - passed:
    for s,n,d in results:
        if s == FAIL: print(f"  FAIL: {n}: {d}")
    sys.exit(1)
else:
    print("All tests passed!")
