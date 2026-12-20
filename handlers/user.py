"""
User-facing flows: /start, join gate verify, main menu, earn menu,
daily bonus + streak, lucky spin, promo code redemption, wallet & history,
refer & earn, leaderboard, how it works, and settings.
"""
from __future__ import annotations

import html
import math

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from config import ALL_PAYOUT_METHODS
from db import get_rank, get_rank_progress, utc_now
from handlers.common import (
    check_all_required_channels,
    check_claim_rate_limit,
    ensure_access,
    get_db,
    send_or_edit,
)
from i18n import tr, tr_db
from keyboards import (
    back_home_keyboard,
    cancel_keyboard,
    earn_menu_keyboard,
    history_pagination_keyboard,
    inline_main_menu,
    join_gate_keyboard,
    leaderboard_keyboard,
    refer_keyboard,
    reply_main_menu,
    settings_keyboard,
    wallet_keyboard,
)


def _format_inr(tokens: int, rate: int) -> str:
    return f"{tokens / max(1, rate):.2f}"


async def _maybe_finalize_due_referrals(context: ContextTypes.DEFAULT_TYPE, db) -> None:
    """If referral_hold_hours == 0, validate immediately on channel verification."""
    if db.get_int_setting("referral_hold_hours", 24) > 0:
        return
    for r in db.get_pending_referrals_due():
        still_ok, _ = await check_all_required_channels(context.bot, db, r["referee_tg_id"])
        res = db.finalize_referral(r["ref_row_id"], still_ok)
        if res and res["status"] == "valid" and res["reward"] > 0 and res.get("referrer_notif"):
            try:
                await context.bot.send_message(
                    chat_id=res["referrer_tg_id"],
                    text=tr(
                        res.get("referrer_lang", "en"),
                        "ref_joined_notif",
                        name=html.escape(res.get("referee_name", "Friend")),
                        reward=res["reward"],
                    ),
                    parse_mode=ParseMode.HTML,
                )
                if res.get("milestone_awarded", 0) > 0:
                    await context.bot.send_message(
                        chat_id=res["referrer_tg_id"],
                        text=tr(
                            res.get("referrer_lang", "en"),
                            "ref_milestone_notif",
                            count=res["valid_count"],
                            bonus=res["milestone_awarded"],
                        ),
                        parse_mode=ParseMode.HTML,
                    )
            except Exception:
                pass


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    tg_user = update.effective_user
    if not tg_user or not update.message:
        return
    db = get_db(context)

    # Parse optional referral payload: /start ref_<telegram_id>
    referrer_tg_id = None
    if context.args:
        arg = context.args[0].strip()
        if arg.lower().startswith("ref_"):
            raw = arg[4:].strip()
            if raw.isdigit():
                referrer_tg_id = int(raw)

    user, _ = db.upsert_user(tg_user.id, tg_user.username, tg_user.first_name, referrer_tg_id=referrer_tg_id)
    lang = user["language"]

    if db.get_setting("maintenance_mode", "0") == "1":
        from handlers.common import is_admin
        if not is_admin(tg_user.id):
            await update.message.reply_text(tr(lang, "maintenance_msg"), parse_mode=ParseMode.HTML)
            return

    if user["status"] == "banned":
        await update.message.reply_text(
            tr(lang, "banned_msg", reason=user["ban_reason"] or "Policy violation"),
            parse_mode=ParseMode.HTML,
        )
        return

    all_ok, _ = await check_all_required_channels(context.bot, db, tg_user.id)
    if not all_ok:
        channels = db.list_required_channels(active_only=True)
        ch_lines = "\n".join(f"• {c['channel_username']}" for c in channels)
        await update.message.reply_text(
            tr_db(db, lang, "join_gate_msg", channels_list=ch_lines),
            parse_mode=ParseMode.HTML,
            reply_markup=join_gate_keyboard(lang, channels),
        )
        return

    credited, bonus = db.mark_verified_and_grant_welcome(tg_user.id)
    await _maybe_finalize_due_referrals(context, db)
    bonus_line = (
        tr_db(db, lang, "bonus_credited_line", welcome_bonus=bonus)
        if credited
        else tr_db(db, lang, "bonus_already_line")
    )
    msg = tr_db(db, lang, "welcome_msg", first_name=html.escape(tg_user.first_name or "Friend"), bonus_line=bonus_line)
    await update.message.reply_text(
        msg,
        parse_mode=ParseMode.HTML,
        reply_markup=inline_main_menu(lang),
    )
    await update.message.reply_text(
        "⌨️ Quick menu ready" if lang == "en" else "⌨️ क्विक मेनू तैयार है",
        reply_markup=reply_main_menu(lang),
    )


async def cb_gate_verify(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not update.effective_user:
        return
    db = get_db(context)
    user, _ = db.upsert_user(update.effective_user.id, update.effective_user.username, update.effective_user.first_name)
    lang = user["language"]

    all_ok, _ = await check_all_required_channels(context.bot, db, update.effective_user.id)
    if not all_ok:
        await query.answer(tr(lang, "join_gate_failed"), show_alert=True)
        return

    credited, bonus = db.mark_verified_and_grant_welcome(update.effective_user.id)
    await _maybe_finalize_due_referrals(context, db)
    await query.answer("✅ Verified!", show_alert=False)
    bonus_line = (
        tr_db(db, lang, "bonus_credited_line", welcome_bonus=bonus)
        if credited
        else tr_db(db, lang, "bonus_already_line")
    )
    msg = tr_db(db, lang, "welcome_msg", first_name=html.escape(update.effective_user.first_name or "Friend"), bonus_line=bonus_line)
    await send_or_edit(update, msg, reply_markup=inline_main_menu(lang))
    if query.message:
        await query.message.reply_text("Menu unlocked 👇", reply_markup=reply_main_menu(lang))


async def show_main_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await ensure_access(update, context)
    if not user:
        return
    lang = user["language"]
    text = (
        "💎 <b>MONEY MONK</b>  •  <i>Main Menu</i>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"💰 Balance: <b>{user['balance']:,} tokens</b>\n\n"
        "<i>Choose an option below</i> 👇"
        if lang == "en"
        else
        "💎 <b>MONEY MONK</b>  •  <i>मुख्य मेनू</i>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"💰 बैलेंस: <b>{user['balance']:,} टोकन</b>\n\n"
        "<i>नीचे विकल्प चुनें</i> 👇"
    )
    await send_or_edit(update, text, reply_markup=inline_main_menu(lang))


async def show_earn_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await ensure_access(update, context)
    if not user:
        return
    db = get_db(context)
    lang = user["language"]
    spin_limit = db.get_int_setting("spin_daily_limit", 3)
    day_key = utc_now().strftime("%Y-%m-%d")
    with db._lock:
        used = db._conn.execute(
            "SELECT COUNT(*) AS c FROM spin_logs WHERE user_id=? AND day_key=?",
            (user["id"], day_key),
        ).fetchone()["c"]
    text = tr(
        lang,
        "earn_menu",
        spin_left=max(0, spin_limit - used),
        spin_limit=spin_limit,
        ref_reward=db.get_int_setting("referral_reward", 100),
    )
    await send_or_edit(update, text, reply_markup=earn_menu_keyboard(lang))


async def show_daily_bonus(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await ensure_access(update, context)
    if not user:
        return
    if not check_claim_rate_limit(user["telegram_id"], "daily"):
        if update.callback_query:
            await update.callback_query.answer(tr(user["language"], "rate_limit"))
        return
    db = get_db(context)
    lang = user["language"]
    ok, info = db.claim_daily_bonus(user["telegram_id"])
    if ok:
        if update.callback_query:
            await update.callback_query.answer(f"+{info['total']} tokens!")
        text = tr(
            lang,
            "daily_claimed",
            base=info["base"],
            streak=info["streak"],
            streak_extra=info["streak_extra"],
            mult=info["rank_mult"],
            total=info["total"],
        )
    else:
        rem = info.get("remaining_seconds", 0)
        h, m = rem // 3600, (rem % 3600) // 60
        text = tr(lang, "daily_cooldown", h=h, m=m)
    await send_or_edit(update, text, reply_markup=earn_menu_keyboard(lang))


async def cb_play_spin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await ensure_access(update, context)
    if not user:
        return
    if not check_claim_rate_limit(user["telegram_id"], "spin"):
        if update.callback_query:
            await update.callback_query.answer(tr(user["language"], "rate_limit"))
        return
    db = get_db(context)
    lang = user["language"]
    ok, info = db.play_spin(user["telegram_id"])
    if ok:
        if update.callback_query:
            await update.callback_query.answer(f"🎰 +{info['reward']} tokens!", show_alert=True)
        text = tr(lang, "spin_result", reward=info["reward"], left=info["left"], limit=info["limit"])
    else:
        text = tr(lang, "spin_limit", limit=info.get("limit", 3))
    await send_or_edit(update, text, reply_markup=earn_menu_keyboard(lang))


async def start_promo_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await ensure_access(update, context)
    if not user:
        return
    context.user_data["awaiting"] = "promo_code"
    await send_or_edit(update, tr(user["language"], "promo_ask"), reply_markup=cancel_keyboard(user["language"]))


async def handle_promo_text(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> None:
    user = await ensure_access(update, context)
    if not user:
        return
    context.user_data.pop("awaiting", None)
    db = get_db(context)
    lang = user["language"]
    ok, info = db.redeem_promo(user["telegram_id"], text)
    if ok:
        msg = tr(lang, "promo_ok", code=info["code"], reward=info["reward"])
    else:
        err = info.get("error", "invalid")
        msg = tr(lang, f"promo_err_{err}")
    await update.message.reply_text(msg, parse_mode=ParseMode.HTML, reply_markup=earn_menu_keyboard(lang))


async def show_wallet(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await ensure_access(update, context)
    if not user:
        return
    db = get_db(context)
    lang = user["language"]
    rate = db.get_int_setting("tokens_per_rupee", 100)
    min_wd = db.get_int_setting("min_withdraw_tokens", 1000)
    rinfo = get_rank_progress(user["total_earned"])
    filled = int(round(rinfo["progress_pct"] / 10))
    bar = "▓" * filled + "░" * (10 - filled)
    rank_line = (
        f"\n📊 <code>{bar}</code> <b>{rinfo['progress_pct']}%</b> → {rinfo['next_rank']} ({rinfo['remaining']:,} left)"
        if rinfo["next_rank"]
        else f"\n👑 <b>MAX RANK</b> ({rinfo['rank']})"
    )
    refs = db.get_referral_stats(user["id"])
    upi_line = (
        f"\n💳 {user['payout_method']}: <code>{html.escape(user['payout_details'])}</code>"
        if user["payout_details"]
        else "\n💳 UPI ID: <i>Not added yet</i>"
    )
    text = tr_db(
        db,
        lang,
        "wallet_msg",
        rank=rinfo["rank"],
        mult=rinfo["multiplier"],
        streak=user["streak_count"],
        best=user["best_streak"],
        balance=user["balance"],
        bal_inr=_format_inr(user["balance"], rate),
        pending=user["pending_balance"],
        earned=user["total_earned"],
        withdrawn=user["total_withdrawn"],
        valid_refs=refs["valid"],
        pending_refs=refs["pending"],
        rate=rate,
        min_wd=min_wd,
        min_wd_inr=_format_inr(min_wd, rate),
    ) + upi_line + rank_line
    await send_or_edit(update, text, reply_markup=wallet_keyboard(lang))


async def cb_ai_rank_coach(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await ensure_access(update, context)
    if not user:
        return
    if update.callback_query:
        await update.callback_query.answer("✨ Asking AI Coach...")
    db = get_db(context)
    rinfo = get_rank_progress(user["total_earned"])
    refs = db.get_referral_stats(user["id"])
    from ai_helper import generate_rank_coach_tip
    tip = await generate_rank_coach_tip(user, rinfo, refs, lang=user["language"])
    filled = int(round(rinfo["progress_pct"] / 10))
    bar = "▓" * filled + "░" * (10 - filled)
    head = "✨ <b>AI RANK COACH</b>" if user["language"] == "en" else "✨ <b>AI रैंक कोच</b>"
    next_txt = (
        f"Next: <b>{rinfo['next_rank']}</b> ({rinfo['remaining']:,} tk left)"
        if rinfo["next_rank"]
        else "<b>Platinum Max Rank!</b>"
    )
    msg = (
        f"{head}\n━━━━━━━━━━━━━━━━━━━━\n\n"
        f"🏅 Rank: <b>{rinfo['rank']}</b> (×{rinfo['multiplier']})\n"
        f"📊 <code>{bar}</code> <b>{rinfo['progress_pct']}%</b>\n"
        f"{next_txt}\n\n"
        f"💡 {tip}"
    )
    await send_or_edit(update, msg, reply_markup=wallet_keyboard(user["language"]))


async def show_tx_history(update: Update, context: ContextTypes.DEFAULT_TYPE, page: int = 0) -> None:
    user = await ensure_access(update, context)
    if not user:
        return
    db = get_db(context)
    lang = user["language"]
    per_page = 10
    rows, total = db.get_transactions(user["id"], limit=per_page, offset=page * per_page)
    if not rows:
        await send_or_edit(update, tr(lang, "history_empty"), reply_markup=wallet_keyboard(lang))
        return
    pages = max(1, math.ceil(total / per_page))
    lines = []
    for r in rows:
        sign = "+" if r["amount"] > 0 else ""
        lines.append(f"• <b>{sign}{r['amount']:,}</b> | <code>{r['type']}</code> | {r['status']}\n  <i>{html.escape(r['note'] or '')} ({r['created_at'][:16]})</i>")
    await send_or_edit(
        update,
        tr(lang, "history_hdr", page=page + 1, pages=pages, lines="\n".join(lines)),
        reply_markup=history_pagination_keyboard(lang, page, pages),
    )


async def show_user_withdraw_history(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await ensure_access(update, context)
    if not user:
        return
    db = get_db(context)
    lang = user["language"]
    rows = db.list_user_withdrawals(user["id"], limit=10)
    if not rows:
        await send_or_edit(update, "🏧 No withdrawal requests yet.", reply_markup=wallet_keyboard(lang))
        return
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    lines = []
    btns = []
    for w in rows:
        extra = f" | Ref: <code>{w['txn_ref']}</code>" if w.get("txn_ref") else ""
        reason = f" | {html.escape(w['reason'])}" if w.get("reason") else ""
        lines.append(f"• <b>{w['code']}</b> — {w['amount']:,} tk (₹{w['rupee_amount']}) — <b>{w['status'].upper()}</b>{extra}{reason}")
        if w["status"] == "pending":
            btns.append([InlineKeyboardButton(f"❌ Cancel {w['code']}", callback_data=f"wd:usercancel:{w['id']}")])
    btns.append([InlineKeyboardButton("💼 Wallet", callback_data="menu:wallet")])
    await send_or_edit(update, "🏧 <b>Your Withdrawals</b>\n\n" + "\n".join(lines), reply_markup=InlineKeyboardMarkup(btns))


async def show_refer(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await ensure_access(update, context)
    if not user:
        return
    db = get_db(context)
    lang = user["language"]
    bot_uname = db.get_setting("bot_username", "") or (context.bot.username or "YourBot")
    ref_link = f"https://t.me/{bot_uname}?start=ref_{user['telegram_id']}"
    stats = db.get_referral_stats(user["id"])
    comm_on = db.get_setting("referral_commission_enabled", "1") == "1"
    comm_pct = db.get_int_setting("referral_commission_pct", 5)
    comm_line = (
        f"• Task Commission: <b>{comm_pct}%</b> of friend's task earnings!"
        if comm_on and lang == "en"
        else (f"• टास्क कमीशन: दोस्त की टास्क कमाई का <b>{comm_pct}%</b>!" if comm_on else "")
    )
    text = tr_db(
        db,
        lang,
        "refer_msg",
        ref_link=ref_link,
        ref_reward=db.get_int_setting("referral_reward", 100),
        hold_hours=db.get_int_setting("referral_hold_hours", 24),
        comm_line=comm_line,
        m10=db.get_int_setting("milestone_10_bonus", 500),
        m50=db.get_int_setting("milestone_50_bonus", 3000),
        total=stats["total"],
        valid=stats["valid"],
        pending=stats["pending"],
        rejected=stats["rejected"],
    )
    share_txt = db.get_setting(f"refer_share_text_{lang}", "")
    await send_or_edit(update, text, reply_markup=refer_keyboard(lang, ref_link, custom_share_text=share_txt))


async def show_leaderboard(update: Update, context: ContextTypes.DEFAULT_TYPE, mode: str = "earn", period: str = "week") -> None:
    user = await ensure_access(update, context)
    if not user:
        return
    db = get_db(context)
    lang = user["language"]
    weekly = period == "week"
    if mode == "ref":
        rows = db.leaderboard_referrers(weekly=weekly, limit=10)
        title = ("Weekly Top Referrers" if weekly else "All-Time Top Referrers")
        unit = "refs"
    else:
        rows = db.leaderboard_earners(weekly=weekly, limit=10)
        title = ("Weekly Top Earners" if weekly else "All-Time Top Earners")
        unit = "tokens"

    if not rows:
        await send_or_edit(update, tr(lang, "lb_empty"), reply_markup=leaderboard_keyboard(lang, mode, period))
        return
    medals = ["🥇", "🥈", "🥉"]
    lines = []
    for idx, r in enumerate(rows, start=1):
        prefix = medals[idx - 1] if idx <= 3 else f"{idx}."
        name = html.escape(r["first_name"] or r["username"] or "User")
        lines.append(f"{prefix} <b>{name}</b> — <b>{int(r['score']):,}</b> {unit}")
    await send_or_edit(
        update,
        tr(lang, "lb_header", title=title, lines="\n".join(lines)),
        reply_markup=leaderboard_keyboard(lang, mode, period),
    )


async def show_how_it_works(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await ensure_access(update, context)
    if not user:
        return
    db = get_db(context)
    rate = db.get_int_setting("tokens_per_rupee", 100)
    min_wd = db.get_int_setting("min_withdraw_tokens", 1000)
    text = tr_db(
        db,
        user["language"],
        "how_msg",
        welcome=db.get_int_setting("welcome_bonus", 50),
        streak_max=db.get_int_setting("streak_max_bonus", 50),
        ref_reward=db.get_int_setting("referral_reward", 100),
        hold=db.get_int_setting("referral_hold_hours", 24),
        min_wd=min_wd,
        min_wd_inr=_format_inr(min_wd, rate),
        rate=rate,
        proofs=db.get_setting("payment_proofs_channel", "@priyankagrow"),
        terms=db.get_setting("terms_url", "https://t.me/priyankagrow"),
        privacy=db.get_setting("privacy_url", "https://t.me/priyankagrow"),
    )
    await send_or_edit(update, text, reply_markup=back_home_keyboard(user["language"]))


async def show_settings(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await ensure_access(update, context)
    if not user:
        return
    lang = user["language"]
    lang_label = "English 🇬🇧" if lang == "en" else "हिन्दी 🇮🇳"
    notif_label = "ON 🔔" if user["notifications"] else "OFF 🔕"
    payout = f"{user['payout_method']} — {html.escape(user['payout_details'])}" if user["payout_method"] else "Not saved"
    await send_or_edit(
        update,
        tr(lang, "settings_msg", lang_label=lang_label, notif_label=notif_label, payout=payout),
        reply_markup=settings_keyboard(lang, user["notifications"]),
    )


async def cb_set_lang(update: Update, context: ContextTypes.DEFAULT_TYPE, new_lang: str) -> None:
    user = await ensure_access(update, context)
    if not user:
        return
    db = get_db(context)
    db.set_language(user["telegram_id"], new_lang)
    if update.callback_query:
        await update.callback_query.answer("Language updated!")
        if update.callback_query.message:
            await update.callback_query.message.reply_text(
                "Language updated ✅" if new_lang == "en" else "भाषा अपडेट हो गई ✅",
                reply_markup=reply_main_menu(new_lang),
            )
    await show_settings(update, context)


async def cb_toggle_notif(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await ensure_access(update, context)
    if not user:
        return
    db = get_db(context)
    val = db.toggle_notifications(user["telegram_id"])
    if update.callback_query:
        await update.callback_query.answer("Notifications ON 🔔" if val else "Notifications OFF 🔕")
    await show_settings(update, context)


async def start_settings_payout(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await ensure_access(update, context)
    if not user:
        return
    db = get_db(context)
    raw = db.get_setting("enabled_payout_methods", "UPI,Paytm,Bank")
    methods = [m.strip() for m in raw.split(",") if m.strip() in ALL_PAYOUT_METHODS] or ["UPI"]
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    btns = [[InlineKeyboardButton(m, callback_data=f"set:pm:{m}") for m in methods],
            [InlineKeyboardButton(tr(user["language"], "btn_cancel"), callback_data="menu:settings")]]
    await send_or_edit(update, "Select payout method to save:", reply_markup=InlineKeyboardMarkup(btns))


async def cb_settings_payout_method(update: Update, context: ContextTypes.DEFAULT_TYPE, method: str) -> None:
    user = await ensure_access(update, context)
    if not user:
        return
    context.user_data["awaiting"] = "settings_payout_details"
    context.user_data["payout_method"] = method
    await send_or_edit(update, tr(user["language"], f"wd_ask_details_{method}"), reply_markup=cancel_keyboard(user["language"]))


async def handle_settings_payout_text(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> None:
    user = await ensure_access(update, context)
    if not user:
        return
    method = context.user_data.get("payout_method", "UPI")
    details = text.strip()
    from handlers.withdraw import _valid_payout_details
    if not _valid_payout_details(method, details):
        await update.message.reply_text(
            f"⚠️ Invalid {method} format.\n" + tr(user["language"], f"wd_ask_details_{method}"),
            parse_mode=ParseMode.HTML,
            reply_markup=cancel_keyboard(user["language"]),
        )
        return
    context.user_data.pop("payout_method", None)
    context.user_data.pop("awaiting", None)
    db = get_db(context)
    ok, is_dup, other_cnt = db.save_payout(user["telegram_id"], method, details)
    lang = user["language"]
    msg = tr(lang, "payout_saved", method=method, details=html.escape(details))
    if is_dup:
        msg += tr(lang, "payout_dup_warn")
        from handlers.common import notify_admins
        await notify_admins(
            context.bot,
            f"⚠️ <b>Duplicate Payout Flag</b>\nUser: <code>{user['telegram_id']}</code> (@{user['username']})\n"
            f"Shared <b>{method}</b> <code>{html.escape(details)}</code> with {other_cnt} other account(s).",
        )
    await update.message.reply_text(msg, parse_mode=ParseMode.HTML, reply_markup=wallet_keyboard(lang))
