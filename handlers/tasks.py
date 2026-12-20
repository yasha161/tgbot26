"""
Tasks Module: Join partner channel (auto-verified via getChatMember),
Visit link (timer-based verification), and Manual Proof (screenshot reviewed by admin).
"""
from __future__ import annotations

import html

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from db import parse_utc, utc_now
from handlers.common import (
    ensure_access,
    get_db,
    is_user_member_of_channel,
    notify_admins,
    send_or_edit,
)
from i18n import tr
from keyboards import back_home_keyboard, cancel_keyboard, task_action_keyboard, tasks_list_keyboard


async def show_tasks(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await ensure_access(update, context)
    if not user:
        return
    db = get_db(context)
    lang = user["language"]
    tasks = db.list_available_tasks_for_user(user["id"])
    if not tasks:
        await send_or_edit(update, tr(lang, "tasks_empty"), reply_markup=back_home_keyboard(lang))
        return
    await send_or_edit(update, tr(lang, "tasks_hdr"), reply_markup=tasks_list_keyboard(lang, tasks))


async def open_task(update: Update, context: ContextTypes.DEFAULT_TYPE, task_id: int) -> None:
    user = await ensure_access(update, context)
    if not user:
        return
    db = get_db(context)
    lang = user["language"]
    task = db.get_task(task_id)
    if not task or task["status"] != "active":
        await send_or_edit(update, tr(lang, "task_already"), reply_markup=back_home_keyboard(lang))
        return
    db.start_task(task_id, user["id"])
    sponsor_tag = "✅ <b>Verified Sponsor</b>\n" if task["is_sponsor"] else ""
    slots = "Unlimited" if task["max_limit"] == 0 else str(max(0, task["max_limit"] - task["completed_count"]))
    text = tr(
        lang,
        "task_detail",
        sponsor_tag=sponsor_tag,
        title=html.escape(task["title"]),
        desc=html.escape(task["description"] or ""),
        ttype=task["type"].upper(),
        reward=task["reward"],
        slots=slots,
    )
    await send_or_edit(update, text, reply_markup=task_action_keyboard(lang, task))


async def verify_task(update: Update, context: ContextTypes.DEFAULT_TYPE, task_id: int) -> None:
    user = await ensure_access(update, context)
    if not user:
        return
    db = get_db(context)
    lang = user["language"]
    query = update.callback_query
    task = db.get_task(task_id)
    if not task or task["status"] != "active":
        if query:
            await query.answer(tr(lang, "task_already"), show_alert=True)
        return

    if task["type"] == "join":
        target_ch = task["channel_username"] or task["link"]
        if not target_ch.startswith("@") and "t.me/" in target_ch:
            target_ch = "@" + target_ch.split("t.me/")[-1].strip("/").split("?")[0]
        joined = await is_user_member_of_channel(context.bot, target_ch, user["telegram_id"])
        if not joined:
            if query:
                await query.answer(tr(lang, "task_not_joined", channel=target_ch), show_alert=True)
            return
    elif task["type"] == "visit":
        wait_sec = db.get_int_setting("visit_task_wait_seconds", 15)
        with db._lock:
            tc = db._conn.execute(
                "SELECT started_at FROM task_completions WHERE task_id=? AND user_id=?",
                (task_id, user["id"]),
            ).fetchone()
        if not tc:
            db.start_task(task_id, user["id"])
            if query:
                await query.answer(tr(lang, "task_wait", sec=wait_sec), show_alert=True)
            return
        started_dt = parse_utc(tc["started_at"])
        elapsed = (utc_now() - started_dt).total_seconds() if started_dt else 0
        if elapsed < wait_sec:
            rem = int(wait_sec - elapsed) + 1
            if query:
                await query.answer(tr(lang, "task_wait", sec=rem), show_alert=True)
            return
    else:
        await start_proof_submission(update, context, task_id)
        return

    ok, info = db.complete_task(task_id, user["id"])
    if not ok:
        if query:
            await query.answer(tr(lang, "task_already"), show_alert=True)
        return
    if query:
        await query.answer(f"+{info['reward']} tokens!", show_alert=True)
    await send_or_edit(
        update,
        tr(lang, "task_done", reward=info["reward"], title=html.escape(info["task_title"])),
        reply_markup=back_home_keyboard(lang),
    )
    # Notify referrer if commission earned
    comm = info.get("commission")
    if comm:
        try:
            await context.bot.send_message(
                chat_id=comm["referrer_tg_id"],
                text=f"💸 <b>Referral Commission!</b>\nYour friend completed a task and you earned <b>+{comm['amount']} tokens</b>!",
                parse_mode=ParseMode.HTML,
            )
        except Exception:
            pass


async def start_proof_submission(update: Update, context: ContextTypes.DEFAULT_TYPE, task_id: int) -> None:
    user = await ensure_access(update, context)
    if not user:
        return
    db = get_db(context)
    task = db.get_task(task_id)
    if not task or task["status"] != "active":
        await send_or_edit(update, tr(user["language"], "task_already"), reply_markup=back_home_keyboard(user["language"]))
        return
    context.user_data["awaiting"] = "task_proof"
    context.user_data["proof_task_id"] = task_id
    await send_or_edit(
        update,
        tr(user["language"], "task_proof_ask", title=html.escape(task["title"])),
        reply_markup=cancel_keyboard(user["language"]),
    )


async def handle_proof_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await ensure_access(update, context)
    if not user or not update.message:
        return
    task_id = context.user_data.pop("proof_task_id", None)
    context.user_data.pop("awaiting", None)
    if not task_id:
        return
    db = get_db(context)
    task = db.get_task(int(task_id))
    if not task:
        return
    file_id = update.message.photo[-1].file_id if update.message.photo else ""
    note = (update.message.caption or update.message.text or "").strip()
    if not file_id:
        await update.message.reply_text("❌ Please send a screenshot <b>photo</b>.", parse_mode=ParseMode.HTML)
        return
    ok = db.submit_task_proof(task["id"], user["id"], file_id, note)
    if ok:
        await update.message.reply_text(
            tr(user["language"], "task_proof_submitted", title=html.escape(task["title"])),
            parse_mode=ParseMode.HTML,
            reply_markup=back_home_keyboard(user["language"]),
        )
        # Optional Gemini Vision AI pre-check on screenshot proof
        ai_line = ""
        if db.get_setting("ai_enabled", "1") == "1" and db.get_setting("ai_auto_proof_check", "1") == "1":
            try:
                tg_file = await context.bot.get_file(file_id)
                img_bytes = bytes(await tg_file.download_as_bytearray())
                from ai_helper import inspect_task_proof_image
                verdict = await inspect_task_proof_image(img_bytes, task["title"], task["description"] or "")
                db.set_proof_ai_verdict(task["id"], user["id"], verdict["verdict"], f"{verdict['confidence']}% — {verdict['reason']}")
                badge = {"LIKELY_VALID": "🟢", "SUSPICIOUS": "🔴", "UNCLEAR": "🟡"}.get(verdict["verdict"], "⚪")
                ai_line = f"\n🤖 <b>AI Check:</b> {badge} {verdict['verdict']} ({verdict['confidence']}%) — <i>{html.escape(verdict['reason'])}</i>"
            except Exception:
                ai_line = ""
        kb = InlineKeyboardMarkup(
            [[
                InlineKeyboardButton("✅ Approve", callback_data=f"adm:proof_ok:{task['id']}:{user['id']}"),
                InlineKeyboardButton("❌ Reject", callback_data=f"adm:proof_no:{task['id']}:{user['id']}"),
            ]]
        )
        await notify_admins(
            context.bot,
            f"📸 <b>New Task Proof</b>\nTask: <b>{html.escape(task['title'])}</b> (+{task['reward']} tk)\n"
            f"User: <code>{user['telegram_id']}</code> (@{html.escape(user['username'] or '-')})\n"
            f"Note: {html.escape(note or '-')}{ai_line}\nReview in /admin → Proofs or Web Dashboard.",
            reply_markup=kb,
        )
