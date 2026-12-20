"""
Configuration & Environment Loader for Priyanka Grow Bot.
NEVER hardcode BOT_TOKEN or secrets in code or Git.
Load from priyanka_grow_bot/.env (preferred) or workspace root .env.
"""
from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
LOCAL_ENV = BASE_DIR / ".env"
ROOT_ENV = BASE_DIR.parent / ".env"

if LOCAL_ENV.exists():
    load_dotenv(LOCAL_ENV)
if ROOT_ENV.exists():
    # Fill in shared keys (e.g. GEMINI_API_KEY, OPENROUTER_API_KEY) without overriding bot-local keys
    load_dotenv(ROOT_ENV, override=False)

# Core Secrets (REQUIRED to run bot live)
BOT_TOKEN: str = os.getenv("BOT_TOKEN", "").strip()
BOT_USERNAME: str = os.getenv("BOT_USERNAME", "").strip().lstrip("@")

# Admin Telegram Numeric IDs (comma-separated, e.g. "123456789,987654321")
def _parse_admin_ids(raw: str) -> set[int]:
    out: set[int] = set()
    for part in (raw or "").split(","):
        p = part.strip()
        if p.isdigit():
            out.add(int(p))
    return out

ADMIN_IDS: set[int] = _parse_admin_ids(os.getenv("ADMIN_IDS", ""))

# Primary required channel (extra channels can be added via Admin Panel)
DEFAULT_REQUIRED_CHANNEL: str = os.getenv("REQUIRED_CHANNEL", "@priyankagrow").strip()
SUPPORT_USERNAME: str = os.getenv("SUPPORT_USERNAME", "@priyankagrow").strip()
TERMS_URL: str = os.getenv("TERMS_URL", "https://t.me/priyankagrow").strip()
PRIVACY_URL: str = os.getenv("PRIVACY_URL", "https://t.me/priyankagrow").strip()
PAYMENT_PROOFS_CHANNEL: str = os.getenv("PAYMENT_PROOFS_CHANNEL", "@priyankagrow").strip()

# Storage
DB_PATH: Path = Path(os.getenv("DB_PATH", str(BASE_DIR / "data" / "priyanka_grow.db")))
BACKUP_DIR: Path = BASE_DIR / "backups"
EXPORT_DIR: Path = BASE_DIR / "exports"

# Optional Webhook mode for production HTTPS hosting
WEBHOOK_URL: str = os.getenv("WEBHOOK_URL", "").strip()
WEBHOOK_PORT: int = int(os.getenv("WEBHOOK_PORT", "8443"))
WEBHOOK_SECRET: str = os.getenv("WEBHOOK_SECRET", "").strip()

# AI Intelligence Keys (Gemini primary, OpenRouter fallback — never hardcoded!)
GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
OPENROUTER_API_KEY: str = os.getenv("OPENROUTER_API_KEY", "").strip()
LLM_BASE_URL: str = os.getenv("LLM_BASE_URL", "https://openrouter.ai/api/v1").strip()
LLM_MODEL: str = os.getenv("LLM_MODEL", "google/gemini-2.0-flash-001").strip()

# Local Admin Web Dashboard
DASHBOARD_HOST: str = os.getenv("DASHBOARD_HOST", "127.0.0.1").strip()
DASHBOARD_PORT: int = int(os.getenv("DASHBOARD_PORT", "8787"))
DASHBOARD_PIN: str = os.getenv("DASHBOARD_PIN", "").strip()  # Optional passcode lock

# Default configurable bot settings (seeded into SQLite `settings` table)
DEFAULT_SETTINGS: dict[str, str] = {
    "tokens_per_rupee": "100",              # 100 tokens = ₹1
    "welcome_bonus": "50",                  # Once per user after channel verify
    "daily_bonus": "10",                    # Every 24h
    "streak_step": "5",                     # +5 per consecutive day
    "streak_max_bonus": "50",               # Max extra streak bonus
    "referral_reward": "100",               # After referee verifies & stays hold_hours
    "referral_hold_hours": "24",            # Anti-fraud channel-stay hold window
    "referral_commission_enabled": "1",     # 1 = on, 0 = off
    "referral_commission_pct": "5",         # 5% of referee's task earnings
    "milestone_10_bonus": "500",            # Bonus at 10 valid referrals
    "milestone_50_bonus": "3000",           # Bonus at 50 valid referrals
    "min_withdraw_tokens": "1000",          # 1,000 tokens = ₹10
    "max_withdraw_tokens": "50000",         # 50,000 tokens = ₹500 max per request
    "min_withdraw_referrals": "3",          # Configurable (can be 0)
    "min_account_age_days": "3",            # Days since joining
    "withdraw_fee_tokens": "0",             # Optional fee in tokens
    "withdraw_daily_cap_tokens": "500000",  # Global/daily platform cap
    "withdraw_weekly_user_cap": "100000",   # Per-user weekly token cap
    "large_withdraw_flag_tokens": "25000",  # Flag for manual review above this
    "ai_enabled": "1",                      # 1 = Gemini/AI features ON
    "ai_auto_proof_check": "1",             # 1 = Auto-analyze screenshot proofs with Gemini Vision
    "spin_daily_limit": "3",                # Mini game plays per day
    "spin_min_reward": "5",
    "spin_max_reward": "50",
    "visit_task_wait_seconds": "15",        # Timer for visit-link tasks
    "processing_time_text": "24-72 hours",
    "enabled_payout_methods": "UPI,Paytm,Bank",
    "maintenance_mode": "0",                # 1 = maintenance on (admins bypass)
    "fraud_ref_velocity_1h": "10",          # Flag user if >=10 refs in 1 hour
    "support_username": SUPPORT_USERNAME,
    "support_alt_contact": "",
    "support_channel_url": "",
    "support_note": "",
    "refer_share_text_en": (
        "Wait… log Telegram par roz 2 min tasks se UPI withdraw kar rahe hain? 👀\n"
        "Maine try kiya & first bonus instant mila — khud dekh lo (50 tokens free) 👇"
    ),
    "refer_share_text_hi": (
        "रुको… लोग Telegram पर रोज़ 2 मिनट के टास्क से UPI निकाल रहे हैं? 👀\n"
        "मैंने भी ट्राई किया, तुरंत बोनस मिला — खुद चेक कर लो (50 टोकन फ्री) 👇"
    ),
    "payment_proofs_channel": PAYMENT_PROOFS_CHANNEL,
    "terms_url": TERMS_URL,
    "privacy_url": PRIVACY_URL,
    "bot_username": BOT_USERNAME,
}

# Ranks / levels based on lifetime earnings (PRD Section 10)
RANKS = [
    ("Platinum", 25000, 1.10),
    ("Gold", 10000, 1.05),
    ("Silver", 2500, 1.02),
    ("Bronze", 0, 1.00),
]

# Allowed payout methods
ALL_PAYOUT_METHODS = ("UPI", "Paytm", "Bank")

# Rate limiter settings
RATE_LIMIT_SECONDS = 0.6
CLAIM_RATE_LIMIT_SECONDS = 2.0
