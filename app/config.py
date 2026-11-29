"""Runtime configuration. Every value has a safe default so the app boots with no .env."""
import os
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("HAQ_DATA_DIR", ROOT / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
(DATA_DIR / "recordings").mkdir(exist_ok=True)
DB_PATH = DATA_DIR / "haq.db"
STATIC_DIR = ROOT / "static"


def _clean(v: str | None) -> str:
    v = (v or "").strip()
    return "" if v.lower().startswith(("your_", "placeholder", "changeme")) else v


SARVAM_API_KEY = _clean(os.getenv("SARVAM_API_KEY"))
SARVAM_STT_MODEL = os.getenv("SARVAM_STT_MODEL", "saaras:v4")
SARVAM_TTS_MODEL = os.getenv("SARVAM_TTS_MODEL", "bulbul:v3")
SARVAM_TTS_SPEAKER = os.getenv("SARVAM_TTS_SPEAKER", "priya")
SARVAM_LLM_MODEL = os.getenv("SARVAM_LLM_MODEL", "sarvam-105b")
SARVAM_DAILY_LIMIT = int(os.getenv("HAQ_SARVAM_DAILY_LIMIT", "1500"))  # paid requests/day on a public link

ANTHROPIC_API_KEY = _clean(os.getenv("ANTHROPIC_API_KEY"))
HAQ_LLM_MODEL = os.getenv("HAQ_LLM_MODEL", "claude-opus-5-5")

# Pilot geography and scheme parameters (editable without code changes)
PILOT_DISTRICT = os.getenv("HAQ_DISTRICT", "Chhatarpur")
PILOT_STATE = os.getenv("HAQ_STATE", "Madhya Pradesh")
WAGE_RATE = int(os.getenv("HAQ_WAGE_RATE", "300"))  # ₹/day, VB-G RAM G rate notified for MP from 1 Jul 2026
PAYMENT_DEADLINE_DAYS = int(os.getenv("HAQ_PAYMENT_DEADLINE_DAYS", "15"))
DELAY_COMP_RATE_PER_DAY = float(os.getenv("HAQ_DELAY_COMP_RATE", "0.0005"))  # 0.05%/day

# Optional fixed "today" so a recorded demo is reproducible (YYYY-MM-DD)
_today = os.getenv("HAQ_TODAY", "").strip()


def today() -> date:
    return date.fromisoformat(_today) if _today else date.today()


def capabilities() -> dict:
    return {
        "stt": "sarvam" if SARVAM_API_KEY else "browser",
        "tts": "sarvam" if SARVAM_API_KEY else "browser",
        "nlu": "rules+claude" if ANTHROPIC_API_KEY else ("rules+sarvam" if SARVAM_API_KEY else "rules"),
        "sarvam_key_set": bool(SARVAM_API_KEY),
        "anthropic_key_set": bool(ANTHROPIC_API_KEY),
        "district": PILOT_DISTRICT,
        "wage_rate": WAGE_RATE,
    }
