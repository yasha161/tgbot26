"""
Support Module: /help, /faq, /support, ticket creation (SUP-XXXXXX),
and notifying admins so replies arrive straight in chat.
"""
from __future__ import annotations

import html

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from handlers.common import ensure_access, get_db, notify_admins, send_or_edit
from i18n import tr, tr_db
from keyboards import back_home_keyboard, cancel_keyboard, support_keyboard


def _support_bundle(db) -> tuple[str, str, str, str]:
    support = db.get_setting("support_username", "@priyankagrow").strip()
    alt = db.get_setting("support_alt_contact", "").strip()
    chan = db.get_setting("support_channel_url", "").strip()
    note = db.get_setting("support_note", "").strip()
    return support, alt, chan, note


def _format_extra_support_lines(lang: str, alt: str, chan: str, note: str) -> str:
    extra = []
    if alt:
        lbl = "Other / Backup ID" if lang == "en" else "अन्य / बैकअप ID"
        extra.append(f"• {lbl}: <b>{html.escape(alt)}</b>")
    if chan:
        lbl = "Support Group" if lang == "en" else "सपोर्ट ग्रुप"
        extra.append(f"• {lbl}: {html.escape(chan)}")
    if note:
        extra.append(f"• <i>{html.escape(note)}</i>")
    return ("\n" + "\n".join(extra)) if extra else ""


async def show_support_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    # Allow banned users to contact support for appeals!
    user = await ensure_access(update, context, allow_unverified=True)
    if not user:
        # Handle banned bypass specifically for /support
        tg_u = update.effective_user
        if not tg_u:
            return
        db = get_db(context)
        user, _ = db.upsert_user(tg_u.id, tg_u.username, tg_u.first_name)
    db = get_db(context)
    lang = user["language"]
    support, alt, chan, note = _support_bundle(db)
    base_txt = tr_db(db, lang, "support_menu", support=html.escape(support or "@priyankagrow"))
    extra_txt = _format_extra_support_lines(lang, alt, chan, note)
    await send_or_edit(
        update,
        base_txt + extra_txt,
        reply_markup=support_keyboard(lang, support_username=support, alt_contact=alt, channel_url=chan),
    )


async def show_faq(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await ensure_access(update, context, allow_unverified=True)
    if not user:
        return
    db = get_db(context)
    lang = user["language"]
    support, alt, chan, note = _support_bundle(db)
    extra_txt = _format_extra_support_lines(lang, alt, chan, note)
    await send_or_edit(
        update,
        tr_db(
            db,
            lang,
            "faq_msg",
            rate=db.get_int_setting("tokens_per_rupee", 100),
            hold=db.get_int_setting("referral_hold_hours", 24),
            proc_time=db.get_setting("processing_time_text", "24-72 hours"),
            support=html.escape(support or "@priyankagrow"),
        ) + extra_txt,
        reply_markup=support_keyboard(lang, support_username=support, alt_contact=alt, channel_url=chan),
    )


async def start_support_ticket(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    tg_u = update.effective_user
    if not tg_u:
        return
    db = get_db(context)
    user, _ = db.upsert_user(tg_u.id, tg_u.username, tg_u.first_name)
    context.user_data["awaiting"] = "support_message"
    await send_or_edit(update, tr(user["language"], "support_ask"), reply_markup=cancel_keyboard(user["language"]))


async def handle_support_message_text(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> None:
    tg_u = update.effective_user
    if not tg_u or not update.message:
        return
    context.user_data.pop("awaiting", None)
    db = get_db(context)
    user, _ = db.upsert_user(tg_u.id, tg_u.username, tg_u.first_name)
    lang = user["language"]
    if len(text.strip()) < 3:
        await update.message.reply_text("❌ Message too short. Please describe your issue.")
        return
    ticket = db.create_ticket(tg_u.id, text.strip())
    if not ticket:
        return
    await update.message.reply_text(
        tr(lang, "support_created", code=ticket["code"]),
        parse_mode=ParseMode.HTML,
        reply_markup=back_home_keyboard(lang),
    )
    kb = InlineKeyboardMarkup(
        [[InlineKeyboardButton("💬 Reply Ticket", callback_data=f"adm:tkt_rep:{ticket['id']}")]]
    )
    await notify_admins(
        context.bot,
        f"🎫 <b>New Support Ticket: {ticket['code']}</b>\n"
        f"User: <b>{html.escape(user['first_name'] or '')}</b> (@{html.escape(user['username'] or '-')}) | <code>{tg_u.id}</code>\n"
        f"Status: {user['status']}\n\n{html.escape(text.strip())}",
        reply_markup=kb,
    )
