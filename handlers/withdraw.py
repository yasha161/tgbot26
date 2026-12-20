"""
Withdrawal Flow Handler for Priyanka Grow Bot.
Enforces live required-channel re-check on EVERY withdrawal request,
all 7 PRD eligibility checks, duplicate payout anti-fraud flagging,
atomic token locking, user cancellation while Pending, and admin alerts.
"""
from __future__ import annotations

import html
import re

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from config import ALL_PAYOUT_METHODS
from handlers.common import (
    check_all_required_channels,
    ensure_access,
    get_db,
    notify_admins,
    send_or_edit,
)
from i18n import tr
from keyboards import (
    back_home_keyboard,
    cancel_keyboard,
    withdraw_amount_keyboard,
    withdraw_confirm_keyboard,
    withdraw_methods_keyboard,
)


def _valid_payout_details(method: str, details: str) -> bool:
    d = details.strip()
    if method == "UPI":
        return bool(re.match(r"^[a-zA-Z0-9._-]{2,64}@[a-zA-Z]{2,32}$", d))
    if method == "Paytm":
        digits = re.sub(r"\D", "", d)
        return len(digits) == 10
    if method == "Bank":
        return len(d) >= 10 and "|" in d
    return len(d) >= 5


async def start_withdraw(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await ensure_access(update, context, require_join_live=True)
    if not user:
        return
    db = get_db(context)
    lang = user["language"]
    all_ok, _ = await check_all_required_channels(context.bot, db, user["telegram_id"])
    elig = db.check_withdrawal_eligibility(user["telegram_id"], all_ok)

    # Allow user to proceed to method step if the ONLY missing item is saved payout details
    missing_en = elig.get("missing_en", [])
    hard_blocks_en = [m for m in missing_en if "Save a payout method" not in m]
    missing_hi = elig.get("missing_hi", [])
    hard_blocks_hi = [m for m in missing_hi if "पेआउट मेथड" not in m]

    if hard_blocks_en:
        show_list = hard_blocks_hi if lang == "hi" else hard_blocks_en
        formatted = "\n".join(f"• {html.escape(m)}" for m in show_list)
        upi_lbl = ("🔄 Change UPI ID" if user["payout_method"] == "UPI" else "💳 Add UPI ID")
        if lang == "hi":
            upi_lbl = ("🔄 UPI ID बदलें" if user["payout_method"] == "UPI" else "💳 UPI ID जोड़ें")
        saved_line = (
            f"\n\n💳 Saved {user['payout_method']}: <code>{html.escape(user['payout_details'])}</code>"
            if user["payout_details"]
            else ""
        )
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton(upi_lbl, callback_data="set:upi")],
            [InlineKeyboardButton(tr(lang, "btn_back_menu"), callback_data="menu:home")],
        ])
        await send_or_edit(
            update,
            tr(lang, "wd_ineligible", missing=formatted) + saved_line,
            reply_markup=kb,
        )
        return

    rate = max(1, db.get_int_setting("tokens_per_rupee", 100))
    fee = db.get_int_setting("withdraw_fee_tokens", 0)
    fee_line = f"Fee: <b>{fee:,} tokens</b>\n" if fee > 0 else "Fee: <b>Free</b>\n"
    raw_methods = db.get_setting("enabled_payout_methods", "UPI,Paytm,Bank")
    methods = [m.strip() for m in raw_methods.split(",") if m.strip() in ALL_PAYOUT_METHODS] or ["UPI"]
    has_saved_upi = bool(user["payout_method"] == "UPI" and user["payout_details"])
    saved_line = (
        f"💳 Saved {user['payout_method']}: <code>{html.escape(user['payout_details'])}</code>\n"
        if user["payout_details"]
        else "💳 Saved Payout: <i>None yet</i>\n"
    )

    await send_or_edit(
        update,
        tr(
            lang,
            "wd_choose_method",
            balance=user["balance"],
            bal_inr=f"{user['balance'] / rate:.2f}",
            min_bal=elig["min_bal"],
            max_bal=elig["max_bal"],
            proc_time=db.get_setting("processing_time_text", "24-72 hours"),
            fee_line=fee_line + saved_line,
        ),
        reply_markup=withdraw_methods_keyboard(lang, methods, has_saved_upi=has_saved_upi),
    )


async def cb_wd_method(update: Update, context: ContextTypes.DEFAULT_TYPE, method: str) -> None:
    user = await ensure_access(update, context, require_join_live=True)
    if not user:
        return
    db = get_db(context)
    lang = user["language"]
    min_bal = db.get_int_setting("min_withdraw_tokens", 1000)
    max_bal = db.get_int_setting("max_withdraw_tokens", 50000)
    limit_bal = min(user["balance"], max_bal)
    context.user_data["wd_method"] = method
    context.user_data["awaiting"] = "wd_amount"
    await send_or_edit(
        update,
        tr(lang, "wd_ask_amount", min_bal=min_bal, limit_bal=limit_bal)
        + "\n\n<i>Tap a quick amount or type any custom points ≥ "
        + f"{min_bal:,}:</i>",
        reply_markup=withdraw_amount_keyboard(lang, min_bal, limit_bal),
    )


async def cb_wd_quick_amount(update: Update, context: ContextTypes.DEFAULT_TYPE, val: str) -> None:
    user = await ensure_access(update, context, require_join_live=True)
    if not user:
        return
    db = get_db(context)
    lang = user["language"]
    min_bal = db.get_int_setting("min_withdraw_tokens", 1000)
    max_bal = db.get_int_setting("max_withdraw_tokens", 50000)
    limit_bal = min(user["balance"], max_bal)
    if val == "custom":
        context.user_data["awaiting"] = "wd_amount"
        await send_or_edit(
            update,
            f"✏️ Type your <b>custom points</b> to withdraw (<b>{min_bal:,}</b> to <b>{limit_bal:,}</b>):",
            reply_markup=cancel_keyboard(lang),
        )
        return
    if not val.isdigit():
        return
    amount = int(val)
    if amount < min_bal or amount > limit_bal:
        if update.callback_query:
            await update.callback_query.answer(f"⚠️ Enter {min_bal:,}–{limit_bal:,} tk", show_alert=True)
        return
    context.user_data["wd_amount"] = amount
    method = context.user_data.get("wd_method", "UPI")
    if user["payout_method"] == method and user["payout_details"]:
        # Jump directly to confirmation summary using saved UPI / payout details!
        fee = db.get_int_setting("withdraw_fee_tokens", 0)
        rate = max(1, db.get_int_setting("tokens_per_rupee", 100))
        net = max(0, amount - fee)
        rupees = f"{net / rate:.2f}"
        context.user_data["wd_details"] = user["payout_details"]
        context.user_data.pop("awaiting", None)
        await send_or_edit(
            update,
            f"🧾 <b>CONFIRM WITHDRAWAL</b>\n━━━━━━━━━━━━━━━━━━━━\n"
            f"• Name: <b>{html.escape(user['first_name'] or 'User')}</b>\n"
            f"• Points: <b>{amount:,} tk</b> (Net: ₹{rupees})\n"
            f"• Fee: <b>{fee:,} tk</b>\n"
            f"• {method} ID: <code>{html.escape(user['payout_details'])}</code>\n"
            f"• Time: <b>{db.get_setting('processing_time_text', '24-72 hours')}</b>\n\n"
            f"<i>Want a different UPI? Cancel & tap Change UPI ID.</i>",
            reply_markup=withdraw_confirm_keyboard(lang),
        )
        return
    context.user_data["awaiting"] = "wd_details"
    await send_or_edit(
        update,
        tr(lang, f"wd_ask_details_{method}"),
        reply_markup=cancel_keyboard(lang),
    )


async def handle_wd_amount_text(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> None:
    user = await ensure_access(update, context, require_join_live=True)
    if not user or not update.message:
        return
    db = get_db(context)
    lang = user["language"]
    min_bal = db.get_int_setting("min_withdraw_tokens", 1000)
    max_bal = db.get_int_setting("max_withdraw_tokens", 50000)
    limit_bal = min(user["balance"], max_bal)
    clean = text.replace(",", "").strip()
    if not clean.isdigit():
        await update.message.reply_text(
            tr(lang, "wd_bad_amount", min_bal=min_bal, limit_bal=limit_bal),
            parse_mode=ParseMode.HTML,
        )
        return
    amount = int(clean)
    if amount < min_bal or amount > limit_bal:
        await update.message.reply_text(
            tr(lang, "wd_bad_amount", min_bal=min_bal, limit_bal=limit_bal),
            parse_mode=ParseMode.HTML,
        )
        return
    context.user_data["wd_amount"] = amount
    method = context.user_data.get("wd_method", "UPI")
    # Pre-fill hint if user already saved details for this method
    hint = ""
    if user["payout_method"] == method and user["payout_details"]:
        hint = f"\n\nSaved: <code>{html.escape(user['payout_details'])}</code> (type it again or send new)"
    context.user_data["awaiting"] = "wd_details"
    await update.message.reply_text(
        tr(lang, f"wd_ask_details_{method}") + hint,
        parse_mode=ParseMode.HTML,
        reply_markup=cancel_keyboard(lang),
    )


async def handle_wd_details_text(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> None:
    user = await ensure_access(update, context, require_join_live=True)
    if not user or not update.message:
        return
    db = get_db(context)
    lang = user["language"]
    method = context.user_data.get("wd_method", "UPI")
    amount = int(context.user_data.get("wd_amount", 0))
    details = text.strip()
    if not _valid_payout_details(method, details):
        await update.message.reply_text(
            f"❌ Invalid {method} format.\n" + tr(lang, f"wd_ask_details_{method}"),
            parse_mode=ParseMode.HTML,
            reply_markup=cancel_keyboard(lang),
        )
        return

    fee = db.get_int_setting("withdraw_fee_tokens", 0)
    rate = max(1, db.get_int_setting("tokens_per_rupee", 100))
    net = max(0, amount - fee)
    rupees = f"{net / rate:.2f}"
    context.user_data["wd_details"] = details
    context.user_data.pop("awaiting", None)

    await update.message.reply_text(
        f"🧾 <b>CONFIRM WITHDRAWAL</b>\n━━━━━━━━━━━━━━━━━━━━\n"
        f"• Name: <b>{html.escape(user['first_name'] or 'User')}</b>\n"
        f"• Points: <b>{amount:,} tk</b> (Net: ₹{rupees})\n"
        f"• Fee: <b>{fee:,} tk</b>\n"
        f"• {method} ID: <code>{html.escape(details)}</code>\n"
        f"• Time: <b>{db.get_setting('processing_time_text', '24-72 hours')}</b>\n\n"
        f"Tap <b>✅ Confirm</b> to submit your request.",
        parse_mode=ParseMode.HTML,
        reply_markup=withdraw_confirm_keyboard(lang),
    )


async def cb_wd_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await ensure_access(update, context, require_join_live=True)
    if not user:
        return
    db = get_db(context)
    lang = user["language"]
    amount = int(context.user_data.pop("wd_amount", 0))
    method = context.user_data.pop("wd_method", "")
    details = context.user_data.pop("wd_details", "")
    if not amount or not method or not details:
        await send_or_edit(update, tr(lang, "wd_cancelled"), reply_markup=back_home_keyboard(lang))
        return

    all_ok, _ = await check_all_required_channels(context.bot, db, user["telegram_id"])
    ok, info = db.create_withdrawal(user["telegram_id"], amount, method, details, all_ok)
    if not ok:
        miss = info.get("missing_hi" if lang == "hi" else "missing_en", [info.get("error", "Failed")])
        await send_or_edit(
            update,
            tr(lang, "wd_ineligible", missing="\n".join(f"• {html.escape(str(m))}" for m in miss)),
            reply_markup=back_home_keyboard(lang),
        )
        return

    await send_or_edit(
        update,
        tr(
            lang,
            "wd_created",
            code=info["code"],
            amount=info["amount"],
            rupees=info["rupee_amount"],
            proc_time=db.get_setting("processing_time_text", "24-72 hours"),
        ),
        reply_markup=back_home_keyboard(lang),
    )

    flag_line = f"\n🚨 <b>FLAGGED:</b> {html.escape(info['flag_reason'])}" if info["flagged"] else ""
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("⏳ Processing", callback_data=f"adm:wd_proc:{info['id']}"),
                InlineKeyboardButton("✅ Mark Paid", callback_data=f"adm:wd_paid:{info['id']}"),
            ],
            [InlineKeyboardButton("❌ Reject", callback_data=f"adm:wd_rej:{info['id']}")],
        ]
    )
    await notify_admins(
        context.bot,
        f"🏧 <b>NEW WITHDRAWAL REQUEST — {info['code']}</b>{flag_line}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"👤 <b>Name:</b> {html.escape(user['first_name'] or 'User')} (@{html.escape(user['username'] or '-')})\n"
        f"🆔 <b>User ID:</b> <code>{user['telegram_id']}</code>\n"
        f"💰 <b>Points Requested:</b> {info['amount']:,} tk (≈ <b>₹{info['rupee_amount']}</b>)\n"
        f"💳 <b>{info['method']} ID:</b> <code>{html.escape(info['details'])}</code>\n"
        f"━━━━━━━━━━━━━━━━━━━━",
        reply_markup=kb,
    )


async def cb_wd_user_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE, wid: int) -> None:
    user = await ensure_access(update, context)
    if not user:
        return
    db = get_db(context)
    ok, info = db.update_withdrawal_status(wid, "cancelled", reason="Cancelled by user", by_user_tg_id=user["telegram_id"])
    if update.callback_query:
        if ok:
            await update.callback_query.answer(f"{info['code']} cancelled & refunded!", show_alert=True)
            await send_or_edit(
                update,
                f"✅ Request <b>{info['code']}</b> cancelled. <b>{info['amount']:,} tokens</b> returned to your wallet.",
                reply_markup=back_home_keyboard(user["language"]),
            )
        else:
            await update.callback_query.answer("Cannot cancel this request anymore.", show_alert=True)
