"""
Complete Admin Panel for Priyanka Grow Bot (strictly restricted to ADMIN_IDS).
Covers: Stats, Broadcast (segmented + optional photo/button), Withdrawals Queue,
Tasks CRUD + Proof Reviews, Users Search/Adjust/Ban/Unban, Settings Editor,
Promo Codes CRUD, Required Channels Management, Support Tickets Reply, and CSV Exports.
"""
from __future__ import annotations

import asyncio
import html

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.error import Forbidden, TelegramError
from telegram.ext import ContextTypes

from handlers.common import get_db, is_admin, send_or_edit
from i18n import tr
from keyboards import admin_main_keyboard


def _guard(update: Update) -> bool:
    u = update.effective_user
    return bool(u and is_admin(u.id))


async def cmd_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _guard(update):
        if update.effective_message:
            await update.effective_message.reply_text("🚫 Admin access only.")
        return
    await send_or_edit(update, "🛡 <b>Priyanka Grow Bot — Admin Panel</b>\n\nChoose a section:", reply_markup=admin_main_keyboard())


async def admin_stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _guard(update):
        return
    db = get_db(context)
    st = db.get_stats()
    rate = max(1, db.get_int_setting("tokens_per_rupee", 100))
    text = (
        "📊 <b>Bot Analytics & Stats</b>\n\n"
        f"👥 Total Users: <b>{st['total_users']:,}</b>\n"
        f"✅ Verified Users: <b>{st['verified_users']:,}</b>\n"
        f"🔥 Active (24h): <b>{st['active_today']:,}</b>\n"
        f"🚨 Flagged Users: <b>{st['flagged_users']:,}</b>\n\n"
        f"💰 Total Tokens Issued: <b>{st['tokens_issued']:,}</b> (≈ ₹{st['tokens_issued'] / rate:.2f})\n"
        f"🏦 Withdrawals Paid: <b>{st['wd_paid']:,}</b> (≈ ₹{st['wd_paid'] / rate:.2f})\n"
        f"⏳ Pending Withdrawals: <b>{st['wd_pending_cnt']}</b>\n"
        f"📸 Pending Task Proofs: <b>{st['pending_proofs']}</b>\n"
        f"🎫 Open Tickets: <b>{st['open_tickets']}</b>\n"
        f"🛠 Maintenance Mode: <b>{'ON' if db.get_setting('maintenance_mode', '0') == '1' else 'OFF'}</b>"
    )
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("🔄 Refresh", callback_data="adm:stats"),
                                InlineKeyboardButton("◀ Admin", callback_data="adm:home")]])
    await send_or_edit(update, text, reply_markup=kb)


# ------------------------------------------------------------------
# WITHDRAWALS QUEUE
# ------------------------------------------------------------------
async def admin_withdrawals(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _guard(update):
        return
    db = get_db(context)
    pending = db.list_withdrawals("pending", limit=8) + db.list_withdrawals("processing", limit=5)
    if not pending:
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("◀ Admin", callback_data="adm:home")]])
        await send_or_edit(update, "💳 <b>Withdrawals Queue</b>\n\n✅ No pending withdrawals right now.", reply_markup=kb)
        return
    lines = ["💳 <b>Pending / Processing Withdrawals</b>\n"]
    rows = []
    for w in pending[:10]:
        flag = "🚨 " if w["flagged"] else ""
        lines.append(
            f"{flag}<b>{w['code']}</b> [{w['status'].upper()}] — <b>₹{w['rupee_amount']}</b> ({w['amount']:,} tk)\n"
            f"   User: <code>{w['user_tg_id']}</code> (@{html.escape(w['username'] or '-')}) | {w['method']}: <code>{html.escape(w['details'])}</code>"
        )
        if w["flag_reason"]:
            lines.append(f"   ⚠️ <i>{html.escape(w['flag_reason'])}</i>")
        rows.append([
            InlineKeyboardButton(f"⏳ {w['code']}", callback_data=f"adm:wd_proc:{w['id']}"),
            InlineKeyboardButton(f"✅ Pay {w['code']}", callback_data=f"adm:wd_paid:{w['id']}"),
            InlineKeyboardButton(f"❌ Rej {w['code']}", callback_data=f"adm:wd_rej:{w['id']}"),
        ])
    rows.append([InlineKeyboardButton("◀ Admin", callback_data="adm:home")])
    await send_or_edit(update, "\n".join(lines), reply_markup=InlineKeyboardMarkup(rows))


async def admin_wd_action(update: Update, context: ContextTypes.DEFAULT_TYPE, action: str, wid: int) -> None:
    if not _guard(update):
        return
    db = get_db(context)
    admin_id = update.effective_user.id
    if action == "proc":
        ok, info = db.update_withdrawal_status(wid, "processing", admin_id=admin_id)
        if update.callback_query:
            await update.callback_query.answer("Marked Processing!" if ok else f"Err: {info.get('error')}")
        if ok:
            try:
                await context.bot.send_message(
                    chat_id=info["user_tg_id"],
                    text=f"⏳ Your withdrawal <b>{info['code']}</b> is now <b>Processing</b>!",
                    parse_mode=ParseMode.HTML,
                )
            except TelegramError:
                pass
        await admin_withdrawals(update, context)
    elif action == "paid":
        context.user_data["awaiting"] = "adm_wd_paid_ref"
        context.user_data["adm_target_id"] = wid
        await send_or_edit(
            update,
            f"✅ Send the <b>transaction reference / UTR</b> for withdrawal ID <code>{wid}</code> (or send <code>-</code> to skip):",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="adm:wds")]]),
        )
    elif action == "rej":
        context.user_data["awaiting"] = "adm_wd_rej_reason"
        context.user_data["adm_target_id"] = wid
        await send_or_edit(
            update,
            f"❌ Send the <b>rejection reason</b> for withdrawal ID <code>{wid}</code> (tokens will be refunded automatically):",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="adm:wds")]]),
        )


async def handle_adm_wd_paid_ref(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> None:
    if not _guard(update):
        return
    wid = int(context.user_data.pop("adm_target_id", 0))
    context.user_data.pop("awaiting", None)
    ref = "" if text.strip() == "-" else text.strip()
    db = get_db(context)
    ok, info = db.update_withdrawal_status(wid, "paid", admin_id=update.effective_user.id, txn_ref=ref)
    if not ok:
        await update.message.reply_text(f"❌ Failed: {info.get('error')}")
        return
    await update.message.reply_text(f"✅ Marked <b>{info['code']}</b> as PAID (ref: <code>{html.escape(ref or '-')}</code>).", parse_mode=ParseMode.HTML, reply_markup=admin_main_keyboard())
    try:
        await context.bot.send_message(
            chat_id=info["user_tg_id"],
            text=tr(info["language"], "wd_paid_notif", code=info["code"], rupees=info["rupee_amount"], amount=info["amount"], ref=html.escape(ref or "N/A")),
            parse_mode=ParseMode.HTML,
        )
    except TelegramError:
        pass


async def handle_adm_wd_rej_reason(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> None:
    if not _guard(update):
        return
    wid = int(context.user_data.pop("adm_target_id", 0))
    context.user_data.pop("awaiting", None)
    reason = text.strip() or "Verification failed"
    db = get_db(context)
    ok, info = db.update_withdrawal_status(wid, "rejected", admin_id=update.effective_user.id, reason=reason)
    if not ok:
        await update.message.reply_text(f"❌ Failed: {info.get('error')}")
        return
    await update.message.reply_text(f"❌ Rejected <b>{info['code']}</b> and refunded {info['amount']:,} tokens.", parse_mode=ParseMode.HTML, reply_markup=admin_main_keyboard())
    try:
        await context.bot.send_message(
            chat_id=info["user_tg_id"],
            text=tr(info["language"], "wd_rejected_notif", code=info["code"], reason=html.escape(reason), amount=info["amount"]),
            parse_mode=ParseMode.HTML,
        )
    except TelegramError:
        pass


# ------------------------------------------------------------------
# TASKS CRUD & PROOF REVIEW
# ------------------------------------------------------------------
async def admin_tasks(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _guard(update):
        return
    db = get_db(context)
    tasks = db.list_all_tasks()
    lines = ["✅ <b>Tasks Manager</b>\n"]
    rows = [[InlineKeyboardButton("➕ Create New Task", callback_data="adm:task_new")]]
    for t in tasks[:12]:
        lines.append(f"• #{t['id']} [{t['status'].upper()}] <b>{html.escape(t['title'])}</b> ({t['type']}, +{t['reward']} tk, {t['completed_count']}/{t['max_limit'] or '∞'})")
        toggle_lbl = "⏸ Pause" if t["status"] == "active" else "▶️ Resume"
        toggle_st = "paused" if t["status"] == "active" else "active"
        rows.append([
            InlineKeyboardButton(f"{toggle_lbl} #{t['id']}", callback_data=f"adm:task_st:{t['id']}:{toggle_st}"),
            InlineKeyboardButton(f"🗑 Del #{t['id']}", callback_data=f"adm:task_st:{t['id']}:deleted"),
        ])
    rows.append([InlineKeyboardButton("◀ Admin", callback_data="adm:home")])
    await send_or_edit(update, "\n".join(lines), reply_markup=InlineKeyboardMarkup(rows))


async def start_admin_new_task(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _guard(update):
        return
    context.user_data["awaiting"] = "adm_new_task"
    await send_or_edit(
        update,
        "➕ <b>Create Task</b> — Send one message formatted as:\n\n"
        "<code>title | description | type | reward | link | channel_username | max_limit | is_sponsor</code>\n\n"
        "• <b>type:</b> <code>join</code>, <code>visit</code>, or <code>proof</code>\n"
        "• <b>max_limit:</b> <code>0</code> for unlimited\n"
        "• <b>is_sponsor:</b> <code>1</code> or <code>0</code>\n\n"
        "Example:\n<code>Join Partner | Follow updates | join | 50 | https://t.me/priyankagrow | @priyankagrow | 500 | 1</code>",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="adm:tasks")]]),
    )


async def handle_adm_new_task(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> None:
    if not _guard(update):
        return
    context.user_data.pop("awaiting", None)
    parts = [p.strip() for p in text.split("|")]
    if len(parts) < 5 or parts[2] not in ("join", "visit", "proof") or not parts[3].isdigit():
        await update.message.reply_text("❌ Invalid format. Check example and try again from /admin → Tasks.")
        return
    title, desc, ttype, reward_s, link = parts[:5]
    ch = parts[5] if len(parts) > 5 else ""
    max_lim = int(parts[6]) if len(parts) > 6 and parts[6].isdigit() else 0
    is_sp = 1 if (len(parts) > 7 and parts[7] == "1") else 0
    db = get_db(context)
    tid = db.create_task(title, desc, ttype, int(reward_s), link, ch, max_lim, is_sp, admin_id=update.effective_user.id)
    await update.message.reply_text(f"✅ Task <b>#{tid}</b> created!", parse_mode=ParseMode.HTML, reply_markup=admin_main_keyboard())


async def admin_proofs(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _guard(update):
        return
    db = get_db(context)
    proofs = db.list_pending_proofs(limit=5)
    if not proofs:
        await send_or_edit(update, "📸 No pending task proofs right now.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("◀ Admin", callback_data="adm:home")]]))
        return
    for p in proofs:
        cap = (
            f"📸 <b>Proof Review</b>\nTask: <b>{html.escape(p['task_title'])}</b> (+{p['task_reward']} tk)\n"
            f"User: <code>{p['user_tg_id']}</code> (@{html.escape(p['username'] or '-')})\n"
            f"Note: {html.escape(p['proof_note'] or '-')}"
        )
        kb = InlineKeyboardMarkup([[
            InlineKeyboardButton("✅ Approve", callback_data=f"adm:proof_ok:{p['task_id']}:{p['user_id']}"),
            InlineKeyboardButton("❌ Reject", callback_data=f"adm:proof_no:{p['task_id']}:{p['user_id']}"),
        ]])
        try:
            await context.bot.send_photo(chat_id=update.effective_user.id, photo=p["proof_file_id"], caption=cap, parse_mode=ParseMode.HTML, reply_markup=kb)
        except TelegramError:
            await context.bot.send_message(chat_id=update.effective_user.id, text=cap, parse_mode=ParseMode.HTML, reply_markup=kb)


async def admin_proof_action(update: Update, context: ContextTypes.DEFAULT_TYPE, approve: bool, task_id: int, user_id: int) -> None:
    if not _guard(update):
        return
    db = get_db(context)
    if approve:
        ok, info = db.complete_task(task_id, user_id, reviewed_by=update.effective_user.id)
        if update.callback_query:
            await update.callback_query.answer("Approved & credited!" if ok else f"Err: {info.get('error')}", show_alert=True)
        if ok:
            try:
                await context.bot.send_message(
                    chat_id=info["user_tg_id"],
                    text=tr(info["user_lang"], "task_proof_approved", title=html.escape(info["task_title"]), reward=info["reward"]),
                    parse_mode=ParseMode.HTML,
                )
            except TelegramError:
                pass
    else:
        info = db.reject_task_proof(task_id, user_id, "Proof could not be verified", update.effective_user.id)
        if update.callback_query:
            await update.callback_query.answer("Rejected!" if info else "Already processed.", show_alert=True)
        if info:
            try:
                await context.bot.send_message(
                    chat_id=info["user_tg_id"],
                    text=tr(info["user_lang"], "task_proof_rejected", title=html.escape(info["task_title"]), reason="Proof could not be verified"),
                    parse_mode=ParseMode.HTML,
                )
            except TelegramError:
                pass


# ------------------------------------------------------------------
# USERS MANAGEMENT
# ------------------------------------------------------------------
async def start_admin_user_search(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _guard(update):
        return
    context.user_data["awaiting"] = "adm_user_search"
    await send_or_edit(
        update,
        "👤 Send a <b>Telegram ID</b> or <b>@username</b> to inspect/manage:",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="adm:home")]]),
    )


async def handle_adm_user_search(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> None:
    if not _guard(update):
        return
    context.user_data.pop("awaiting", None)
    db = get_db(context)
    u = db.search_user(text)
    if not u:
        await update.message.reply_text("❌ User not found.", reply_markup=admin_main_keyboard())
        return
    refs = db.get_referral_stats(u["id"])
    msg = (
        f"👤 <b>User Profile</b>\n\n"
        f"Name: <b>{html.escape(u['first_name'] or '')}</b> (@{html.escape(u['username'] or '-')})\n"
        f"TG ID: <code>{u['telegram_id']}</code> | DB ID: {u['id']}\n"
        f"Status: <b>{u['status'].upper()}</b> {html.escape(u['ban_reason'] or u['flag_reason'] or '')}\n"
        f"Balance: <b>{u['balance']:,} tk</b> | Pending: {u['pending_balance']:,} | Earned: {u['total_earned']:,}\n"
        f"Referrals: {refs['valid']} valid / {refs['pending']} pending\n"
        f"Payout: {u['payout_method'] or '-'} <code>{html.escape(u['payout_details'] or '-')}</code>"
    )
    ban_btn = (
        InlineKeyboardButton("✅ Unban", callback_data=f"adm:u_unban:{u['telegram_id']}")
        if u["status"] in ("banned", "flagged")
        else InlineKeyboardButton("🚫 Ban", callback_data=f"adm:u_ban:{u['telegram_id']}")
    )
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("💰 +/- Tokens", callback_data=f"adm:u_bal:{u['telegram_id']}"), ban_btn],
        [InlineKeyboardButton("◀ Admin", callback_data="adm:home")],
    ])
    await update.message.reply_text(msg, parse_mode=ParseMode.HTML, reply_markup=kb)


async def handle_adm_user_balance(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> None:
    if not _guard(update):
        return
    tg_id = int(context.user_data.pop("adm_target_id", 0))
    context.user_data.pop("awaiting", None)
    parts = text.split(maxsplit=1)
    try:
        delta = int(parts[0])
    except ValueError:
        await update.message.reply_text("❌ Format: <code>+500 bonus reason</code> or <code>-200 penalty</code>", parse_mode=ParseMode.HTML)
        return
    reason = parts[1] if len(parts) > 1 else "Admin adjustment"
    db = get_db(context)
    ok, new_bal = db.admin_adjust_balance(tg_id, delta, reason, update.effective_user.id)
    if ok:
        await update.message.reply_text(f"✅ Updated balance for <code>{tg_id}</code> (new balance: <b>{new_bal:,} tk</b>).", parse_mode=ParseMode.HTML, reply_markup=admin_main_keyboard())
    else:
        await update.message.reply_text("❌ Could not adjust balance (would go negative or user missing).")


# ------------------------------------------------------------------
# PROMO CODES, CHANNELS, TICKETS, SETTINGS, BROADCAST, CSV
# ------------------------------------------------------------------
async def admin_promos(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _guard(update):
        return
    db = get_db(context)
    promos = db.list_promos()
    lines = ["🎟 <b>Promo Codes</b>\n"]
    for p in promos[:15]:
        lines.append(f"• <code>{p['code']}</code> — +{p['reward']} tk ({p['used_count']}/{p['max_uses']}) {'✅' if p['active'] else '⏸'}")
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("➕ Create Promo", callback_data="adm:promo_new")],
        [InlineKeyboardButton("◀ Admin", callback_data="adm:home")],
    ])
    await send_or_edit(update, "\n".join(lines), reply_markup=kb)


async def handle_adm_new_promo(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> None:
    if not _guard(update):
        return
    context.user_data.pop("awaiting", None)
    parts = [p.strip() for p in text.split("|")]
    if len(parts) < 3 or not parts[1].isdigit() or not parts[2].isdigit():
        await update.message.reply_text("❌ Format: <code>CODE | reward | max_uses | optional_YYYY-MM-DD</code>", parse_mode=ParseMode.HTML)
        return
    exp = f"{parts[3]} 23:59:59" if len(parts) > 3 and parts[3] else None
    ok, res = get_db(context).create_promo(parts[0], int(parts[1]), int(parts[2]), exp, update.effective_user.id)
    await update.message.reply_text(f"✅ Promo <code>{res}</code> created!" if ok else f"❌ {res}", parse_mode=ParseMode.HTML, reply_markup=admin_main_keyboard())


async def admin_channels(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _guard(update):
        return
    db = get_db(context)
    chs = db.list_required_channels(active_only=True)
    lines = ["📢 <b>Required Channels (Join Gate)</b>\n\n<i>Make sure the bot is Admin in each channel!</i>\n"]
    rows = [[InlineKeyboardButton("➕ Add Channel", callback_data="adm:ch_add")]]
    for c in chs:
        lines.append(f"• {c['channel_username']} ({html.escape(c['title'] or '')})")
        rows.append([InlineKeyboardButton(f"🗑 Remove {c['channel_username']}", callback_data=f"adm:ch_del:{c['id']}")])
    rows.append([InlineKeyboardButton("◀ Admin", callback_data="adm:home")])
    await send_or_edit(update, "\n".join(lines), reply_markup=InlineKeyboardMarkup(rows))


async def handle_adm_add_channel(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> None:
    if not _guard(update):
        return
    context.user_data.pop("awaiting", None)
    parts = [p.strip() for p in text.split("|")]
    ch = parts[0]
    title = parts[1] if len(parts) > 1 else ch
    ok, res = get_db(context).add_required_channel(ch, title, update.effective_user.id)
    await update.message.reply_text(f"✅ Required channel added: <b>{res}</b>" if ok else f"❌ {res}", parse_mode=ParseMode.HTML, reply_markup=admin_main_keyboard())


async def admin_tickets(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _guard(update):
        return
    tks = get_db(context).list_open_tickets(limit=10)
    if not tks:
        await send_or_edit(update, "🎫 No open support tickets!", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("◀ Admin", callback_data="adm:home")]]))
        return
    lines = ["🎫 <b>Open Support Tickets</b>\n"]
    rows = []
    for t in tks:
        lines.append(f"• <b>{t['code']}</b> (<code>{t['user_tg_id']}</code>): {html.escape(t['message'][:120])}")
        rows.append([InlineKeyboardButton(f"💬 Reply {t['code']}", callback_data=f"adm:tkt_rep:{t['id']}")])
    rows.append([InlineKeyboardButton("◀ Admin", callback_data="adm:home")])
    await send_or_edit(update, "\n".join(lines), reply_markup=InlineKeyboardMarkup(rows))


async def handle_adm_ticket_reply(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> None:
    if not _guard(update):
        return
    tid = int(context.user_data.pop("adm_target_id", 0))
    context.user_data.pop("awaiting", None)
    tk = get_db(context).reply_ticket(tid, text, update.effective_user.id)
    if not tk:
        await update.message.reply_text("❌ Ticket not found.")
        return
    await update.message.reply_text(f"✅ Replied to <b>{tk['code']}</b>.", parse_mode=ParseMode.HTML, reply_markup=admin_main_keyboard())
    try:
        await context.bot.send_message(
            chat_id=tk["user_tg_id"],
            text=tr(tk["language"], "support_reply_notif", code=tk["code"], reply=html.escape(text)),
            parse_mode=ParseMode.HTML,
        )
    except TelegramError:
        pass


async def admin_settings(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _guard(update):
        return
    s = get_db(context).all_settings()
    lines = ["⚙️ <b>Current Settings</b>\n"]
    for k, v in sorted(s.items()):
        lines.append(f"• <code>{k}</code> = <b>{html.escape(v)}</b>")
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("✏️ Edit Setting", callback_data="adm:set_edit")],
        [InlineKeyboardButton("🛠 Toggle Maintenance", callback_data="adm:set_maint")],
        [InlineKeyboardButton("◀ Admin", callback_data="adm:home")],
    ])
    await send_or_edit(update, "\n".join(lines), reply_markup=kb)


async def handle_adm_set_edit(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> None:
    if not _guard(update):
        return
    context.user_data.pop("awaiting", None)
    if "=" not in text:
        await update.message.reply_text("❌ Format: <code>key=value</code> (e.g., <code>min_withdraw_tokens=5000</code>)", parse_mode=ParseMode.HTML)
        return
    k, v = text.split("=", 1)
    k, v = k.strip(), v.strip()
    get_db(context).set_setting(k, v, admin_id=update.effective_user.id)
    await update.message.reply_text(f"✅ Setting updated: <code>{html.escape(k)}</code> = <b>{html.escape(v)}</b>", parse_mode=ParseMode.HTML, reply_markup=admin_main_keyboard())


async def admin_broadcast_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _guard(update):
        return
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("📢 All Users", callback_data="adm:bc_seg:all"),
         InlineKeyboardButton("✅ Verified Only", callback_data="adm:bc_seg:verified")],
        [InlineKeyboardButton("🇬🇧 English Users", callback_data="adm:bc_seg:en"),
         InlineKeyboardButton("🇮🇳 Hindi Users", callback_data="adm:bc_seg:hi")],
        [InlineKeyboardButton("🔥 Active 7d", callback_data="adm:bc_seg:active7")],
        [InlineKeyboardButton("◀ Admin", callback_data="adm:home")],
    ])
    await send_or_edit(update, "📢 <b>Broadcast Message</b>\n\nChoose target audience:", reply_markup=kb)


async def handle_adm_broadcast_send(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _guard(update) or not update.message:
        return
    seg = context.user_data.pop("bc_seg", "all")
    context.user_data.pop("awaiting", None)
    db = get_db(context)
    recipients = db.get_broadcast_recipients(seg)
    db.log_admin(update.effective_user.id, "broadcast", seg, f"count={len(recipients)}")

    status_msg = await update.message.reply_text(f"📨 Sending broadcast to {len(recipients)} user(s)...")
    photo_id = update.message.photo[-1].file_id if update.message.photo else None
    raw_text = (update.message.caption or update.message.text or "").strip()

    # Optional trailing line button syntax: BUTTON: Label | https://...
    btn_markup = None
    body_lines = []
    for line in raw_text.splitlines():
        if line.strip().upper().startswith("BUTTON:") and "|" in line:
            bpart = line.split(":", 1)[1]
            blbl, burl = [x.strip() for x in bpart.split("|", 1)]
            if blbl and burl.startswith("http"):
                btn_markup = InlineKeyboardMarkup([[InlineKeyboardButton(blbl, url=burl)]])
                continue
        body_lines.append(line)
    body = "\n".join(body_lines).strip()

    sent, failed = 0, 0
    for uid in recipients:
        try:
            if photo_id:
                await context.bot.send_photo(chat_id=uid, photo=photo_id, caption=body, parse_mode=ParseMode.HTML, reply_markup=btn_markup)
            else:
                await context.bot.send_message(chat_id=uid, text=body, parse_mode=ParseMode.HTML, reply_markup=btn_markup, disable_web_page_preview=True)
            sent += 1
        except (Forbidden, TelegramError):
            failed += 1
        await asyncio.sleep(0.05)  # gentle Telegram flood-limit pacing

    await status_msg.edit_text(f"✅ Broadcast complete!\nDelivered: <b>{sent}</b> | Failed/Blocked: <b>{failed}</b>", parse_mode=ParseMode.HTML, reply_markup=admin_main_keyboard())


async def admin_export_csv(update: Update, context: ContextTypes.DEFAULT_TYPE, kind: str) -> None:
    if not _guard(update):
        return
    db = get_db(context)
    path = db.export_users_csv() if kind == "users" else db.export_withdrawals_csv()
    db.log_admin(update.effective_user.id, f"export_{kind}_csv", path.name)
    with open(path, "rb") as f:
        await context.bot.send_document(chat_id=update.effective_user.id, document=f, filename=path.name, caption=f"📤 Exported {kind} CSV")
    if update.callback_query:
        await update.callback_query.answer("CSV sent!")
