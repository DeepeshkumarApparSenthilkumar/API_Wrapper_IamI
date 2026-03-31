from dotenv import load_dotenv
import os

load_dotenv()

# I Am I API
IAMI_CLIENT_ID = os.getenv("IAMI_CLIENT_ID", "YOUR_CLIENT_ID_HERE")
IAMI_API_BASE = os.getenv("IAMI_API_BASE", "https://api.useiami.com")
IAMI_AUTHENTICATE_URL = f"{IAMI_API_BASE}/WebAuthenticate"
DEMO_MODE = os.getenv("DEMO_MODE", "true").lower() == "true"

# Security
API_KEY = os.getenv("API_KEY", "iami-dev-key-changeme")
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",")]

# Alerting
WEBHOOK_URL = os.getenv("WEBHOOK_URL", "")

# Hard-block thresholds (always enforced regardless of risk score)
MAX_PUSHES_PER_HOUR = int(os.getenv("MAX_PUSHES_PER_HOUR", "5"))
MAX_ATTEMPTS_PER_5_MIN = int(os.getenv("MAX_ATTEMPTS_PER_5_MIN", "3"))
CONSECUTIVE_TIMEOUTS_WARN = int(os.getenv("CONSECUTIVE_TIMEOUTS_WARN", "2"))

# Per-user baseline
UNUSUAL_HOUR_START = int(os.getenv("UNUSUAL_HOUR_START", "22"))
UNUSUAL_HOUR_END = int(os.getenv("UNUSUAL_HOUR_END", "7"))
MIN_LOGINS_FOR_BASELINE = int(os.getenv("MIN_LOGINS_FOR_BASELINE", "5"))

# Risk score → decision mapping
RISK_PROCEED_THRESHOLD = float(os.getenv("RISK_PROCEED_THRESHOLD", "0.30"))
RISK_WARN_THRESHOLD = float(os.getenv("RISK_WARN_THRESHOLD", "0.65"))

# Paths
DB_PATH = os.getenv("DB_PATH", "iami_events.db")
MODEL_PATH = os.getenv("MODEL_PATH", "model.pkl")
