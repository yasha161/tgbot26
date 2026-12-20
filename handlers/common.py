"""
Shared middleware helpers: channel membership gate, rate limiter,
ban/maintenance guards, and safe message rendering.
"""
from __future__ import annotations

import logging
import time
from typing import Any

from telegram import Update
from telegram.constants import ChatMemberStatus, ParseMode
from telegram.error import BadRequest, Forbidden, TelegramError
from telegram.ext import ContextTypes

from config import ADMIN_IDS, CLAIM_RATE_LIMIT_SECONDS, RATE_LIMIT_SECONDS
from db import Database
from i18n import tr
from keyboards import join_gate_keyboard

logger = logging.getLogger(__name__)

# Simple in-memory rate limiter (swap to Redis for multi-instance production)
_last_action_ts: dict[tuple[int, str], float] = {}


def get_db(context: ContextTypes.DEFAULT_TYPE) -> Database:
    return context.bot_data["db"]


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


def check_rate_limit(user_id: int, bucket: str = "ui", window: float = RATE_LIMIT_SECONDS) -> bool:
    """Returns True if action is ALLOWED, False if rate-limited."""
    now = time.monotonic()
    key = (user_id, bucket)
    prev = _last_action_ts.get(key, 0.0)
    if (now - prev) < window:
        return False
    _last_action_ts[key] = now
    return True


def check_claim_rate_limit(user_id: int, action: str) -> bool:
    return check_rate_limit(user_id, bucket=f"claim:{action}", window=CLAIM_RATE_LIMIT_SECONDS)


async def is_user_member_of_channel(bot, channel: str, user_id: int) -> bool:
    """Checks Telegram channel membership using getChatMember.
    Bot MUST be an admin in the target channel."""
    try:
        member = await bot.get_chat_member(chat_id=channel, user_id=user_id)
        if member.status in (
            ChatMemberStatus.MEMBER,
            ChatMemberStatus.ADMINISTRATOR,
            ChatMemberStatus.OWNER,
        ):
            return True
        if member.status == ChatMemberStatus.RESTRICTED and getattr(member, "is_member", False):
            return True
        return False
    except (BadRequest, Forbidden, TelegramError) as exc:
        logger.warning("getChatMember failed for %s / user %s: %s", channel, user_id, exc)
        return False


async def check_all_required_channels(bot, db: Database, user_id: int) -> tuple[bool, list[dict[str, Any]]]:
    """Returns (all_joined, list_of_missing_channels)."""
    channels = db.list_required_channels(active_only=True)
    if not channels:
        return True, []
    missing = []
    for ch in channels:
        ok = await is_user_member_of_channel(bot, ch["channel_username"], user_id)
        if not ok:
            missing.append(ch)
    return len(missing) == 0, missing


async def send_or_edit(update: Update, text: str, reply_markup=None, disable_preview: bool = True) -> None:
    """Edits message on callback query cleanly; otherwise replies to message."""
    if update.callback_query and update.callback_query.message:
        try:
            await update.callback_query.edit_message_text(
                text=text,
                parse_mode=ParseMode.HTML,
                reply_markup=reply_markup,
                disable_web_page_preview=disable_preview,
            )
            return
        except BadRequest as exc:
            if "not modified" in str(exc).lower():
                return
            logger.debug("edit_message_text fallback: %s", exc)
    target = update.effective_message
    if target:
        await target.reply_text(
            text=text,
            parse_mode=ParseMode.HTML,
            reply_markup=reply_markup,
            disable_web_page_preview=disable_preview,
        )


async def ensure_access(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    require_join_live: bool = False,
    allow_unverified: bool = False,
) -> dict[str, Any] | None:
    """Central gate: checks rate limit, maintenance mode, ban status, and channel join gate.
    Returns user dict if permitted, or None after sending an explanatory reply."""
    tg_user = update.effective_user
    if not tg_user:
        return None
    db = get_db(context)

    if not check_rate_limit(tg_user.id):
        if update.callback_query:
            await update.callback_query.answer(tr("en", "rate_limit"), show_alert=False)
        return None

    user, _ = db.upsert_user(tg_user.id, tg_user.username, tg_user.first_name)
    lang = user["language"]

    if db.get_setting("maintenance_mode", "0") == "1" and not is_admin(tg_user.id):
        await send_or_edit(update, tr(lang, "maintenance_msg"))
        return None

    if user["status"] == "banned" and not is_admin(tg_user.id):
        await send_or_edit(update, tr(lang, "banned_msg", reason=user["ban_reason"] or "Policy violation"))
        return None

    if allow_unverified:
        return user

    if not user["verified"] or require_join_live:
        all_ok, missing = await check_all_required_channels(context.bot, db, tg_user.id)
        if not all_ok:
            # Show all active required channels if unverified, or missing ones on re-check
            show_chs = missing if require_join_live else db.list_required_channels(active_only=True)
            ch_lines = "\n".join(f"• {c['channel_username']}" for c in show_chs)
            await send_or_edit(
                update,
                tr(lang, "join_gate_msg", channels_list=ch_lines),
                reply_markup=join_gate_keyboard(lang, show_chs),
            )
            return None
        if not user["verified"]:
            db.mark_verified_and_grant_welcome(tg_user.id)
            user = db.get_user(tg_user.id) or user

    return user


async def notify_admins(bot, text: str, reply_markup=None) -> None:
    for aid in ADMIN_IDS:
        try:
            await bot.send_message(
                chat_id=aid,
                text=text,
                parse_mode=ParseMode.HTML,
                reply_markup=reply_markup,
                disable_web_page_preview=True,
            )
        except TelegramError as exc:
            logger.warning("Failed to notify admin %s: %s", aid, exc)
