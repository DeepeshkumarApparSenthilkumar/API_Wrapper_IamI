import aiosqlite
import json
from datetime import datetime, timedelta
from config import DB_PATH

# ── Schema ────────────────────────────────────────────────────────────────────

_DDL = [
    """
    CREATE TABLE IF NOT EXISTS auth_events (
        id                   INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id              TEXT NOT NULL,
        id_string            TEXT NOT NULL,
        timestamp            DATETIME NOT NULL,
        hour_of_day          INTEGER NOT NULL,
        decision             TEXT NOT NULL,
        block_reason         TEXT,
        warn_reason          TEXT,
        iami_called          BOOLEAN NOT NULL DEFAULT 0,
        iami_result          TEXT,
        push_count_last_hour INTEGER NOT NULL DEFAULT 0,
        attempts_last_5min   INTEGER NOT NULL DEFAULT 0,
        risk_score           REAL,
        hour_deviation       REAL,
        explanation          TEXT,
        method               TEXT DEFAULT 'rules'
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_profiles (
        user_id       TEXT PRIMARY KEY,
        first_seen    DATETIME NOT NULL,
        last_seen     DATETIME NOT NULL,
        total_logins  INTEGER NOT NULL DEFAULT 0,
        grant_count   INTEGER NOT NULL DEFAULT 0,
        deny_count    INTEGER NOT NULL DEFAULT 0,
        timeout_count INTEGER NOT NULL DEFAULT 0,
        mean_hour     REAL,
        std_hour      REAL,
        trust_score   REAL NOT NULL DEFAULT 0.5,
        is_flagged    BOOLEAN NOT NULL DEFAULT 0
    )
    """,
]


_MIGRATIONS = [
    # Add columns that didn't exist in v1
    "ALTER TABLE auth_events ADD COLUMN risk_score    REAL",
    "ALTER TABLE auth_events ADD COLUMN hour_deviation REAL",
    "ALTER TABLE auth_events ADD COLUMN explanation   TEXT",
    "ALTER TABLE auth_events ADD COLUMN method        TEXT DEFAULT 'rules'",
]


async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        for ddl in _DDL:
            await db.execute(ddl)
        # Run migrations — ignore errors if columns already exist
        for migration in _MIGRATIONS:
            try:
                await db.execute(migration)
            except Exception:
                pass
        await db.commit()


# ── Auth Events ───────────────────────────────────────────────────────────────

async def log_event(
    user_id: str,
    id_string: str,
    decision: str,
    block_reason: str = None,
    warn_reason: str = None,
    iami_called: bool = False,
    push_count_last_hour: int = 0,
    attempts_last_5min: int = 0,
    risk_score: float = None,
    hour_deviation: float = None,
    explanation: str = None,
    method: str = "rules",
) -> int:
    now = datetime.now()
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """INSERT INTO auth_events
               (user_id, id_string, timestamp, hour_of_day, decision,
                block_reason, warn_reason, iami_called,
                push_count_last_hour, attempts_last_5min,
                risk_score, hour_deviation, explanation, method)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                user_id, id_string, now.isoformat(), now.hour, decision,
                block_reason, warn_reason, int(iami_called),
                push_count_last_hour, attempts_last_5min,
                risk_score, hour_deviation, explanation, method,
            ),
        )
        await db.commit()
        return cur.lastrowid


async def update_event_result(event_id: int, iami_result: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE auth_events SET iami_result=?, iami_called=1 WHERE id=?",
            (iami_result, event_id),
        )
        await db.commit()


async def get_push_count(user_id: str, minutes: int = 60) -> int:
    cutoff = (datetime.now() - timedelta(minutes=minutes)).isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        row = await db.execute_fetchall(
            "SELECT COUNT(*) as cnt FROM auth_events WHERE user_id=? AND timestamp>=? AND iami_called=1",
            (user_id, cutoff),
        )
        return row[0]["cnt"] if row else 0


async def get_attempt_count(user_id: str, minutes: int = 5) -> int:
    cutoff = (datetime.now() - timedelta(minutes=minutes)).isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        row = await db.execute_fetchall(
            "SELECT COUNT(*) as cnt FROM auth_events WHERE user_id=? AND timestamp>=?",
            (user_id, cutoff),
        )
        return row[0]["cnt"] if row else 0


async def get_recent_results(user_id: str, limit: int = 5) -> list:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        rows = await db.execute_fetchall(
            """SELECT iami_result FROM auth_events
               WHERE user_id=? AND iami_result IS NOT NULL
               ORDER BY id DESC LIMIT ?""",
            (user_id, limit),
        )
        return [r["iami_result"] for r in rows]


async def get_user_events_recent(user_id: str, limit: int = 50) -> list:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        rows = await db.execute_fetchall(
            "SELECT * FROM auth_events WHERE user_id=? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        )
        return [dict(r) for r in rows]


async def get_all_events(limit: int = 100) -> list:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        rows = await db.execute_fetchall(
            "SELECT * FROM auth_events ORDER BY id DESC LIMIT ?",
            (limit,),
        )
        return [dict(r) for r in rows]


async def get_user_events(user_id: str) -> list:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        rows = await db.execute_fetchall(
            "SELECT * FROM auth_events WHERE user_id=? ORDER BY id DESC",
            (user_id,),
        )
        return [dict(r) for r in rows]


async def get_all_events_for_training() -> list:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        rows = await db.execute_fetchall(
            "SELECT * FROM auth_events ORDER BY id ASC",
        )
        return [dict(r) for r in rows]


async def get_stats() -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        async def scalar(sql, params=()):
            rows = await db.execute_fetchall(sql, params)
            return rows[0][0] if rows else 0

        total    = await scalar("SELECT COUNT(*) FROM auth_events")
        blocked  = await scalar("SELECT COUNT(*) FROM auth_events WHERE decision='BLOCK'")
        warned   = await scalar("SELECT COUNT(*) FROM auth_events WHERE decision='WARN'")
        proceeded= await scalar("SELECT COUNT(*) FROM auth_events WHERE decision='PROCEED'")
        users    = await scalar("SELECT COUNT(DISTINCT user_id) FROM auth_events")
        mfa      = await scalar("SELECT COUNT(*) FROM auth_events WHERE block_reason LIKE '%fatigue%'")
        brute    = await scalar("SELECT COUNT(*) FROM auth_events WHERE block_reason LIKE '%rapid%' OR block_reason LIKE '%brute%'")
        avg_risk = await scalar("SELECT AVG(risk_score) FROM auth_events WHERE risk_score IS NOT NULL")

        return {
            "total": total,
            "blocked": blocked,
            "warned": warned,
            "proceeded": proceeded,
            "active_users": users,
            "mfa_fatigue": mfa,
            "brute_force": brute,
            "avg_risk_score": round(avg_risk or 0.0, 3),
        }


# ── User Profiles ─────────────────────────────────────────────────────────────

async def upsert_user_profile(user_id: str, iami_result: str = None):
    """Update user profile stats after each auth event."""
    now = datetime.now().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        rows = await db.execute_fetchall(
            "SELECT * FROM user_profiles WHERE user_id=?", (user_id,)
        )
        existing = dict(rows[0]) if rows else None

        # Recompute baseline from recent events
        event_rows = await db.execute_fetchall(
            "SELECT hour_of_day, iami_result FROM auth_events WHERE user_id=? ORDER BY id DESC LIMIT 50",
            (user_id,),
        )
        events = [dict(r) for r in event_rows]

        grant_hours = [e["hour_of_day"] for e in events if e["iami_result"] == "grant"]
        mean_hour = (sum(grant_hours) / len(grant_hours)) if grant_hours else None
        std_hour = None
        if mean_hour is not None and len(grant_hours) > 1:
            variance = sum((h - mean_hour) ** 2 for h in grant_hours) / len(grant_hours)
            std_hour = max(variance ** 0.5, 1.5)

        total   = len(events)
        grants  = sum(1 for e in events if e["iami_result"] == "grant")
        denies  = sum(1 for e in events if e["iami_result"] == "deny")
        timeouts= sum(1 for e in events if e["iami_result"] == "timeout")

        # Trust score: higher grant rate → more trusted
        trust = max(0.1, min(0.95, grants / max(total, 1)))

        if existing:
            await db.execute(
                """UPDATE user_profiles SET last_seen=?, total_logins=?, grant_count=?,
                   deny_count=?, timeout_count=?, mean_hour=?, std_hour=?, trust_score=?
                   WHERE user_id=?""",
                (now, total, grants, denies, timeouts, mean_hour, std_hour, trust, user_id),
            )
        else:
            await db.execute(
                """INSERT INTO user_profiles
                   (user_id, first_seen, last_seen, total_logins, grant_count,
                    deny_count, timeout_count, mean_hour, std_hour, trust_score)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (user_id, now, now, total, grants, denies, timeouts, mean_hour, std_hour, trust),
            )
        await db.commit()


async def get_user_profile(user_id: str) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        rows = await db.execute_fetchall(
            "SELECT * FROM user_profiles WHERE user_id=?", (user_id,)
        )
        return dict(rows[0]) if rows else None


async def get_all_profiles() -> list:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        rows = await db.execute_fetchall(
            "SELECT * FROM user_profiles ORDER BY last_seen DESC"
        )
        return [dict(r) for r in rows]
