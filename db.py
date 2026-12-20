"""
Database & Business Logic Layer for Priyanka Grow Bot (SQLite WAL).
All token balances are stored strictly as INTEGERS.
All token-crediting / debiting operations are atomic & idempotent.
"""
from __future__ import annotations

import csv
import shutil
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from config import (
    BACKUP_DIR,
    DB_PATH,
    DEFAULT_REQUIRED_CHANNEL,
    DEFAULT_SETTINGS,
    EXPORT_DIR,
    RANKS,
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_iso(dt: datetime | None = None) -> str:
    return (dt or utc_now()).strftime("%Y-%m-%d %H:%M:%S")


def parse_utc(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.strptime(s, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        try:
            dt = datetime.fromisoformat(s)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None


def get_rank(total_earned: int) -> tuple[str, float]:
    for name, threshold, mult in RANKS:
        if total_earned >= threshold:
            return name, mult
    return "Bronze", 1.00


def get_rank_progress(total_earned: int) -> dict[str, Any]:
    """Returns current rank, multiplier, next rank target, and % progress."""
    ordered = sorted(RANKS, key=lambda x: x[1])  # Bronze -> Silver -> Gold -> Platinum
    current = ordered[0]
    next_rank = None
    for idx, entry in enumerate(ordered):
        if total_earned >= entry[1]:
            current = entry
            next_rank = ordered[idx + 1] if idx + 1 < len(ordered) else None
    if next_rank:
        span = max(1, next_rank[1] - current[1])
        pct = min(100, int(((total_earned - current[1]) / span) * 100))
        remaining = max(0, next_rank[1] - total_earned)
        return {
            "rank": current[0],
            "multiplier": current[2],
            "next_rank": next_rank[0],
            "next_threshold": next_rank[1],
            "remaining": remaining,
            "progress_pct": pct,
        }
    return {
        "rank": current[0],
        "multiplier": current[2],
        "next_rank": None,
        "next_threshold": current[1],
        "remaining": 0,
        "progress_pct": 100,
    }


def normalize_payout_details(method: str, details: str) -> str:
    clean = " ".join((details or "").strip().split())
    return f"{method.upper()}:{clean.lower()}"


class Database:
    def __init__(self, db_path: Path | str = DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(
            str(self.db_path),
            check_same_thread=False,
            isolation_level=None,  # explicit transactions
            timeout=15.0,
        )
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA foreign_keys=ON;")
        self._conn.execute("PRAGMA busy_timeout=5000;")
        self.init_schema()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _begin(self) -> None:
        self._conn.execute("BEGIN IMMEDIATE;")

    def _commit(self) -> None:
        self._conn.execute("COMMIT;")

    def _rollback(self) -> None:
        try:
            self._conn.execute("ROLLBACK;")
        except sqlite3.Error:
            pass

    # ------------------------------------------------------------------
    # SCHEMA & SEEDING
    # ------------------------------------------------------------------
    def init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    telegram_id INTEGER UNIQUE NOT NULL,
                    username TEXT DEFAULT '',
                    first_name TEXT DEFAULT '',
                    joined_at TEXT NOT NULL,
                    last_active_at TEXT NOT NULL,
                    referrer_id INTEGER,
                    balance INTEGER NOT NULL DEFAULT 0,
                    pending_balance INTEGER NOT NULL DEFAULT 0,
                    total_earned INTEGER NOT NULL DEFAULT 0,
                    total_withdrawn INTEGER NOT NULL DEFAULT 0,
                    verified INTEGER NOT NULL DEFAULT 0,
                    verified_at TEXT,
                    welcome_bonus_claimed INTEGER NOT NULL DEFAULT 0,
                    last_daily_at TEXT,
                    streak_count INTEGER NOT NULL DEFAULT 0,
                    best_streak INTEGER NOT NULL DEFAULT 0,
                    last_daily_reminded_date TEXT,
                    payout_method TEXT DEFAULT '',
                    payout_details TEXT DEFAULT '',
                    payout_fingerprint TEXT DEFAULT '',
                    language TEXT NOT NULL DEFAULT 'en',
                    notifications INTEGER NOT NULL DEFAULT 1,
                    status TEXT NOT NULL DEFAULT 'active',  -- active | banned | flagged
                    ban_reason TEXT DEFAULT '',
                    flag_reason TEXT DEFAULT '',
                    FOREIGN KEY (referrer_id) REFERENCES users(id)
                );

                CREATE INDEX IF NOT EXISTS idx_users_tg ON users(telegram_id);
                CREATE INDEX IF NOT EXISTS idx_users_ref ON users(referrer_id);
                CREATE INDEX IF NOT EXISTS idx_users_payout_fp ON users(payout_fingerprint);
                CREATE INDEX IF NOT EXISTS idx_users_total_earned ON users(total_earned DESC);

                CREATE TABLE IF NOT EXISTS transactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    type TEXT NOT NULL,
                    amount INTEGER NOT NULL,
                    ref_id TEXT,
                    note TEXT DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'completed',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id)
                );
                CREATE UNIQUE INDEX IF NOT EXISTS idx_tx_idempotent
                    ON transactions(user_id, type, ref_id)
                    WHERE ref_id IS NOT NULL AND ref_id != '';
                CREATE INDEX IF NOT EXISTS idx_tx_user ON transactions(user_id, id DESC);

                CREATE TABLE IF NOT EXISTS referrals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    referrer_id INTEGER NOT NULL,
                    referee_id INTEGER UNIQUE NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',  -- pending | valid | rejected
                    created_at TEXT NOT NULL,
                    verified_at TEXT,
                    validated_at TEXT,
                    reject_reason TEXT DEFAULT '',
                    FOREIGN KEY (referrer_id) REFERENCES users(id),
                    FOREIGN KEY (referee_id) REFERENCES users(id)
                );
                CREATE INDEX IF NOT EXISTS idx_ref_referrer ON referrals(referrer_id, status);
                CREATE INDEX IF NOT EXISTS idx_ref_status ON referrals(status);

                CREATE TABLE IF NOT EXISTS required_channels (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    channel_username TEXT UNIQUE NOT NULL,
                    title TEXT DEFAULT '',
                    active INTEGER NOT NULL DEFAULT 1,
                    added_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    description TEXT DEFAULT '',
                    type TEXT NOT NULL,          -- join | visit | proof
                    reward INTEGER NOT NULL,
                    link TEXT NOT NULL,
                    channel_username TEXT DEFAULT '',
                    max_limit INTEGER NOT NULL DEFAULT 0,  -- 0 = unlimited
                    completed_count INTEGER NOT NULL DEFAULT 0,
                    is_sponsor INTEGER NOT NULL DEFAULT 0,
                    expires_at TEXT,
                    status TEXT NOT NULL DEFAULT 'active', -- active | paused | deleted
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS task_completions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    status TEXT NOT NULL DEFAULT 'started', -- started | pending | approved | rejected
                    proof_file_id TEXT DEFAULT '',
                    proof_note TEXT DEFAULT '',
                    started_at TEXT NOT NULL,
                    completed_at TEXT,
                    reviewed_by INTEGER,
                    review_reason TEXT DEFAULT '',
                    UNIQUE(task_id, user_id),
                    FOREIGN KEY (task_id) REFERENCES tasks(id),
                    FOREIGN KEY (user_id) REFERENCES users(id)
                );
                CREATE INDEX IF NOT EXISTS idx_tc_status ON task_completions(status);

                CREATE TABLE IF NOT EXISTS withdrawals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    code TEXT UNIQUE NOT NULL,
                    user_id INTEGER NOT NULL,
                    amount INTEGER NOT NULL,
                    fee INTEGER NOT NULL DEFAULT 0,
                    net_tokens INTEGER NOT NULL,
                    rupee_amount TEXT NOT NULL,
                    method TEXT NOT NULL,
                    details TEXT NOT NULL,
                    payout_fingerprint TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending', -- pending | processing | paid | rejected | cancelled
                    flagged INTEGER NOT NULL DEFAULT 0,
                    flag_reason TEXT DEFAULT '',
                    txn_ref TEXT DEFAULT '',
                    admin_id INTEGER,
                    reason TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id)
                );
                CREATE INDEX IF NOT EXISTS idx_wd_user ON withdrawals(user_id, id DESC);
                CREATE INDEX IF NOT EXISTS idx_wd_status ON withdrawals(status);

                CREATE TABLE IF NOT EXISTS tickets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    code TEXT UNIQUE NOT NULL,
                    user_id INTEGER NOT NULL,
                    message TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open', -- open | answered | closed
                    replies TEXT NOT NULL DEFAULT '',
                    admin_id INTEGER,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id)
                );

                CREATE TABLE IF NOT EXISTS promo_codes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    code TEXT UNIQUE NOT NULL,
                    reward INTEGER NOT NULL,
                    max_uses INTEGER NOT NULL DEFAULT 100,
                    used_count INTEGER NOT NULL DEFAULT 0,
                    expires_at TEXT,
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS promo_redemptions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    promo_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    redeemed_at TEXT NOT NULL,
                    UNIQUE(promo_id, user_id),
                    FOREIGN KEY (promo_id) REFERENCES promo_codes(id),
                    FOREIGN KEY (user_id) REFERENCES users(id)
                );

                CREATE TABLE IF NOT EXISTS spin_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    day_key TEXT NOT NULL,
                    reward INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id)
                );
                CREATE INDEX IF NOT EXISTS idx_spin_user_day ON spin_logs(user_id, day_key);

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS admin_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    admin_id INTEGER NOT NULL,
                    action TEXT NOT NULL,
                    target TEXT DEFAULT '',
                    details TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS custom_messages (
                    lang TEXT NOT NULL,
                    key TEXT NOT NULL,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (lang, key)
                );
                """
            )
            # Safe migrations for existing DBs
            tc_cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(task_completions)").fetchall()}
            if "ai_verdict" not in tc_cols:
                self._conn.execute("ALTER TABLE task_completions ADD COLUMN ai_verdict TEXT DEFAULT ''")
            if "ai_note" not in tc_cols:
                self._conn.execute("ALTER TABLE task_completions ADD COLUMN ai_note TEXT DEFAULT ''")
            u_cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(users)").fetchall()}
            if "manual_ref_adjust" not in u_cols:
                self._conn.execute("ALTER TABLE users ADD COLUMN manual_ref_adjust INTEGER NOT NULL DEFAULT 0")
            now = utc_iso()
            for k, v in DEFAULT_SETTINGS.items():
                self._conn.execute(
                    "INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)",
                    (k, str(v)),
                )
            if DEFAULT_REQUIRED_CHANNEL:
                ch = DEFAULT_REQUIRED_CHANNEL if DEFAULT_REQUIRED_CHANNEL.startswith("@") else f"@{DEFAULT_REQUIRED_CHANNEL}"
                self._conn.execute(
                    "INSERT OR IGNORE INTO required_channels(channel_username, title, active, added_at) VALUES (?, ?, 1, ?)",
                    (ch, ch, now),
                )

    # ------------------------------------------------------------------
    # SETTINGS & ADMIN LOGS
    # ------------------------------------------------------------------
    def get_setting(self, key: str, default: str = "") -> str:
        with self._lock:
            row = self._conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
            return row["value"] if row else DEFAULT_SETTINGS.get(key, default)

    def get_int_setting(self, key: str, default: int = 0) -> int:
        val = self.get_setting(key, str(default))
        try:
            return int(float(val))
        except (ValueError, TypeError):
            return default

    def set_setting(self, key: str, value: str, admin_id: int | None = None) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO settings(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, str(value)),
            )
            if admin_id is not None:
                self._log_admin_unlocked(admin_id, "setting_update", key, f"value={value}")

    def all_settings(self) -> dict[str, str]:
        with self._lock:
            rows = self._conn.execute("SELECT key, value FROM settings ORDER BY key").fetchall()
            return {r["key"]: r["value"] for r in rows}

    def _log_admin_unlocked(self, admin_id: int, action: str, target: str = "", details: str = "") -> None:
        self._conn.execute(
            "INSERT INTO admin_logs(admin_id, action, target, details, created_at) VALUES (?, ?, ?, ?, ?)",
            (admin_id, action, str(target), str(details), utc_iso()),
        )

    def log_admin(self, admin_id: int, action: str, target: str = "", details: str = "") -> None:
        with self._lock:
            self._log_admin_unlocked(admin_id, action, target, details)

    # ------------------------------------------------------------------
    # CUSTOM MESSAGES (Live Dashboard Overrides)
    # ------------------------------------------------------------------
    def get_custom_message(self, lang: str, key: str) -> str | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM custom_messages WHERE lang=? AND key=?",
                (lang, key),
            ).fetchone()
            return row["value"] if row else None

    def set_custom_message(self, lang: str, key: str, value: str, admin_id: int = 0) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO custom_messages(lang, key, value, updated_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(lang, key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                (lang, key, value, utc_iso()),
            )
            self._log_admin_unlocked(admin_id, "custom_message", f"{lang}:{key}", value[:80])

    def delete_custom_message(self, lang: str, key: str, admin_id: int = 0) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM custom_messages WHERE lang=? AND key=?", (lang, key))
            self._log_admin_unlocked(admin_id, "reset_message", f"{lang}:{key}")

    def list_custom_messages(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self._conn.execute("SELECT * FROM custom_messages ORDER BY lang, key").fetchall()]

    def set_proof_ai_verdict(self, task_id: int, user_id: int, verdict: str, note: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE task_completions SET ai_verdict=?, ai_note=? WHERE task_id=? AND user_id=?",
                (verdict, note[:300], task_id, user_id),
            )

    def list_users_dashboard(self, search: str = "", status: str = "", limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            sql = (
                "SELECT u.*, refu.telegram_id AS referrer_tg_id, refu.username AS referrer_username, "
                "refu.first_name AS referrer_name "
                "FROM users u LEFT JOIN users refu ON refu.id = u.referrer_id WHERE 1=1"
            )
            params: list[Any] = []
            if status:
                sql += " AND u.status=?"
                params.append(status)
            if search.strip():
                q = search.strip().lstrip("@")
                if q.isdigit():
                    sql += " AND (u.telegram_id=? OR u.id=?)"
                    params.extend([int(q), int(q)])
                else:
                    like = f"%{q}%"
                    sql += " AND (LOWER(u.username) LIKE LOWER(?) OR LOWER(u.first_name) LIKE LOWER(?))"
                    params.extend([like, like])
            sql += " ORDER BY u.id DESC LIMIT ?"
            params.append(limit)
            rows = self._conn.execute(sql, params).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["rank_info"] = get_rank_progress(d["total_earned"])
                d["ref_stats"] = self.get_referral_stats(d["id"])
                out.append(d)
            return out

    def get_rank_distribution(self) -> dict[str, int]:
        dist = {"Bronze": 0, "Silver": 0, "Gold": 0, "Platinum": 0}
        with self._lock:
            rows = self._conn.execute("SELECT total_earned FROM users").fetchall()
            for r in rows:
                rk, _ = get_rank(r["total_earned"])
                dist[rk] = dist.get(rk, 0) + 1
        return dist

    def list_all_tickets(self, limit: int = 40) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT t.*, u.telegram_id AS user_tg_id, u.username, u.first_name "
                "FROM tickets t JOIN users u ON u.id=t.user_id ORDER BY t.id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def list_admin_logs(self, limit: int = 40) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self._conn.execute("SELECT * FROM admin_logs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]

    def toggle_promo_active(self, promo_id: int, active: int, admin_id: int = 0) -> bool:
        with self._lock:
            cur = self._conn.execute("UPDATE promo_codes SET active=? WHERE id=?", (1 if active else 0, promo_id))
            if cur.rowcount:
                self._log_admin_unlocked(admin_id, "toggle_promo", str(promo_id), f"active={active}")
                return True
            return False

    # ------------------------------------------------------------------
    # REQUIRED CHANNELS
    # ------------------------------------------------------------------
    def list_required_channels(self, active_only: bool = True) -> list[dict[str, Any]]:
        with self._lock:
            sql = "SELECT * FROM required_channels"
            if active_only:
                sql += " WHERE active=1"
            sql += " ORDER BY id ASC"
            return [dict(r) for r in self._conn.execute(sql).fetchall()]

    def add_required_channel(self, channel: str, title: str, admin_id: int) -> tuple[bool, str]:
        ch = channel.strip()
        if not ch.startswith("@") and not ch.lstrip("-").isdigit():
            ch = f"@{ch}"
        with self._lock:
            try:
                self._conn.execute(
                    "INSERT INTO required_channels(channel_username, title, active, added_at) VALUES (?, ?, 1, ?) "
                    "ON CONFLICT(channel_username) DO UPDATE SET active=1, title=excluded.title",
                    (ch, title.strip() or ch, utc_iso()),
                )
                self._log_admin_unlocked(admin_id, "add_channel", ch, title)
                return True, ch
            except sqlite3.Error as exc:
                return False, str(exc)

    def remove_required_channel(self, channel_id: int, admin_id: int) -> bool:
        with self._lock:
            row = self._conn.execute("SELECT channel_username FROM required_channels WHERE id=?", (channel_id,)).fetchone()
            if not row:
                return False
            self._conn.execute("UPDATE required_channels SET active=0 WHERE id=?", (channel_id,))
            self._log_admin_unlocked(admin_id, "remove_channel", row["channel_username"])
            return True

    # ------------------------------------------------------------------
    # USERS
    # ------------------------------------------------------------------
    def upsert_user(
        self,
        telegram_id: int,
        username: str | None = None,
        first_name: str | None = None,
        referrer_tg_id: int | None = None,
    ) -> tuple[dict[str, Any], bool]:
        """Returns (user_dict, is_new). Self-referrals and duplicate referrals are blocked."""
        now = utc_iso()
        uname = (username or "").lstrip("@")
        fname = (first_name or "User").strip()
        with self._lock:
            existing = self._conn.execute("SELECT * FROM users WHERE telegram_id=?", (telegram_id,)).fetchone()
            if existing:
                self._conn.execute(
                    "UPDATE users SET username=?, first_name=?, last_active_at=? WHERE telegram_id=?",
                    (uname, fname, now, telegram_id),
                )
                updated = self._conn.execute("SELECT * FROM users WHERE telegram_id=?", (telegram_id,)).fetchone()
                return dict(updated), False

            ref_db_id = None
            if referrer_tg_id and referrer_tg_id != telegram_id:
                ref_row = self._conn.execute("SELECT id, status FROM users WHERE telegram_id=?", (referrer_tg_id,)).fetchone()
                if ref_row and ref_row["status"] != "banned":
                    ref_db_id = ref_row["id"]

            self._begin()
            try:
                cur = self._conn.execute(
                    """
                    INSERT INTO users(telegram_id, username, first_name, joined_at, last_active_at, referrer_id)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (telegram_id, uname, fname, now, now, ref_db_id),
                )
                user_id = cur.lastrowid
                if ref_db_id:
                    self._conn.execute(
                        "INSERT OR IGNORE INTO referrals(referrer_id, referee_id, status, created_at) VALUES (?, ?, 'pending', ?)",
                        (ref_db_id, user_id, now),
                    )
                    # Suspicious referral velocity anti-fraud check
                    vel_limit = self.get_int_setting("fraud_ref_velocity_1h", 10)
                    cutoff = utc_iso(utc_now() - timedelta(hours=1))
                    recent_cnt = self._conn.execute(
                        "SELECT COUNT(*) AS c FROM referrals WHERE referrer_id=? AND created_at>=?",
                        (ref_db_id, cutoff),
                    ).fetchone()["c"]
                    if recent_cnt >= vel_limit:
                        self._conn.execute(
                            "UPDATE users SET status=CASE WHEN status='active' THEN 'flagged' ELSE status END, "
                            "flag_reason=? WHERE id=?",
                            (f"High referral velocity: {recent_cnt} referrals in 1h", ref_db_id),
                        )
                self._commit()
            except Exception:
                self._rollback()
                raise
            row = self._conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
            return dict(row), True

    def get_user(self, telegram_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM users WHERE telegram_id=?", (telegram_id,)).fetchone()
            return dict(row) if row else None

    def get_user_by_id(self, user_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
            return dict(row) if row else None

    def search_user(self, query: str) -> dict[str, Any] | None:
        q = query.strip().lstrip("@")
        with self._lock:
            if q.isdigit():
                row = self._conn.execute(
                    "SELECT * FROM users WHERE telegram_id=? OR id=?",
                    (int(q), int(q)),
                ).fetchone()
            else:
                row = self._conn.execute(
                    "SELECT * FROM users WHERE LOWER(username)=LOWER(?)",
                    (q,),
                ).fetchone()
            return dict(row) if row else None

    def set_language(self, telegram_id: int, lang: str) -> None:
        if lang not in ("en", "hi"):
            lang = "en"
        with self._lock:
            self._conn.execute("UPDATE users SET language=? WHERE telegram_id=?", (lang, telegram_id))

    def toggle_notifications(self, telegram_id: int) -> int:
        with self._lock:
            row = self._conn.execute("SELECT notifications FROM users WHERE telegram_id=?", (telegram_id,)).fetchone()
            if not row:
                return 1
            new_val = 0 if row["notifications"] else 1
            self._conn.execute("UPDATE users SET notifications=? WHERE telegram_id=?", (new_val, telegram_id))
            return new_val

    def save_payout(self, telegram_id: int, method: str, details: str) -> tuple[bool, bool, int]:
        """Saves payout details and checks duplicate usage across multiple accounts.
        Returns (saved, is_duplicate_flagged, other_account_count)."""
        fp = normalize_payout_details(method, details)
        with self._lock:
            user = self._conn.execute("SELECT id FROM users WHERE telegram_id=?", (telegram_id,)).fetchone()
            if not user:
                return False, False, 0
            other_cnt = self._conn.execute(
                "SELECT COUNT(*) AS c FROM users WHERE payout_fingerprint=? AND id!=?",
                (fp, user["id"]),
            ).fetchone()["c"]
            self._begin()
            try:
                self._conn.execute(
                    "UPDATE users SET payout_method=?, payout_details=?, payout_fingerprint=? WHERE id=?",
                    (method, details.strip(), fp, user["id"]),
                )
                flagged = False
                if other_cnt > 0:
                    flagged = True
                    reason = f"Duplicate payout details shared with {other_cnt} other account(s)"
                    self._conn.execute(
                        "UPDATE users SET status=CASE WHEN status='active' THEN 'flagged' ELSE status END, flag_reason=? WHERE id=?",
                        (reason, user["id"]),
                    )
                self._commit()
                return True, flagged, other_cnt
            except Exception:
                self._rollback()
                raise

    def ban_user(self, telegram_id: int, reason: str, admin_id: int) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "UPDATE users SET status='banned', ban_reason=? WHERE telegram_id=?",
                (reason.strip() or "Policy violation", telegram_id),
            )
            if cur.rowcount:
                self._log_admin_unlocked(admin_id, "ban_user", str(telegram_id), reason)
                return True
            return False

    def unban_user(self, telegram_id: int, admin_id: int) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "UPDATE users SET status='active', ban_reason='', flag_reason='' WHERE telegram_id=?",
                (telegram_id,),
            )
            if cur.rowcount:
                self._log_admin_unlocked(admin_id, "unban_user", str(telegram_id))
                return True
            return False

    # ------------------------------------------------------------------
    # ATOMIC & IDEMPOTENT TOKEN LEDGER
    # ------------------------------------------------------------------
    def _credit_unlocked(
        self,
        user_id: int,
        amount: int,
        tx_type: str,
        ref_id: str = "",
        note: str = "",
        count_as_earned: bool = True,
    ) -> bool:
        amount = int(amount)
        if amount <= 0:
            return False
        try:
            self._conn.execute(
                "INSERT INTO transactions(user_id, type, amount, ref_id, note, status, created_at) "
                "VALUES (?, ?, ?, ?, ?, 'completed', ?)",
                (user_id, tx_type, amount, ref_id or None, note, utc_iso()),
            )
        except sqlite3.IntegrityError:
            # Already credited for (user_id, type, ref_id) — idempotent guard
            return False
        if count_as_earned:
            self._conn.execute(
                "UPDATE users SET balance = balance + ?, total_earned = total_earned + ? WHERE id=?",
                (amount, amount, user_id),
            )
        else:
            self._conn.execute(
                "UPDATE users SET balance = balance + ? WHERE id=?",
                (amount, user_id),
            )
        return True

    def admin_adjust_balance(self, telegram_id: int, delta: int, reason: str, admin_id: int) -> tuple[bool, int]:
        delta = int(delta)
        if delta == 0:
            return False, 0
        with self._lock:
            u = self._conn.execute("SELECT id, balance FROM users WHERE telegram_id=?", (telegram_id,)).fetchone()
            if not u:
                return False, 0
            new_bal = u["balance"] + delta
            if new_bal < 0:
                return False, u["balance"]
            self._begin()
            try:
                self._conn.execute(
                    "INSERT INTO transactions(user_id, type, amount, ref_id, note, status, created_at) "
                    "VALUES (?, ?, ?, NULL, ?, 'completed', ?)",
                    (u["id"], "admin_adjust", delta, reason or "Admin adjustment", utc_iso()),
                )
                if delta > 0:
                    self._conn.execute(
                        "UPDATE users SET balance=balance+?, total_earned=total_earned+? WHERE id=?",
                        (delta, delta, u["id"]),
                    )
                else:
                    self._conn.execute(
                        "UPDATE users SET balance=balance+? WHERE id=?",
                        (delta, u["id"]),
                    )
                self._log_admin_unlocked(admin_id, "adjust_balance", str(telegram_id), f"delta={delta} reason={reason}")
                self._commit()
                return True, new_bal
            except Exception:
                self._rollback()
                raise

    def get_transactions(self, user_id: int, limit: int = 20, offset: int = 0) -> tuple[list[dict[str, Any]], int]:
        with self._lock:
            total = self._conn.execute("SELECT COUNT(*) AS c FROM transactions WHERE user_id=?", (user_id,)).fetchone()["c"]
            rows = self._conn.execute(
                "SELECT * FROM transactions WHERE user_id=? ORDER BY id DESC LIMIT ? OFFSET ?",
                (user_id, limit, offset),
            ).fetchall()
            return [dict(r) for r in rows], total

    # ------------------------------------------------------------------
    # VERIFICATION & WELCOME BONUS
    # ------------------------------------------------------------------
    def mark_verified_and_grant_welcome(self, telegram_id: int) -> tuple[bool, int]:
        """Marks user verified and credits welcome bonus strictly ONCE.
        Returns (bonus_just_credited, bonus_amount)."""
        bonus = self.get_int_setting("welcome_bonus", 50)
        now = utc_iso()
        with self._lock:
            u = self._conn.execute("SELECT * FROM users WHERE telegram_id=?", (telegram_id,)).fetchone()
            if not u:
                return False, 0
            self._begin()
            try:
                self._conn.execute(
                    "UPDATE users SET verified=1, verified_at=COALESCE(verified_at, ?) WHERE id=?",
                    (now, u["id"]),
                )
                # Stamp referral verified_at so 24h stay countdown starts
                self._conn.execute(
                    "UPDATE referrals SET verified_at=COALESCE(verified_at, ?) WHERE referee_id=? AND status='pending'",
                    (now, u["id"]),
                )
                credited = False
                if not u["welcome_bonus_claimed"] and bonus > 0:
                    credited = self._credit_unlocked(u["id"], bonus, "welcome_bonus", "welcome", "Joining bonus")
                    self._conn.execute("UPDATE users SET welcome_bonus_claimed=1 WHERE id=?", (u["id"],))
                self._commit()
                return credited, (bonus if credited else 0)
            except Exception:
                self._rollback()
                raise

    # ------------------------------------------------------------------
    # DAILY BONUS & STREAK
    # ------------------------------------------------------------------
    def claim_daily_bonus(self, telegram_id: int) -> tuple[bool, dict[str, Any]]:
        """Claims 24h daily bonus + consecutive streak bonus."""
        base_reward = self.get_int_setting("daily_bonus", 10)
        step = self.get_int_setting("streak_step", 5)
        max_extra = self.get_int_setting("streak_max_bonus", 50)
        now = utc_now()
        now_str = utc_iso(now)
        with self._lock:
            u = self._conn.execute("SELECT * FROM users WHERE telegram_id=?", (telegram_id,)).fetchone()
            if not u:
                return False, {"error": "user_not_found"}
            last_dt = parse_utc(u["last_daily_at"])
            if last_dt:
                elapsed = (now - last_dt).total_seconds()
                if elapsed < 86400:
                    rem = int(86400 - elapsed)
                    return False, {"error": "cooldown", "remaining_seconds": rem}
                # Within 48h preserves streak; missed >48h resets streak
                new_streak = (u["streak_count"] + 1) if elapsed <= 172800 else 1
            else:
                new_streak = 1

            extra = min((new_streak - 1) * step, max_extra)
            _, mult = get_rank(u["total_earned"])
            raw_total = base_reward + extra
            total = int(round(raw_total * mult))
            best = max(u["best_streak"], new_streak)
            prev_tag = (u["last_daily_at"] or "init").replace(" ", "T")
            ref_id = f"{now.strftime('%Y-%m-%d')}_after_{prev_tag}"

            self._begin()
            try:
                credited = self._credit_unlocked(
                    u["id"],
                    total,
                    "daily_bonus",
                    ref_id,
                    f"Daily bonus (day {new_streak} streak)",
                )
                if not credited:
                    self._rollback()
                    return False, {"error": "already_claimed"}
                self._conn.execute(
                    "UPDATE users SET last_daily_at=?, streak_count=?, best_streak=? WHERE id=?",
                    (now_str, new_streak, best, u["id"]),
                )
                self._commit()
                return True, {
                    "base": base_reward,
                    "streak_extra": extra,
                    "rank_mult": mult,
                    "total": total,
                    "streak": new_streak,
                }
            except Exception:
                self._rollback()
                raise

    # ------------------------------------------------------------------
    # MINI GAME (SPIN / LUCKY DRAW)
    # ------------------------------------------------------------------
    def play_spin(self, telegram_id: int) -> tuple[bool, dict[str, Any]]:
        import random
        limit = self.get_int_setting("spin_daily_limit", 3)
        min_r = self.get_int_setting("spin_min_reward", 5)
        max_r = self.get_int_setting("spin_max_reward", 50)
        day_key = utc_now().strftime("%Y-%m-%d")
        with self._lock:
            u = self._conn.execute("SELECT id, total_earned FROM users WHERE telegram_id=?", (telegram_id,)).fetchone()
            if not u:
                return False, {"error": "user_not_found"}
            used = self._conn.execute(
                "SELECT COUNT(*) AS c FROM spin_logs WHERE user_id=? AND day_key=?",
                (u["id"], day_key),
            ).fetchone()["c"]
            if used >= limit:
                return False, {"error": "limit_reached", "limit": limit}

            # Weighted reward pool favoring sustainable smaller tokens with exciting jackpots
            pool = [min_r, min_r, 10, 10, 15, 15, 20, 25, 35, max_r]
            raw_reward = max(min_r, min(max_r, random.choice(pool)))
            _, mult = get_rank(u["total_earned"])
            reward = int(round(raw_reward * mult))
            ref_id = f"{day_key}_{used + 1}"

            self._begin()
            try:
                self._conn.execute(
                    "INSERT INTO spin_logs(user_id, day_key, reward, created_at) VALUES (?, ?, ?, ?)",
                    (u["id"], day_key, reward, utc_iso()),
                )
                self._credit_unlocked(u["id"], reward, "spin_game", ref_id, "Lucky Spin reward")
                self._commit()
                return True, {"reward": reward, "used": used + 1, "limit": limit, "left": limit - (used + 1)}
            except Exception:
                self._rollback()
                raise

    # ------------------------------------------------------------------
    # REFERRALS & 24H VALIDATION
    # ------------------------------------------------------------------
    def get_referral_stats(self, user_id: int) -> dict[str, int]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT status, COUNT(*) AS c FROM referrals WHERE referrer_id=? GROUP BY status",
                (user_id,),
            ).fetchall()
            counts = {r["status"]: r["c"] for r in rows}
            adj_row = self._conn.execute(
                "SELECT COALESCE(manual_ref_adjust, 0) AS adj FROM users WHERE id=?",
                (user_id,),
            ).fetchone()
            manual_adjust = int(adj_row["adj"]) if adj_row else 0
            real_valid = counts.get("valid", 0)
            pending = counts.get("pending", 0)
            rejected = counts.get("rejected", 0)
            eff_valid = max(0, real_valid + manual_adjust)
            return {
                "total": eff_valid + pending + rejected,
                "valid": eff_valid,
                "real_valid": real_valid,
                "manual_adjust": manual_adjust,
                "pending": pending,
                "rejected": rejected,
            }

    def admin_adjust_referrals(
        self,
        telegram_id: int,
        delta: int,
        reason: str = "Manual adjustment",
        admin_id: int = 0,
    ) -> tuple[bool, dict[str, Any]]:
        """Increases or decreases a user's effective valid referral count via manual_ref_adjust.
        Never pollutes the referrals table with fake rows and clamps effective valid >= 0."""
        delta = int(delta)
        if delta == 0:
            return False, {"error": "zero_delta"}
        with self._lock:
            u = self._conn.execute("SELECT * FROM users WHERE telegram_id=?", (telegram_id,)).fetchone()
            if not u:
                return False, {"error": "user_not_found"}
            real_valid = self._conn.execute(
                "SELECT COUNT(*) AS c FROM referrals WHERE referrer_id=? AND status='valid'",
                (u["id"],),
            ).fetchone()["c"]
            cur_adj = int(u["manual_ref_adjust"] or 0)
            cur_eff = max(0, real_valid + cur_adj)
            target_eff = max(0, cur_eff + delta)
            new_adj = target_eff - real_valid
            applied_delta = target_eff - cur_eff
            self._begin()
            try:
                self._conn.execute(
                    "UPDATE users SET manual_ref_adjust=? WHERE id=?",
                    (new_adj, u["id"]),
                )
                self._log_admin_unlocked(
                    admin_id,
                    "adjust_referrals",
                    str(telegram_id),
                    f"delta={applied_delta:+d} eff={cur_eff}->{target_eff} reason={reason}",
                )
                self._commit()
            except Exception:
                self._rollback()
                raise
            stats = self.get_referral_stats(u["id"])
            return True, {
                "telegram_id": telegram_id,
                "first_name": u["first_name"],
                "language": u["language"],
                "applied_delta": applied_delta,
                "old_valid": cur_eff,
                "new_valid": stats["valid"],
                "ref_stats": stats,
            }

    def list_referrals_dashboard(
        self,
        status: str = "",
        search: str = "",
        limit: int = 120,
    ) -> list[dict[str, Any]]:
        """Returns who-referred-whom rows with referrer/referee profile info and bonus status."""
        with self._lock:
            sql = """
                SELECT r.id, r.status, r.created_at, r.verified_at, r.validated_at, r.reject_reason,
                       r.referrer_id, r.referee_id,
                       ru.telegram_id AS referrer_tg_id, ru.username AS referrer_username, ru.first_name AS referrer_name,
                       eu.telegram_id AS referee_tg_id, eu.username AS referee_username, eu.first_name AS referee_name,
                       eu.verified AS referee_verified, eu.status AS referee_status,
                       COALESCE((
                           SELECT SUM(t.amount) FROM transactions t
                           WHERE t.user_id = r.referrer_id AND t.type = 'referral_bonus'
                             AND t.ref_id = 'ref_' || r.referee_id
                       ), 0) AS bonus_paid
                FROM referrals r
                JOIN users ru ON ru.id = r.referrer_id
                JOIN users eu ON eu.id = r.referee_id
                WHERE 1=1
            """
            params: list[Any] = []
            if status in ("pending", "valid", "rejected"):
                sql += " AND r.status=?"
                params.append(status)
            if search.strip():
                q = search.strip().lstrip("@")
                if q.isdigit():
                    sql += " AND (ru.telegram_id=? OR eu.telegram_id=? OR r.referrer_id=? OR r.referee_id=?)"
                    iq = int(q)
                    params.extend([iq, iq, iq, iq])
                else:
                    like = f"%{q}%"
                    sql += (
                        " AND (LOWER(ru.first_name) LIKE LOWER(?) OR LOWER(ru.username) LIKE LOWER(?)"
                        " OR LOWER(eu.first_name) LIKE LOWER(?) OR LOWER(eu.username) LIKE LOWER(?))"
                    )
                    params.extend([like, like, like, like])
            sql += " ORDER BY r.id DESC LIMIT ?"
            params.append(limit)
            return [dict(row) for row in self._conn.execute(sql, params).fetchall()]

    def get_referral_summary(self) -> dict[str, int]:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT
                    COUNT(*) AS total_tracked,
                    SUM(CASE WHEN status='valid' THEN 1 ELSE 0 END) AS valid_real,
                    SUM(CASE WHEN status='pending' THEN 1 ELSE 0 END) AS pending,
                    SUM(CASE WHEN status='pending' AND verified_at IS NOT NULL THEN 1 ELSE 0 END) AS pending_verified,
                    SUM(CASE WHEN status='pending' AND verified_at IS NULL THEN 1 ELSE 0 END) AS pending_unverified,
                    SUM(CASE WHEN status='rejected' THEN 1 ELSE 0 END) AS rejected
                FROM referrals
                """
            ).fetchone()
            adj = self._conn.execute("SELECT COALESCE(SUM(manual_ref_adjust), 0) AS s FROM users").fetchone()["s"]
            return {
                "total_tracked": int(row["total_tracked"] or 0),
                "valid_real": int(row["valid_real"] or 0),
                "pending": int(row["pending"] or 0),
                "pending_verified": int(row["pending_verified"] or 0),
                "pending_unverified": int(row["pending_unverified"] or 0),
                "rejected": int(row["rejected"] or 0),
                "manual_adjust_total": int(adj or 0),
            }

    def list_user_referral_overview(self, search: str = "", limit: int = 100) -> list[dict[str, Any]]:
        """Per-user referral counts sorted by effective valid referrals descending."""
        with self._lock:
            sql = """
                SELECT u.id, u.telegram_id, u.username, u.first_name, u.status,
                       COALESCE(u.manual_ref_adjust, 0) AS manual_adjust,
                       SUM(CASE WHEN r.status='valid' THEN 1 ELSE 0 END) AS real_valid,
                       SUM(CASE WHEN r.status='pending' THEN 1 ELSE 0 END) AS pending,
                       SUM(CASE WHEN r.status='rejected' THEN 1 ELSE 0 END) AS rejected,
                       refu.telegram_id AS referred_by_tg_id,
                       refu.first_name AS referred_by_name
                FROM users u
                LEFT JOIN referrals r ON r.referrer_id = u.id
                LEFT JOIN users refu ON refu.id = u.referrer_id
                WHERE 1=1
            """
            params: list[Any] = []
            if search.strip():
                q = search.strip().lstrip("@")
                if q.isdigit():
                    sql += " AND (u.telegram_id=? OR u.id=?)"
                    params.extend([int(q), int(q)])
                else:
                    like = f"%{q}%"
                    sql += " AND (LOWER(u.first_name) LIKE LOWER(?) OR LOWER(u.username) LIKE LOWER(?))"
                    params.extend([like, like])
            sql += " GROUP BY u.id ORDER BY MAX(0, SUM(CASE WHEN r.status='valid' THEN 1 ELSE 0 END) + COALESCE(u.manual_ref_adjust, 0)) DESC, COUNT(r.id) DESC, u.id DESC LIMIT ?"
            params.append(limit)
            out = []
            for row in self._conn.execute(sql, params).fetchall():
                d = dict(row)
                d["real_valid"] = int(d["real_valid"] or 0)
                d["pending"] = int(d["pending"] or 0)
                d["rejected"] = int(d["rejected"] or 0)
                d["manual_adjust"] = int(d["manual_adjust"] or 0)
                d["valid"] = max(0, d["real_valid"] + d["manual_adjust"])
                d["total"] = d["valid"] + d["pending"] + d["rejected"]
                out.append(d)
            return out

    def get_pending_referrals_due(self) -> list[dict[str, Any]]:
        hold_hours = self.get_int_setting("referral_hold_hours", 24)
        cutoff = utc_iso(utc_now() - timedelta(hours=hold_hours))
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT r.id AS ref_row_id, r.referrer_id, r.referee_id,
                       ru.telegram_id AS referrer_tg_id, ru.notifications AS referrer_notif, ru.language AS referrer_lang,
                       eu.telegram_id AS referee_tg_id, eu.first_name AS referee_name, eu.status AS referee_status
                FROM referrals r
                JOIN users ru ON ru.id = r.referrer_id
                JOIN users eu ON eu.id = r.referee_id
                WHERE r.status='pending'
                  AND r.verified_at IS NOT NULL
                  AND r.verified_at <= ?
                """,
                (cutoff,),
            ).fetchall()
            return [dict(r) for r in rows]

    def finalize_referral(self, ref_row_id: int, still_member: bool, reject_reason: str = "") -> dict[str, Any] | None:
        """Validates or rejects a matured referral idempotently.
        Also triggers 10-ref (+500) and 50-ref (+3000) milestone bonuses."""
        ref_reward = self.get_int_setting("referral_reward", 100)
        m10_bonus = self.get_int_setting("milestone_10_bonus", 500)
        m50_bonus = self.get_int_setting("milestone_50_bonus", 3000)
        now = utc_iso()
        with self._lock:
            r = self._conn.execute("SELECT * FROM referrals WHERE id=?", (ref_row_id,)).fetchone()
            if not r or r["status"] != "pending":
                return None
            referrer = self._conn.execute("SELECT * FROM users WHERE id=?", (r["referrer_id"],)).fetchone()
            referee = self._conn.execute("SELECT * FROM users WHERE id=?", (r["referee_id"],)).fetchone()
            if not referrer or not referee:
                return None

            self._begin()
            try:
                if not still_member or referee["status"] == "banned":
                    self._conn.execute(
                        "UPDATE referrals SET status='rejected', validated_at=?, reject_reason=? WHERE id=?",
                        (now, reject_reason or "Left required channel before 24h", ref_row_id),
                    )
                    self._commit()
                    return {"status": "rejected", "referrer_tg_id": referrer["telegram_id"], "reward": 0}

                self._conn.execute(
                    "UPDATE referrals SET status='valid', validated_at=? WHERE id=?",
                    (now, ref_row_id),
                )
                credited = self._credit_unlocked(
                    referrer["id"],
                    ref_reward,
                    "referral_bonus",
                    f"ref_{referee['id']}",
                    f"Valid referral: {referee['first_name']}",
                )
                real_valid_cnt = self._conn.execute(
                    "SELECT COUNT(*) AS c FROM referrals WHERE referrer_id=? AND status='valid'",
                    (referrer["id"],),
                ).fetchone()["c"]
                valid_cnt = max(0, real_valid_cnt + int(referrer["manual_ref_adjust"] or 0))
                milestone_awarded = 0
                if valid_cnt >= 10 and m10_bonus > 0:
                    if self._credit_unlocked(referrer["id"], m10_bonus, "milestone_bonus", "milestone_10", "10 valid referrals milestone"):
                        milestone_awarded += m10_bonus
                if valid_cnt >= 50 and m50_bonus > 0:
                    if self._credit_unlocked(referrer["id"], m50_bonus, "milestone_bonus", "milestone_50", "50 valid referrals milestone"):
                        milestone_awarded += m50_bonus
                self._commit()
                return {
                    "status": "valid",
                    "referrer_tg_id": referrer["telegram_id"],
                    "referrer_lang": referrer["language"],
                    "referrer_notif": referrer["notifications"],
                    "referee_name": referee["first_name"],
                    "reward": ref_reward if credited else 0,
                    "milestone_awarded": milestone_awarded,
                    "valid_count": valid_cnt,
                }
            except Exception:
                self._rollback()
                raise

    # ------------------------------------------------------------------
    # TASKS MODULE
    # ------------------------------------------------------------------
    def create_task(
        self,
        title: str,
        description: str,
        task_type: str,
        reward: int,
        link: str,
        channel_username: str = "",
        max_limit: int = 0,
        is_sponsor: int = 0,
        expires_at: str | None = None,
        admin_id: int | None = None,
    ) -> int:
        ch = channel_username.strip()
        if task_type == "join" and ch and not ch.startswith("@") and not ch.lstrip("-").isdigit():
            ch = f"@{ch}"
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO tasks(title, description, type, reward, link, channel_username,
                                  max_limit, is_sponsor, expires_at, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?)
                """,
                (title.strip(), description.strip(), task_type, int(reward), link.strip(),
                 ch, int(max_limit), int(is_sponsor), expires_at, utc_iso()),
            )
            tid = cur.lastrowid
            if admin_id is not None:
                self._log_admin_unlocked(admin_id, "create_task", str(tid), f"{title} ({task_type}, {reward})")
            return tid

    def get_task(self, task_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
            return dict(row) if row else None

    def list_all_tasks(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM tasks WHERE status!='deleted' ORDER BY id DESC").fetchall()
            return [dict(r) for r in rows]

    def set_task_status(self, task_id: int, status: str, admin_id: int) -> bool:
        with self._lock:
            cur = self._conn.execute("UPDATE tasks SET status=? WHERE id=?", (status, task_id))
            if cur.rowcount:
                self._log_admin_unlocked(admin_id, "task_status", str(task_id), status)
                return True
            return False

    def list_available_tasks_for_user(self, user_id: int) -> list[dict[str, Any]]:
        now = utc_iso()
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT t.*, tc.status AS user_status
                FROM tasks t
                LEFT JOIN task_completions tc ON tc.task_id = t.id AND tc.user_id = ?
                WHERE t.status='active'
                  AND (t.max_limit = 0 OR t.completed_count < t.max_limit)
                  AND (t.expires_at IS NULL OR t.expires_at = '' OR t.expires_at > ?)
                  AND (tc.status IS NULL OR tc.status IN ('started', 'pending', 'rejected'))
                ORDER BY t.id DESC
                """,
                (user_id, now),
            ).fetchall()
            return [dict(r) for r in rows]

    def start_task(self, task_id: int, user_id: int) -> dict[str, Any] | None:
        now = utc_iso()
        with self._lock:
            t = self._conn.execute("SELECT * FROM tasks WHERE id=? AND status='active'", (task_id,)).fetchone()
            if not t:
                return None
            if t["max_limit"] > 0 and t["completed_count"] >= t["max_limit"]:
                return None
            existing = self._conn.execute(
                "SELECT * FROM task_completions WHERE task_id=? AND user_id=?",
                (task_id, user_id),
            ).fetchone()
            if existing and existing["status"] == "approved":
                return None
            if not existing:
                self._conn.execute(
                    "INSERT INTO task_completions(task_id, user_id, status, started_at) VALUES (?, ?, 'started', ?)",
                    (task_id, user_id, now),
                )
            elif existing["status"] == "rejected":
                self._conn.execute(
                    "UPDATE task_completions SET status='started', started_at=?, review_reason='' WHERE id=?",
                    (now, existing["id"]),
                )
            row = self._conn.execute(
                "SELECT * FROM task_completions WHERE task_id=? AND user_id=?",
                (task_id, user_id),
            ).fetchone()
            return dict(row)

    def submit_task_proof(self, task_id: int, user_id: int, file_id: str, note: str = "") -> bool:
        now = utc_iso()
        with self._lock:
            t = self._conn.execute("SELECT id, type FROM tasks WHERE id=? AND status='active'", (task_id,)).fetchone()
            if not t or t["type"] != "proof":
                return False
            self._conn.execute(
                """
                INSERT INTO task_completions(task_id, user_id, status, proof_file_id, proof_note, started_at, completed_at)
                VALUES (?, ?, 'pending', ?, ?, ?, ?)
                ON CONFLICT(task_id, user_id) DO UPDATE SET
                    status='pending', proof_file_id=excluded.proof_file_id, proof_note=excluded.proof_note, completed_at=excluded.completed_at
                WHERE task_completions.status != 'approved'
                """,
                (task_id, user_id, file_id, note, now, now),
            )
            return True

    def list_pending_proofs(self, limit: int = 10) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT tc.*, t.title AS task_title, t.reward AS task_reward,
                       u.telegram_id AS user_tg_id, u.username, u.first_name
                FROM task_completions tc
                JOIN tasks t ON t.id = tc.task_id
                JOIN users u ON u.id = tc.user_id
                WHERE tc.status='pending'
                ORDER BY tc.id ASC LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def complete_task(
        self,
        task_id: int,
        user_id: int,
        reviewed_by: int | None = None,
    ) -> tuple[bool, dict[str, Any]]:
        """Atomically approves a task completion, credits user (with rank multiplier),
        increments task completed_count, and optionally credits referrer commission."""
        now = utc_iso()
        comm_enabled = self.get_setting("referral_commission_enabled", "1") == "1"
        comm_pct = self.get_int_setting("referral_commission_pct", 5)

        with self._lock:
            t = self._conn.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
            u = self._conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
            if not t or not u:
                return False, {"error": "not_found"}
            if t["max_limit"] > 0 and t["completed_count"] >= t["max_limit"]:
                return False, {"error": "quota_full"}

            tc = self._conn.execute(
                "SELECT * FROM task_completions WHERE task_id=? AND user_id=?",
                (task_id, user_id),
            ).fetchone()
            if tc and tc["status"] == "approved":
                return False, {"error": "already_completed"}

            _, mult = get_rank(u["total_earned"])
            reward = int(round(t["reward"] * mult))
            ref_id = f"task_{task_id}"

            self._begin()
            try:
                if tc:
                    self._conn.execute(
                        "UPDATE task_completions SET status='approved', completed_at=?, reviewed_by=? WHERE id=?",
                        (now, reviewed_by, tc["id"]),
                    )
                else:
                    self._conn.execute(
                        "INSERT INTO task_completions(task_id, user_id, status, started_at, completed_at, reviewed_by) "
                        "VALUES (?, ?, 'approved', ?, ?, ?)",
                        (task_id, user_id, now, now, reviewed_by),
                    )
                credited = self._credit_unlocked(u["id"], reward, "task_reward", ref_id, f"Task: {t['title']}")
                if not credited:
                    self._rollback()
                    return False, {"error": "already_completed"}
                self._conn.execute("UPDATE tasks SET completed_count = completed_count + 1 WHERE id=?", (task_id,))

                # Referral commission (optional 5% of referee's task earnings)
                comm_info = None
                if comm_enabled and comm_pct > 0 and u["referrer_id"]:
                    comm_amt = (reward * comm_pct) // 100
                    if comm_amt > 0:
                        ref_u = self._conn.execute("SELECT id, telegram_id, notifications, language FROM users WHERE id=?", (u["referrer_id"],)).fetchone()
                        if ref_u:
                            self._credit_unlocked(
                                ref_u["id"],
                                comm_amt,
                                "referral_commission",
                                f"comm_u{u['id']}_t{task_id}",
                                f"{comm_pct}% commission from {u['first_name']}",
                            )
                            comm_info = {"referrer_tg_id": ref_u["telegram_id"], "amount": comm_amt}

                if reviewed_by is not None:
                    self._log_admin_unlocked(reviewed_by, "approve_task_proof", f"task:{task_id}/user:{u['telegram_id']}", f"reward={reward}")
                self._commit()
                return True, {
                    "reward": reward,
                    "task_title": t["title"],
                    "user_tg_id": u["telegram_id"],
                    "user_lang": u["language"],
                    "commission": comm_info,
                }
            except Exception:
                self._rollback()
                raise

    def reject_task_proof(self, task_id: int, user_id: int, reason: str, admin_id: int) -> dict[str, Any] | None:
        with self._lock:
            u = self._conn.execute("SELECT telegram_id, language FROM users WHERE id=?", (user_id,)).fetchone()
            t = self._conn.execute("SELECT title FROM tasks WHERE id=?", (task_id,)).fetchone()
            if not u or not t:
                return None
            cur = self._conn.execute(
                "UPDATE task_completions SET status='rejected', review_reason=?, reviewed_by=?, completed_at=? "
                "WHERE task_id=? AND user_id=? AND status='pending'",
                (reason.strip() or "Invalid proof", admin_id, utc_iso(), task_id, user_id),
            )
            if cur.rowcount:
                self._log_admin_unlocked(admin_id, "reject_task_proof", f"task:{task_id}/user:{u['telegram_id']}", reason)
                return {"user_tg_id": u["telegram_id"], "user_lang": u["language"], "task_title": t["title"]}
            return None

    # ------------------------------------------------------------------
    # PROMO CODES
    # ------------------------------------------------------------------
    def create_promo(self, code: str, reward: int, max_uses: int, expires_at: str | None, admin_id: int) -> tuple[bool, str]:
        c = code.strip().upper()
        if not c or reward <= 0 or max_uses <= 0:
            return False, "Invalid promo values"
        with self._lock:
            try:
                self._conn.execute(
                    "INSERT INTO promo_codes(code, reward, max_uses, expires_at, active, created_at) VALUES (?, ?, ?, ?, 1, ?)",
                    (c, int(reward), int(max_uses), expires_at, utc_iso()),
                )
                self._log_admin_unlocked(admin_id, "create_promo", c, f"reward={reward} max={max_uses}")
                return True, c
            except sqlite3.IntegrityError:
                return False, "Promo code already exists"

    def list_promos(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self._conn.execute("SELECT * FROM promo_codes ORDER BY id DESC LIMIT 30").fetchall()]

    def redeem_promo(self, telegram_id: int, code: str) -> tuple[bool, dict[str, Any]]:
        c = code.strip().upper()
        now = utc_iso()
        with self._lock:
            u = self._conn.execute("SELECT id FROM users WHERE telegram_id=?", (telegram_id,)).fetchone()
            p = self._conn.execute("SELECT * FROM promo_codes WHERE code=? AND active=1", (c,)).fetchone()
            if not u or not p:
                return False, {"error": "invalid"}
            if p["expires_at"] and p["expires_at"] <= now:
                return False, {"error": "expired"}
            if p["used_count"] >= p["max_uses"]:
                return False, {"error": "limit_full"}
            already = self._conn.execute(
                "SELECT 1 FROM promo_redemptions WHERE promo_id=? AND user_id=?",
                (p["id"], u["id"]),
            ).fetchone()
            if already:
                return False, {"error": "already_used"}

            self._begin()
            try:
                self._conn.execute(
                    "INSERT INTO promo_redemptions(promo_id, user_id, redeemed_at) VALUES (?, ?, ?)",
                    (p["id"], u["id"], now),
                )
                self._conn.execute("UPDATE promo_codes SET used_count = used_count + 1 WHERE id=?", (p["id"],))
                self._credit_unlocked(u["id"], p["reward"], "promo_code", f"promo_{p['id']}", f"Promo: {c}")
                self._commit()
                return True, {"reward": p["reward"], "code": c}
            except Exception:
                self._rollback()
                raise

    # ------------------------------------------------------------------
    # WITHDRAWAL SYSTEM & ANTI-FRAUD
    # ------------------------------------------------------------------
    def check_withdrawal_eligibility(self, telegram_id: int, is_channel_member: bool) -> dict[str, Any]:
        u = self.get_user(telegram_id)
        if not u:
            return {"eligible": False, "missing": ["Account not found"]}

        min_bal = self.get_int_setting("min_withdraw_tokens", 1000)
        max_bal = self.get_int_setting("max_withdraw_tokens", 50000)
        min_refs = self.get_int_setting("min_withdraw_referrals", 3)
        min_age = self.get_int_setting("min_account_age_days", 3)
        weekly_cap = self.get_int_setting("withdraw_weekly_user_cap", 100000)
        daily_cap = self.get_int_setting("withdraw_daily_cap_tokens", 500000)

        ref_stats = self.get_referral_stats(u["id"])
        joined_dt = parse_utc(u["joined_at"]) or utc_now()
        age_days = (utc_now() - joined_dt).total_seconds() / 86400.0

        with self._lock:
            has_pending = self._conn.execute(
                "SELECT code FROM withdrawals WHERE user_id=? AND status IN ('pending', 'processing') LIMIT 1",
                (u["id"],),
            ).fetchone()
            wk_cut = utc_iso(utc_now() - timedelta(days=7))
            wk_used = self._conn.execute(
                "SELECT COALESCE(SUM(amount),0) AS s FROM withdrawals WHERE user_id=? AND status IN ('pending','processing','paid') AND created_at>=?",
                (u["id"], wk_cut),
            ).fetchone()["s"]
            day_cut = utc_iso(utc_now() - timedelta(days=1))
            day_used = self._conn.execute(
                "SELECT COALESCE(SUM(amount),0) AS s FROM withdrawals WHERE status IN ('pending','processing','paid') AND created_at>=?",
                (day_cut,),
            ).fetchone()["s"]

        missing_en: list[str] = []
        missing_hi: list[str] = []

        if u["status"] == "banned":
            missing_en.append(f"Account is banned ({u['ban_reason'] or 'Contact support'})")
            missing_hi.append(f"आपका अकाउंट बैन है ({u['ban_reason'] or 'सपोर्ट से संपर्क करें'})")
        if u["status"] == "flagged":
            missing_en.append("Account under manual review (contact Support)")
            missing_hi.append("आपका अकाउंट मैन्युअल रिव्यू में है (सपोर्ट से संपर्क करें)")
        if not is_channel_member:
            missing_en.append("Rejoin the required channel(s) first")
            missing_hi.append("पहले ज़रूरी चैनल दोबारा जॉइन करें")
        if u["balance"] < min_bal:
            need = min_bal - u["balance"]
            missing_en.append(f"{need:,} more tokens (min {min_bal:,})")
            missing_hi.append(f"{need:,} और टोकन (न्यूनतम {min_bal:,})")
        if ref_stats["valid"] < min_refs:
            need_r = min_refs - ref_stats["valid"]
            missing_en.append(f"{need_r} more valid referral(s) (min {min_refs})")
            missing_hi.append(f"{need_r} और वैलिड रेफरल (न्यूनतम {min_refs})")
        if age_days < min_age:
            need_d = max(1, int((min_age - age_days) + 0.999))
            missing_en.append(f"Account age must be at least {min_age} days ({need_d}d left)")
            missing_hi.append(f"अकाउंट कम से कम {min_age} दिन पुराना होना चाहिए ({need_d} दिन बाकी)")
        if not u["payout_method"] or not u["payout_details"]:
            missing_en.append("Save a payout method (UPI/Paytm/Bank) in Settings or Withdraw flow")
            missing_hi.append("पेआउट मेथड (UPI/Paytm/Bank) सेव करें")
        if has_pending:
            missing_en.append(f"Active pending request exists ({has_pending['code']})")
            missing_hi.append(f"एक रिक्वेस्ट पहले से पेंडिंग है ({has_pending['code']})")
        if wk_used + min_bal > weekly_cap:
            missing_en.append("Weekly withdrawal limit reached")
            missing_hi.append("साप्ताहिक निकासी सीमा पूरी हो गई है")
        if day_used + min_bal > daily_cap:
            missing_en.append("Daily platform withdrawal cap reached — try tomorrow")
            missing_hi.append("आज की निकासी सीमा पूरी हो गई — कल प्रयास करें")

        return {
            "eligible": len(missing_en) == 0,
            "missing_en": missing_en,
            "missing_hi": missing_hi,
            "user": u,
            "ref_stats": ref_stats,
            "min_bal": min_bal,
            "max_bal": max_bal,
        }

    def create_withdrawal(
        self,
        telegram_id: int,
        amount: int,
        method: str,
        details: str,
        is_channel_member: bool,
    ) -> tuple[bool, dict[str, Any]]:
        amount = int(amount)
        elig = self.check_withdrawal_eligibility(telegram_id, is_channel_member)
        # Allow creating withdrawal if only payout_method was missing and now provided inline
        if not elig["eligible"]:
            hard_blocks = [m for m in elig["missing_en"] if "Save a payout method" not in m]
            if hard_blocks or not details.strip():
                return False, {"error": "ineligible", "missing_en": elig["missing_en"], "missing_hi": elig["missing_hi"]}

        fee = self.get_int_setting("withdraw_fee_tokens", 0)
        rate = max(1, self.get_int_setting("tokens_per_rupee", 100))
        large_flag = self.get_int_setting("large_withdraw_flag_tokens", 50000)
        fp = normalize_payout_details(method, details)

        with self._lock:
            u = self._conn.execute("SELECT * FROM users WHERE telegram_id=?", (telegram_id,)).fetchone()
            max_bal = elig.get("max_bal", self.get_int_setting("max_withdraw_tokens", 50000))
            if not u or amount < elig["min_bal"] or amount > max_bal or amount > u["balance"]:
                return False, {"error": "invalid_amount", "min_bal": elig["min_bal"], "max_bal": max_bal}
            net_tokens = max(0, amount - fee)
            rupees = f"{net_tokens / rate:.2f}"

            other_cnt = self._conn.execute(
                "SELECT COUNT(*) AS c FROM users WHERE payout_fingerprint=? AND id!=?",
                (fp, u["id"]),
            ).fetchone()["c"]
            flags = []
            if other_cnt > 0:
                flags.append(f"Duplicate payout used by {other_cnt} other account(s)")
            if amount >= large_flag:
                flags.append(f"Large withdrawal >= {large_flag:,} tokens")
            flagged = 1 if flags else 0
            flag_reason = "; ".join(flags)

            now = utc_iso()
            self._begin()
            try:
                # Re-check pending inside lock
                p_row = self._conn.execute(
                    "SELECT id FROM withdrawals WHERE user_id=? AND status IN ('pending','processing')",
                    (u["id"],),
                ).fetchone()
                if p_row:
                    self._rollback()
                    return False, {"error": "already_pending"}

                self._conn.execute(
                    "UPDATE users SET balance=balance-?, pending_balance=pending_balance+?, "
                    "payout_method=?, payout_details=?, payout_fingerprint=? WHERE id=? AND balance>=?",
                    (amount, amount, method, details.strip(), fp, u["id"], amount),
                )
                if self._conn.execute("SELECT changes() AS ch").fetchone()["ch"] == 0:
                    self._rollback()
                    return False, {"error": "insufficient_balance"}

                cur = self._conn.execute(
                    """
                    INSERT INTO withdrawals(code, user_id, amount, fee, net_tokens, rupee_amount,
                                            method, details, payout_fingerprint, status,
                                            flagged, flag_reason, created_at, updated_at)
                    VALUES ('TMP', ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?, ?)
                    """,
                    (u["id"], amount, fee, net_tokens, rupees, method, details.strip(), fp, flagged, flag_reason, now, now),
                )
                wid = cur.lastrowid
                code = f"WD-{wid:06d}"
                self._conn.execute("UPDATE withdrawals SET code=? WHERE id=?", (code, wid))
                self._conn.execute(
                    "INSERT INTO transactions(user_id, type, amount, ref_id, note, status, created_at) "
                    "VALUES (?, 'withdraw_lock', ?, ?, ?, 'pending', ?)",
                    (u["id"], -amount, code, f"Withdrawal {code} ({method})", now),
                )
                self._commit()
                row = self._conn.execute("SELECT * FROM withdrawals WHERE id=?", (wid,)).fetchone()
                return True, dict(row)
            except Exception:
                self._rollback()
                raise

    def get_withdrawal(self, wid_or_code: int | str) -> dict[str, Any] | None:
        with self._lock:
            if isinstance(wid_or_code, int) or str(wid_or_code).isdigit():
                row = self._conn.execute(
                    "SELECT w.*, u.telegram_id AS user_tg_id, u.username, u.first_name, u.language "
                    "FROM withdrawals w JOIN users u ON u.id=w.user_id WHERE w.id=?",
                    (int(wid_or_code),),
                ).fetchone()
            else:
                row = self._conn.execute(
                    "SELECT w.*, u.telegram_id AS user_tg_id, u.username, u.first_name, u.language "
                    "FROM withdrawals w JOIN users u ON u.id=w.user_id WHERE UPPER(w.code)=UPPER(?)",
                    (str(wid_or_code),),
                ).fetchone()
            return dict(row) if row else None

    def list_withdrawals(self, status: str | None = None, limit: int = 15) -> list[dict[str, Any]]:
        with self._lock:
            if status:
                rows = self._conn.execute(
                    "SELECT w.*, u.telegram_id AS user_tg_id, u.username, u.first_name "
                    "FROM withdrawals w JOIN users u ON u.id=w.user_id WHERE w.status=? ORDER BY w.id ASC LIMIT ?",
                    (status, limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT w.*, u.telegram_id AS user_tg_id, u.username, u.first_name "
                    "FROM withdrawals w JOIN users u ON u.id=w.user_id ORDER BY w.id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            return [dict(r) for r in rows]

    def list_user_withdrawals(self, user_id: int, limit: int = 10) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM withdrawals WHERE user_id=? ORDER BY id DESC LIMIT ?",
                (user_id, limit),
            ).fetchall()
            return [dict(r) for r in rows]

    def update_withdrawal_status(
        self,
        wid: int,
        new_status: str,
        admin_id: int | None = None,
        reason: str = "",
        txn_ref: str = "",
        by_user_tg_id: int | None = None,
    ) -> tuple[bool, dict[str, Any]]:
        """Handles Pending -> Processing -> Paid | Rejected | Cancelled safely."""
        if new_status not in ("processing", "paid", "rejected", "cancelled"):
            return False, {"error": "invalid_status"}
        now = utc_iso()
        with self._lock:
            w = self._conn.execute(
                "SELECT w.*, u.telegram_id AS user_tg_id, u.language FROM withdrawals w JOIN users u ON u.id=w.user_id WHERE w.id=?",
                (wid,),
            ).fetchone()
            if not w:
                return False, {"error": "not_found"}
            cur_status = w["status"]

            if new_status == "cancelled":
                if cur_status != "pending":
                    return False, {"error": "cannot_cancel"}
                if by_user_tg_id is not None and w["user_tg_id"] != by_user_tg_id:
                    return False, {"error": "forbidden"}
            elif new_status == "processing":
                if cur_status != "pending":
                    return False, {"error": f"bad_transition_{cur_status}"}
            elif new_status in ("paid", "rejected"):
                if cur_status not in ("pending", "processing"):
                    return False, {"error": f"bad_transition_{cur_status}"}

            self._begin()
            try:
                self._conn.execute(
                    "UPDATE withdrawals SET status=?, admin_id=COALESCE(?, admin_id), "
                    "reason=CASE WHEN ?!='' THEN ? ELSE reason END, "
                    "txn_ref=CASE WHEN ?!='' THEN ? ELSE txn_ref END, updated_at=? WHERE id=?",
                    (new_status, admin_id, reason, reason, txn_ref, txn_ref, now, wid),
                )
                if new_status == "paid":
                    self._conn.execute(
                        "UPDATE users SET pending_balance=MAX(0, pending_balance-?), total_withdrawn=total_withdrawn+? WHERE id=?",
                        (w["amount"], w["amount"], w["user_id"]),
                    )
                    self._conn.execute(
                        "UPDATE transactions SET status='paid', note=? WHERE user_id=? AND ref_id=?",
                        (f"Paid {w['code']} ref={txn_ref}" if txn_ref else f"Paid {w['code']}", w["user_id"], w["code"]),
                    )
                elif new_status in ("rejected", "cancelled"):
                    # Release locked pending_balance and refund via idempotent ledger credit
                    self._conn.execute(
                        "UPDATE users SET pending_balance=MAX(0, pending_balance-?) WHERE id=?",
                        (w["amount"], w["user_id"]),
                    )
                    self._conn.execute(
                        "UPDATE transactions SET status=? WHERE user_id=? AND ref_id=?",
                        (new_status, w["user_id"], w["code"]),
                    )
                    self._credit_unlocked(
                        w["user_id"],
                        w["amount"],
                        "withdraw_refund",
                        f"refund_{w['code']}",
                        f"Refund {w['code']}: {reason or new_status}",
                        count_as_earned=False,
                    )
                if admin_id is not None:
                    self._log_admin_unlocked(admin_id, f"withdraw_{new_status}", w["code"], f"ref={txn_ref} reason={reason}")
                self._commit()
                updated = self._conn.execute(
                    "SELECT w.*, u.telegram_id AS user_tg_id, u.language FROM withdrawals w JOIN users u ON u.id=w.user_id WHERE w.id=?",
                    (wid,),
                ).fetchone()
                return True, dict(updated)
            except Exception:
                self._rollback()
                raise

    # ------------------------------------------------------------------
    # SUPPORT TICKETS
    # ------------------------------------------------------------------
    def create_ticket(self, telegram_id: int, message: str) -> dict[str, Any] | None:
        now = utc_iso()
        with self._lock:
            u = self._conn.execute("SELECT id FROM users WHERE telegram_id=?", (telegram_id,)).fetchone()
            if not u:
                return None
            self._begin()
            try:
                cur = self._conn.execute(
                    "INSERT INTO tickets(code, user_id, message, status, created_at, updated_at) "
                    "VALUES ('TMP', ?, ?, 'open', ?, ?)",
                    (u["id"], message.strip(), now, now),
                )
                tid = cur.lastrowid
                code = f"SUP-{tid:06d}"
                self._conn.execute("UPDATE tickets SET code=? WHERE id=?", (code, tid))
                self._commit()
                row = self._conn.execute("SELECT * FROM tickets WHERE id=?", (tid,)).fetchone()
                return dict(row)
            except Exception:
                self._rollback()
                raise

    def list_open_tickets(self, limit: int = 10) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT t.*, u.telegram_id AS user_tg_id, u.username, u.first_name "
                "FROM tickets t JOIN users u ON u.id=t.user_id WHERE t.status='open' ORDER BY t.id ASC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def reply_ticket(self, tid: int, reply_text: str, admin_id: int) -> dict[str, Any] | None:
        now = utc_iso()
        with self._lock:
            t = self._conn.execute(
                "SELECT t.*, u.telegram_id AS user_tg_id, u.language FROM tickets t JOIN users u ON u.id=t.user_id WHERE t.id=?",
                (tid,),
            ).fetchone()
            if not t:
                return None
            prev = t["replies"]
            new_replies = f"{prev}\n[{now}] Admin: {reply_text.strip()}".strip()
            self._conn.execute(
                "UPDATE tickets SET status='answered', replies=?, admin_id=?, updated_at=? WHERE id=?",
                (new_replies, admin_id, now, tid),
            )
            self._log_admin_unlocked(admin_id, "reply_ticket", t["code"], reply_text[:120])
            return dict(self._conn.execute(
                "SELECT t.*, u.telegram_id AS user_tg_id, u.language FROM tickets t JOIN users u ON u.id=t.user_id WHERE t.id=?",
                (tid,),
            ).fetchone())

    # ------------------------------------------------------------------
    # LEADERBOARD, STATS, BROADCAST & EXPORTS
    # ------------------------------------------------------------------
    def leaderboard_earners(self, weekly: bool = False, limit: int = 10) -> list[dict[str, Any]]:
        with self._lock:
            if weekly:
                cut = utc_iso(utc_now() - timedelta(days=7))
                rows = self._conn.execute(
                    """
                    SELECT u.first_name, u.username, u.telegram_id, SUM(t.amount) AS score
                    FROM transactions t JOIN users u ON u.id=t.user_id
                    WHERE t.amount > 0 AND t.type != 'withdraw_refund' AND t.created_at >= ?
                    GROUP BY u.id ORDER BY score DESC LIMIT ?
                    """,
                    (cut, limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT first_name, username, telegram_id, total_earned AS score "
                    "FROM users ORDER BY total_earned DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            return [dict(r) for r in rows]

    def leaderboard_referrers(self, weekly: bool = False, limit: int = 10) -> list[dict[str, Any]]:
        with self._lock:
            if weekly:
                cut = utc_iso(utc_now() - timedelta(days=7))
                rows = self._conn.execute(
                    """
                    SELECT u.first_name, u.username, u.telegram_id, COUNT(r.id) AS score
                    FROM referrals r JOIN users u ON u.id=r.referrer_id
                    WHERE r.status='valid' AND r.validated_at >= ?
                    GROUP BY u.id ORDER BY score DESC LIMIT ?
                    """,
                    (cut, limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    """
                    SELECT u.first_name, u.username, u.telegram_id,
                           MAX(0, COUNT(r.id) + COALESCE(u.manual_ref_adjust, 0)) AS score
                    FROM users u
                    LEFT JOIN referrals r ON r.referrer_id=u.id AND r.status='valid'
                    GROUP BY u.id
                    HAVING score > 0
                    ORDER BY score DESC LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            return [dict(r) for r in rows]

    def get_stats(self) -> dict[str, Any]:
        today_cut = utc_iso(utc_now() - timedelta(days=1))
        with self._lock:
            total_users = self._conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
            verified_users = self._conn.execute("SELECT COUNT(*) AS c FROM users WHERE verified=1").fetchone()["c"]
            active_today = self._conn.execute("SELECT COUNT(*) AS c FROM users WHERE last_active_at>=?", (today_cut,)).fetchone()["c"]
            tokens_issued = self._conn.execute("SELECT COALESCE(SUM(total_earned),0) AS s FROM users").fetchone()["s"]
            wd_paid = self._conn.execute("SELECT COALESCE(SUM(amount),0) AS s FROM withdrawals WHERE status='paid'").fetchone()["s"]
            wd_pending_cnt = self._conn.execute("SELECT COUNT(*) AS c FROM withdrawals WHERE status IN ('pending','processing')").fetchone()["c"]
            open_tickets = self._conn.execute("SELECT COUNT(*) AS c FROM tickets WHERE status='open'").fetchone()["c"]
            pending_proofs = self._conn.execute("SELECT COUNT(*) AS c FROM task_completions WHERE status='pending'").fetchone()["c"]
            flagged_users = self._conn.execute("SELECT COUNT(*) AS c FROM users WHERE status='flagged'").fetchone()["c"]
            return {
                "total_users": total_users,
                "verified_users": verified_users,
                "active_today": active_today,
                "tokens_issued": tokens_issued,
                "wd_paid": wd_paid,
                "wd_pending_cnt": wd_pending_cnt,
                "open_tickets": open_tickets,
                "pending_proofs": pending_proofs,
                "flagged_users": flagged_users,
            }

    def get_broadcast_recipients(self, segment: str = "all") -> list[int]:
        with self._lock:
            if segment == "en":
                rows = self._conn.execute("SELECT telegram_id FROM users WHERE status!='banned' AND language='en'").fetchall()
            elif segment == "hi":
                rows = self._conn.execute("SELECT telegram_id FROM users WHERE status!='banned' AND language='hi'").fetchall()
            elif segment == "verified":
                rows = self._conn.execute("SELECT telegram_id FROM users WHERE status!='banned' AND verified=1").fetchall()
            elif segment == "active7":
                cut = utc_iso(utc_now() - timedelta(days=7))
                rows = self._conn.execute("SELECT telegram_id FROM users WHERE status!='banned' AND last_active_at>=?", (cut,)).fetchall()
            else:
                rows = self._conn.execute("SELECT telegram_id FROM users WHERE status!='banned'").fetchall()
            return [r["telegram_id"] for r in rows]

    def get_users_for_daily_reminder(self) -> list[dict[str, Any]]:
        today_key = utc_now().strftime("%Y-%m-%d")
        cut = utc_iso(utc_now() - timedelta(hours=24))
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT telegram_id, language, first_name FROM users
                WHERE verified=1 AND notifications=1 AND status!='banned'
                  AND (last_daily_at IS NULL OR last_daily_at <= ?)
                  AND (last_daily_reminded_date IS NULL OR last_daily_reminded_date != ?)
                LIMIT 200
                """,
                (cut, today_key),
            ).fetchall()
            return [dict(r) for r in rows]

    def mark_daily_reminded(self, telegram_id: int) -> None:
        today_key = utc_now().strftime("%Y-%m-%d")
        with self._lock:
            self._conn.execute("UPDATE users SET last_daily_reminded_date=? WHERE telegram_id=?", (today_key, telegram_id))

    def export_users_csv(self) -> Path:
        EXPORT_DIR.mkdir(parents=True, exist_ok=True)
        out = EXPORT_DIR / f"users_{utc_now().strftime('%Y%m%d_%H%M%S')}.csv"
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, telegram_id, username, first_name, joined_at, verified, balance, pending_balance, "
                "total_earned, total_withdrawn, streak_count, payout_method, payout_details, language, status, flag_reason "
                "FROM users ORDER BY id ASC"
            ).fetchall()
        with open(out, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            if rows:
                writer.writerow(rows[0].keys())
                for r in rows:
                    writer.writerow(list(r))
            else:
                writer.writerow(["id", "telegram_id", "username", "first_name", "balance"])
        return out

    def export_withdrawals_csv(self) -> Path:
        EXPORT_DIR.mkdir(parents=True, exist_ok=True)
        out = EXPORT_DIR / f"withdrawals_{utc_now().strftime('%Y%m%d_%H%M%S')}.csv"
        with self._lock:
            rows = self._conn.execute(
                "SELECT w.code, u.telegram_id, u.username, w.amount, w.fee, w.net_tokens, w.rupee_amount, "
                "w.method, w.details, w.status, w.flagged, w.flag_reason, w.txn_ref, w.reason, w.created_at, w.updated_at "
                "FROM withdrawals w JOIN users u ON u.id=w.user_id ORDER BY w.id DESC"
            ).fetchall()
        with open(out, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            if rows:
                writer.writerow(rows[0].keys())
                for r in rows:
                    writer.writerow(list(r))
            else:
                writer.writerow(["code", "telegram_id", "amount", "method", "details", "status"])
        return out

    def backup_database(self) -> Path:
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        dest = BACKUP_DIR / f"priyanka_grow_{utc_now().strftime('%Y%m%d')}.db"
        with self._lock:
            # SQLite online backup API guarantees consistent snapshot even under WAL
            bconn = sqlite3.connect(str(dest))
            self._conn.backup(bconn)
            bconn.close()
        # Keep last 14 daily backups
        backups = sorted(BACKUP_DIR.glob("priyanka_grow_*.db"))
        for old in backups[:-14]:
            try:
                old.unlink()
            except OSError:
                pass
        return dest
