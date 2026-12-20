"""
Money Monk (@monymonkearn_bot) — Full Web Admin Dashboard (FastAPI + Uvicorn).
Runs locally on http://127.0.0.1:8787 connected directly to the live SQLite WAL database.
Includes: Overview, Ranks, Users (+ AI Risk Check), Withdrawals Queue (with live Telegram alerts),
Tasks CRUD, Screenshot Proofs (+ Gemini Vision AI Check), Required Channels,
Live Custom Messages Editor (+ AI Draft), Promo Codes, Support Tickets, Broadcasts,
Min/Max Withdrawal & Economy Settings, CSV Exports & DB Backups.
"""
from __future__ import annotations

import base64
import html
import logging
import os
import secrets
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel

import ai_helper
from config import BOT_TOKEN, DASHBOARD_HOST, DASHBOARD_PORT, DB_PATH
from db import Database
from i18n import STRINGS, tr

logger = logging.getLogger("money_monk_dashboard")
BASE_DIR = Path(__file__).resolve().parent
UI_FILE = BASE_DIR / "dashboard_ui.html"

app = FastAPI(title="Money Monk Admin Dashboard")
db = Database(DB_PATH)
DASHBOARD_PASSWORD = os.getenv("DASHBOARD_PASSWORD", "").strip()


@app.middleware("http")
async def optional_basic_auth(request: Request, call_next):
    # Keeps local 127.0.0.1 instant; protects cloud/Railway deployments when DASHBOARD_PASSWORD is set.
    if DASHBOARD_PASSWORD and request.url.path != "/health":
        auth = request.headers.get("authorization", "")
        ok = False
        if auth.lower().startswith("basic "):
            try:
                decoded = base64.b64decode(auth.split(" ", 1)[1]).decode("utf-8")
                _, pwd = decoded.split(":", 1)
                ok = secrets.compare_digest(pwd, DASHBOARD_PASSWORD)
            except Exception:
                ok = False
        if not ok:
            return Response(
                content="Authentication required",
                status_code=401,
                headers={"WWW-Authenticate": 'Basic realm="Money Monk Admin"'},
            )
    return await call_next(request)


@app.get("/health")
async def health():
    return {"ok": True}

CUSTOMIZABLE_KEYS = [
    ("welcome_msg", "Welcome Message"),
    ("join_gate_msg", "Channel Join Gate Message"),
    ("bonus_credited_line", "Welcome Bonus Credited Line"),
    ("earn_menu", "Earn Tokens Menu"),
    ("daily_claimed", "Daily Bonus Claimed"),
    ("wallet_msg", "Wallet Card"),
    ("refer_msg", "Refer & Earn Screen"),
    ("how_msg", "How It Works Guide"),
    ("faq_msg", "FAQ Message"),
    ("support_menu", "Support Menu"),
]


async def _tg_send(chat_id: int, text: str, reply_markup: dict[str, Any] | None = None) -> bool:
    if not BOT_TOKEN:
        return False
    payload: dict[str, Any] = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", json=payload)
            return r.status_code == 200
    except Exception as exc:
        logger.warning("Telegram send error: %s", exc)
        return False


async def _tg_fetch_file(file_id: str) -> tuple[bytes, str] | None:
    if not BOT_TOKEN or not file_id:
        return None
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.get(f"https://api.telegram.org/bot{BOT_TOKEN}/getFile", params={"file_id": file_id})
            if r.status_code != 200:
                return None
            fp = r.json().get("result", {}).get("file_path")
            if not fp:
                return None
            fr = await client.get(f"https://api.telegram.org/file/bot{BOT_TOKEN}/{fp}")
            if fr.status_code != 200:
                return None
            mime = "image/png" if fp.lower().endswith(".png") else "image/jpeg"
            return fr.content, mime
    except Exception as exc:
        logger.warning("Telegram getFile error: %s", exc)
        return None


# ------------------------------------------------------------------
# UI PAGE
# ------------------------------------------------------------------
@app.get("/", response_class=HTMLResponse)
async def index():
    return HTMLResponse(UI_FILE.read_text(encoding="utf-8"))


# ------------------------------------------------------------------
# OVERVIEW & STATS
# ------------------------------------------------------------------
@app.get("/api/overview")
async def api_overview():
    st = db.get_stats()
    settings = db.all_settings()
    rate = max(1, int(float(settings.get("tokens_per_rupee", "100") or 100)))
    return {
        "stats": st,
        "rate": rate,
        "ranks": db.get_rank_distribution(),
        "ai": ai_helper.ai_status(),
        "top_earners": db.leaderboard_earners(weekly=False, limit=5),
        "top_referrers": db.leaderboard_referrers(weekly=False, limit=5),
        "settings_quick": {
            "min_withdraw_tokens": settings.get("min_withdraw_tokens", "1000"),
            "max_withdraw_tokens": settings.get("max_withdraw_tokens", "50000"),
            "tokens_per_rupee": settings.get("tokens_per_rupee", "100"),
            "welcome_bonus": settings.get("welcome_bonus", "50"),
            "daily_bonus": settings.get("daily_bonus", "10"),
            "referral_reward": settings.get("referral_reward", "100"),
            "maintenance_mode": settings.get("maintenance_mode", "0"),
            "ai_enabled": settings.get("ai_enabled", "1"),
        },
        "admin_logs": db.list_admin_logs(limit=15),
    }


# ------------------------------------------------------------------
# USERS
# ------------------------------------------------------------------
@app.get("/api/users")
async def api_users(q: str = "", status: str = "", limit: int = 80):
    return {"users": db.list_users_dashboard(search=q, status=status, limit=limit)}


class AdjustPayload(BaseModel):
    telegram_id: int
    delta: int
    reason: str = "Dashboard adjustment"


@app.post("/api/users/adjust")
async def api_user_adjust(body: AdjustPayload):
    ok, new_bal = db.admin_adjust_balance(body.telegram_id, body.delta, body.reason, admin_id=0)
    if not ok:
        raise HTTPException(400, "Could not adjust balance (negative or user not found)")
    sign = "+" if body.delta > 0 else ""
    await _tg_send(body.telegram_id, f"💰 <b>Wallet Update</b>\nAdjustment: <b>{sign}{body.delta:,} tk</b>\nNote: {html.escape(body.reason)}\nNew Balance: <b>{new_bal:,} tk</b>")
    return {"ok": True, "new_balance": new_bal}


class BanPayload(BaseModel):
    telegram_id: int
    action: str  # ban | unban
    reason: str = "Policy violation"


@app.post("/api/users/status")
async def api_user_status(body: BanPayload):
    if body.action == "ban":
        ok = db.ban_user(body.telegram_id, body.reason, admin_id=0)
    else:
        ok = db.unban_user(body.telegram_id, admin_id=0)
    return {"ok": ok}


@app.get("/api/users/{telegram_id}/risk")
async def api_user_risk(telegram_id: int):
    u = db.get_user(telegram_id)
    if not u:
        raise HTTPException(404, "User not found")
    ref_stats = db.get_referral_stats(u["id"])
    wds = db.list_user_withdrawals(u["id"], limit=10)
    dup_cnt = 0
    if u.get("payout_fingerprint"):
        with db._lock:
            dup_cnt = db._conn.execute(
                "SELECT COUNT(*) AS c FROM users WHERE payout_fingerprint=? AND id!=?",
                (u["payout_fingerprint"], u["id"]),
            ).fetchone()["c"]
    result = await ai_helper.analyze_user_risk_ai(u, ref_stats, dup_cnt, wds)
    return result


# ------------------------------------------------------------------
# REFERRALS TRACKING & MANUAL ADJUSTMENTS
# ------------------------------------------------------------------
@app.get("/api/referrals")
async def api_referrals(status: str = "", q: str = "", limit: int = 120):
    return {
        "summary": db.get_referral_summary(),
        "referrals": db.list_referrals_dashboard(status=status, search=q, limit=limit),
        "users_refs": db.list_user_referral_overview(search=q, limit=100),
    }


class RefAdjustPayload(BaseModel):
    telegram_id: int
    delta: int
    reason: str = "Manual adjustment from dashboard"
    notify: bool = False


@app.post("/api/users/adjust_referrals")
async def api_user_adjust_referrals(body: RefAdjustPayload):
    ok, info = db.admin_adjust_referrals(
        body.telegram_id,
        body.delta,
        reason=body.reason,
        admin_id=0,
    )
    if not ok:
        raise HTTPException(400, str(info.get("error", "Could not adjust referrals")))
    if body.notify and info["applied_delta"] != 0:
        sign = "+" if info["applied_delta"] > 0 else ""
        await _tg_send(
            body.telegram_id,
            f"👥 <b>Referral Count Updated</b>\n"
            f"Change: <b>{sign}{info['applied_delta']} valid ref(s)</b>\n"
            f"New Valid Count: <b>{info['new_valid']}</b>\n"
            f"Note: {html.escape(body.reason)}",
        )
    return {"ok": True, **info}


class RefActionPayload(BaseModel):
    action: str  # approve | reject
    reason: str = "Rejected by admin"


@app.post("/api/referrals/{ref_row_id}/action")
async def api_referral_action(ref_row_id: int, body: RefActionPayload):
    if body.action not in ("approve", "reject"):
        raise HTTPException(400, "Invalid action (use approve or reject)")
    still_member = body.action == "approve"
    res = db.finalize_referral(ref_row_id, still_member=still_member, reject_reason=body.reason)
    if not res:
        raise HTTPException(400, "Referral not found or already processed")
    db.log_admin(0, f"referral_{body.action}", str(ref_row_id), f"reason={body.reason}")
    if res["status"] == "valid" and res.get("reward", 0) > 0 and res.get("referrer_notif"):
        await _tg_send(
            res["referrer_tg_id"],
            tr(
                res.get("referrer_lang", "en"),
                "ref_joined_notif",
                name=html.escape(res.get("referee_name", "Friend")),
                reward=res["reward"],
            ),
        )
        if res.get("milestone_awarded", 0) > 0:
            await _tg_send(
                res["referrer_tg_id"],
                tr(
                    res.get("referrer_lang", "en"),
                    "ref_milestone_notif",
                    count=res["valid_count"],
                    bonus=res["milestone_awarded"],
                ),
            )
    return {"ok": True, "result": res}


# ------------------------------------------------------------------
# WITHDRAWALS
# ------------------------------------------------------------------
@app.get("/api/withdrawals")
async def api_withdrawals(status: str = Query("")):
    rows = db.list_withdrawals(status=status or None, limit=50)
    return {"withdrawals": rows}


class WdActionPayload(BaseModel):
    action: str  # processing | paid | rejected
    txn_ref: str = ""
    reason: str = ""


@app.post("/api/withdrawals/{wid}/action")
async def api_wd_action(wid: int, body: WdActionPayload):
    ok, info = db.update_withdrawal_status(
        wid, body.action, admin_id=0, reason=body.reason, txn_ref=body.txn_ref
    )
    if not ok:
        raise HTTPException(400, str(info.get("error", "Failed")))
    if body.action == "processing":
        await _tg_send(info["user_tg_id"], f"⏳ Withdrawal <b>{info['code']}</b> is now <b>Processing</b>!")
    elif body.action == "paid":
        await _tg_send(
            info["user_tg_id"],
            tr(info["language"], "wd_paid_notif", code=info["code"], rupees=info["rupee_amount"], amount=info["amount"], ref=html.escape(body.txn_ref or "N/A")),
        )
    elif body.action == "rejected":
        await _tg_send(
            info["user_tg_id"],
            tr(info["language"], "wd_rejected_notif", code=info["code"], reason=html.escape(body.reason or "Verification failed"), amount=info["amount"]),
        )
    return {"ok": True, "withdrawal": info}


# ------------------------------------------------------------------
# TASKS & PROOFS
# ------------------------------------------------------------------
@app.get("/api/tasks")
async def api_tasks():
    return {"tasks": db.list_all_tasks(), "proofs": db.list_pending_proofs(limit=30)}


class TaskCreatePayload(BaseModel):
    title: str
    description: str = ""
    type: str  # join | visit | proof
    reward: int
    link: str
    channel_username: str = ""
    max_limit: int = 0
    is_sponsor: int = 0


@app.post("/api/tasks")
async def api_create_task(body: TaskCreatePayload):
    if body.type not in ("join", "visit", "proof"):
        raise HTTPException(400, "Invalid task type")
    if body.reward <= 0:
        raise HTTPException(400, "Reward must be positive")
    tid = db.create_task(
        body.title, body.description, body.type, body.reward, body.link,
        body.channel_username, body.max_limit, body.is_sponsor, admin_id=0,
    )
    return {"ok": True, "id": tid}


class TaskStatusPayload(BaseModel):
    status: str  # active | paused | deleted


@app.post("/api/tasks/{tid}/status")
async def api_task_status(tid: int, body: TaskStatusPayload):
    ok = db.set_task_status(tid, body.status, admin_id=0)
    return {"ok": ok}


@app.get("/api/proof_image/{file_id}")
async def api_proof_image(file_id: str):
    fetched = await _tg_fetch_file(file_id)
    if not fetched:
        raise HTTPException(404, "Image not available")
    data, mime = fetched
    return Response(content=data, media_type=mime)


class ProofActionPayload(BaseModel):
    task_id: int
    user_id: int
    approve: bool
    reason: str = "Proof could not be verified"


@app.post("/api/proofs/action")
async def api_proof_action(body: ProofActionPayload):
    if body.approve:
        ok, info = db.complete_task(body.task_id, body.user_id, reviewed_by=0)
        if not ok:
            raise HTTPException(400, str(info.get("error")))
        await _tg_send(
            info["user_tg_id"],
            tr(info["user_lang"], "task_proof_approved", title=html.escape(info["task_title"]), reward=info["reward"]),
        )
        return {"ok": True, "info": info}
    info = db.reject_task_proof(body.task_id, body.user_id, body.reason, admin_id=0)
    if not info:
        raise HTTPException(400, "Proof already processed")
    await _tg_send(
        info["user_tg_id"],
        tr(info["user_lang"], "task_proof_rejected", title=html.escape(info["task_title"]), reason=html.escape(body.reason)),
    )
    return {"ok": True}


class ProofAiPayload(BaseModel):
    task_id: int
    user_id: int
    file_id: str


@app.post("/api/proofs/ai_check")
async def api_proof_ai_check(body: ProofAiPayload):
    t = db.get_task(body.task_id)
    if not t:
        raise HTTPException(404, "Task not found")
    fetched = await _tg_fetch_file(body.file_id)
    if not fetched:
        raise HTTPException(404, "Could not fetch screenshot from Telegram")
    img_bytes, mime = fetched
    verdict = await ai_helper.inspect_task_proof_image(img_bytes, t["title"], t["description"] or "", mime_type=mime)
    db.set_proof_ai_verdict(body.task_id, body.user_id, verdict["verdict"], f"{verdict['confidence']}% — {verdict['reason']}")
    return verdict


# ------------------------------------------------------------------
# REQUIRED CHANNELS
# ------------------------------------------------------------------
@app.get("/api/channels")
async def api_channels():
    return {"channels": db.list_required_channels(active_only=True)}


class ChannelPayload(BaseModel):
    channel: str
    title: str = ""


@app.post("/api/channels")
async def api_add_channel(body: ChannelPayload):
    ok, res = db.add_required_channel(body.channel, body.title or body.channel, admin_id=0)
    if not ok:
        raise HTTPException(400, res)
    return {"ok": True, "channel": res}


@app.delete("/api/channels/{cid}")
async def api_del_channel(cid: int):
    ok = db.remove_required_channel(cid, admin_id=0)
    return {"ok": ok}


# ------------------------------------------------------------------
# CUSTOM MESSAGES (LIVE) & AI COPYWRITER
# ------------------------------------------------------------------
@app.get("/api/messages")
async def api_messages():
    overrides = {(m["lang"], m["key"]): m["value"] for m in db.list_custom_messages()}
    items = []
    for key, label in CUSTOMIZABLE_KEYS:
        items.append({
            "key": key,
            "label": label,
            "en": overrides.get(("en", key), STRINGS["en"].get(key, "")),
            "hi": overrides.get(("hi", key), STRINGS["hi"].get(key, "")),
            "en_custom": ("en", key) in overrides,
            "hi_custom": ("hi", key) in overrides,
        })
    return {"messages": items}


class MsgSavePayload(BaseModel):
    lang: str
    key: str
    value: str


@app.post("/api/messages")
async def api_save_message(body: MsgSavePayload):
    if body.lang not in ("en", "hi") or not body.value.strip():
        raise HTTPException(400, "Invalid message")
    db.set_custom_message(body.lang, body.key, body.value, admin_id=0)
    return {"ok": True}


@app.delete("/api/messages/{lang}/{key}")
async def api_reset_message(lang: str, key: str):
    db.delete_custom_message(lang, key, admin_id=0)
    return {"ok": True, "default": STRINGS.get(lang, {}).get(key, "")}


class AiDraftPayload(BaseModel):
    purpose: str
    topic: str
    lang: str = "en"


@app.post("/api/ai/draft")
async def api_ai_draft(body: AiDraftPayload):
    text = await ai_helper.draft_bot_message(body.purpose, body.topic, body.lang)
    return {"text": text}


# ------------------------------------------------------------------
# PROMOS, TICKETS, BROADCAST, SETTINGS & EXPORTS
# ------------------------------------------------------------------
@app.get("/api/promos")
async def api_promos():
    return {"promos": db.list_promos()}


class PromoPayload(BaseModel):
    code: str
    reward: int
    max_uses: int
    expires_at: str = ""


@app.post("/api/promos")
async def api_create_promo(body: PromoPayload):
    exp = f"{body.expires_at.strip()} 23:59:59" if body.expires_at.strip() else None
    ok, res = db.create_promo(body.code, body.reward, body.max_uses, exp, admin_id=0)
    if not ok:
        raise HTTPException(400, res)
    return {"ok": True, "code": res}


@app.post("/api/promos/{pid}/toggle")
async def api_toggle_promo(pid: int, active: int = Query(...)):
    return {"ok": db.toggle_promo_active(pid, active, admin_id=0)}


@app.get("/api/tickets")
async def api_tickets():
    return {"tickets": db.list_all_tickets(limit=40)}


class TicketReplyPayload(BaseModel):
    reply: str


@app.post("/api/tickets/{tid}/reply")
async def api_reply_ticket(tid: int, body: TicketReplyPayload):
    tk = db.reply_ticket(tid, body.reply, admin_id=0)
    if not tk:
        raise HTTPException(404, "Ticket not found")
    await _tg_send(tk["user_tg_id"], tr(tk["language"], "support_reply_notif", code=tk["code"], reply=html.escape(body.reply)))
    return {"ok": True}


class BroadcastPayload(BaseModel):
    segment: str = "all"
    text: str
    button_label: str = ""
    button_url: str = ""


@app.post("/api/broadcast")
async def api_broadcast(body: BroadcastPayload):
    if not body.text.strip():
        raise HTTPException(400, "Message required")
    recipients = db.get_broadcast_recipients(body.segment)
    rm = None
    if body.button_label.strip() and body.button_url.strip().startswith("http"):
        rm = {"inline_keyboard": [[{"text": body.button_label.strip(), "url": body.button_url.strip()}]]}
    sent, failed = 0, 0
    for uid in recipients:
        if await _tg_send(uid, body.text.strip(), reply_markup=rm):
            sent += 1
        else:
            failed += 1
    db.log_admin(0, "dashboard_broadcast", body.segment, f"sent={sent} failed={failed}")
    return {"ok": True, "sent": sent, "failed": failed, "total": len(recipients)}


@app.get("/api/settings")
async def api_get_settings():
    return {"settings": db.all_settings()}


class SettingsBulkPayload(BaseModel):
    updates: dict[str, str]


@app.post("/api/settings")
async def api_save_settings(body: SettingsBulkPayload):
    # Validate min/max withdrawal consistency
    mn = body.updates.get("min_withdraw_tokens")
    mx = body.updates.get("max_withdraw_tokens")
    if mn is not None and mx is not None:
        try:
            if int(mn) <= 0 or int(mx) < int(mn):
                raise HTTPException(400, "Max withdraw must be >= Min withdraw (> 0)")
        except ValueError:
            raise HTTPException(400, "Min/Max withdrawal must be integers")
    for k, v in body.updates.items():
        db.set_setting(k, str(v), admin_id=0)
    return {"ok": True, "settings": db.all_settings()}


@app.get("/api/export/{kind}")
async def api_export(kind: str):
    if kind == "users":
        p = db.export_users_csv()
    elif kind == "withdrawals":
        p = db.export_withdrawals_csv()
    else:
        raise HTTPException(404, "Unknown export")
    return FileResponse(path=str(p), filename=p.name, media_type="text/csv")


@app.post("/api/backup")
async def api_backup():
    p = db.backup_database()
    db.log_admin(0, "manual_backup", p.name)
    return {"ok": True, "file": p.name}


if __name__ == "__main__":
    import uvicorn
    print(f"Money Monk Dashboard starting on http://{DASHBOARD_HOST}:{DASHBOARD_PORT}")
    uvicorn.run(app, host=DASHBOARD_HOST, port=DASHBOARD_PORT, log_level="warning")
