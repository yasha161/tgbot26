"""
Priyanka Grow Bot — Main Entrypoint (python-telegram-bot v22+).
Required Channel: @priyankagrow (configurable via REQUIRED_CHANNEL env var).
Tokens are loaded strictly from environment variable BOT_TOKEN.
"""
from __future__ import annotations

import asyncio
import html
import logging
import sys
from contextlib import suppress

from telegram import Update
from telegram.constants import ParseMode
from telegram.error import TelegramError
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from config import BOT_TOKEN, DB_PATH, WEBHOOK_PORT, WEBHOOK_SECRET, WEBHOOK_URL
from db import Database
from handlers import admin as adm_h
from handlers import support as sup_h
from handlers import tasks as task_h
from handlers import user as user_h
from handlers import withdraw as wd_h
from handlers.common import check_all_required_channels, get_db, is_admin
from i18n import all_button_texts, tr

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
# Prevent BOT_TOKEN URLs from appearing in logs
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logger = logging.getLogger("money_monk_bot")


# ------------------------------------------------------------------
# CALLBACK ROUTER
# ------------------------------------------------------------------
async def callback_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.data:
        return
    data = query.data

    try:
        # Join Gate
        if data == "gate:verify":
            await user_h.cb_gate_verify(update, context)
            return

        # Generic Cancel
        if data == "flow:cancel":
            context.user_data.pop("awaiting", None)
            context.user_data.pop("proof_task_id", None)
            await query.answer("Cancelled")
            await user_h.show_main_menu(update, context)
            return

        # Main Menus
        if data == "menu:home":
            await user_h.show_main_menu(update, context)
        elif data == "menu:earn":
            await user_h.show_earn_menu(update, context)
        elif data == "menu:daily":
            await user_h.show_daily_bonus(update, context)
        elif data == "menu:refer":
            await user_h.show_refer(update, context)
        elif data == "menu:wallet":
            await user_h.show_wallet(update, context)
        elif data == "menu:withdraw":
            await wd_h.start_withdraw(update, context)
        elif data == "menu:tasks":
            await task_h.show_tasks(update, context)
        elif data == "menu:how":
            await user_h.show_how_it_works(update, context)
        elif data == "menu:support":
            await sup_h.show_support_menu(update, context)
        elif data == "menu:settings":
            await user_h.show_settings(update, context)
        elif data.startswith("menu:lb:"):
            parts = data.split(":")
            await user_h.show_leaderboard(update, context, mode=parts[2], period=parts[3])

        # Earn Actions
        elif data == "earn:spin":
            await user_h.cb_play_spin(update, context)
        elif data == "earn:promo":
            await user_h.start_promo_input(update, context)

        # Wallet
        elif data.startswith("wallet:hist:"):
            page = int(data.split(":")[2])
            await user_h.show_tx_history(update, context, page=page)
        elif data == "wallet:wdhist":
            await user_h.show_user_withdraw_history(update, context)
        elif data == "wallet:aicoach":
            await user_h.cb_ai_rank_coach(update, context)

        # Tasks
        elif data.startswith("task:open:"):
            await task_h.open_task(update, context, int(data.split(":")[2]))
        elif data.startswith("task:verify:"):
            await task_h.verify_task(update, context, int(data.split(":")[2]))
        elif data.startswith("task:proof:"):
            await task_h.start_proof_submission(update, context, int(data.split(":")[2]))

        # Withdraw
        elif data.startswith("wd:method:"):
            await wd_h.cb_wd_method(update, context, data.split(":")[2])
        elif data.startswith("wd:amt:"):
            await wd_h.cb_wd_quick_amount(update, context, data.split(":")[2])
        elif data == "wd:confirm":
            await wd_h.cb_wd_confirm(update, context)
        elif data == "wd:cancel":
            for k in ("wd_method", "wd_amount", "wd_details", "awaiting"):
                context.user_data.pop(k, None)
            await query.answer("Cancelled")
            await user_h.show_main_menu(update, context)
        elif data.startswith("wd:usercancel:"):
            await wd_h.cb_wd_user_cancel(update, context, int(data.split(":")[2]))

        # Support
        elif data == "sup:faq":
            await sup_h.show_faq(update, context)
        elif data == "sup:new":
            await sup_h.start_support_ticket(update, context)

        # Settings
        elif data.startswith("set:lang:"):
            await user_h.cb_set_lang(update, context, data.split(":")[2])
        elif data == "set:notif":
            await user_h.cb_toggle_notif(update, context)
        elif data == "set:payout":
            await user_h.start_settings_payout(update, context)
        elif data == "set:upi":
            await user_h.cb_settings_payout_method(update, context, "UPI")
        elif data.startswith("set:pm:"):
            await user_h.cb_settings_payout_method(update, context, data.split(":")[2])

        # Admin Panel (double-guarded inside handlers too)
        elif data.startswith("adm:"):
            if not is_admin(update.effective_user.id):
                await query.answer("🚫 Admin only", show_alert=True)
                return
            if data == "adm:home":
                await adm_h.cmd_admin(update, context)
            elif data == "adm:stats":
                await adm_h.admin_stats(update, context)
            elif data == "adm:wds":
                await adm_h.admin_withdrawals(update, context)
            elif data.startswith("adm:wd_proc:"):
                await adm_h.admin_wd_action(update, context, "proc", int(data.split(":")[2]))
            elif data.startswith("adm:wd_paid:"):
                await adm_h.admin_wd_action(update, context, "paid", int(data.split(":")[2]))
            elif data.startswith("adm:wd_rej:"):
                await adm_h.admin_wd_action(update, context, "rej", int(data.split(":")[2]))
            elif data == "adm:tasks":
                await adm_h.admin_tasks(update, context)
            elif data == "adm:task_new":
                await adm_h.start_admin_new_task(update, context)
            elif data.startswith("adm:task_st:"):
                _, _, tid, st = data.split(":")
                get_db(context).set_task_status(int(tid), st, update.effective_user.id)
                await query.answer(f"Task #{tid} → {st}")
                await adm_h.admin_tasks(update, context)
            elif data == "adm:proofs":
                await adm_h.admin_proofs(update, context)
            elif data.startswith("adm:proof_ok:"):
                _, _, tid, uid = data.split(":")
                await adm_h.admin_proof_action(update, context, True, int(tid), int(uid))
            elif data.startswith("adm:proof_no:"):
                _, _, tid, uid = data.split(":")
                await adm_h.admin_proof_action(update, context, False, int(tid), int(uid))
            elif data == "adm:users":
                await adm_h.start_admin_user_search(update, context)
            elif data.startswith("adm:u_bal:"):
                context.user_data["awaiting"] = "adm_user_balance"
                context.user_data["adm_target_id"] = int(data.split(":")[2])
                await query.message.reply_text("Send adjustment: <code>+500 reason</code> or <code>-200 reason</code>", parse_mode=ParseMode.HTML)
            elif data.startswith("adm:u_ban:"):
                tg_id = int(data.split(":")[2])
                get_db(context).ban_user(tg_id, "Admin ban", update.effective_user.id)
                await query.answer("User banned!", show_alert=True)
            elif data.startswith("adm:u_unban:"):
                tg_id = int(data.split(":")[2])
                get_db(context).unban_user(tg_id, update.effective_user.id)
                await query.answer("User unbanned!", show_alert=True)
            elif data == "adm:promos":
                await adm_h.admin_promos(update, context)
            elif data == "adm:promo_new":
                context.user_data["awaiting"] = "adm_new_promo"
                await query.message.reply_text("Send: <code>CODE | reward | max_uses | optional_YYYY-MM-DD</code>", parse_mode=ParseMode.HTML)
            elif data == "adm:channels":
                await adm_h.admin_channels(update, context)
            elif data == "adm:ch_add":
                context.user_data["awaiting"] = "adm_add_channel"
                await query.message.reply_text("Send: <code>@channelusername | Display Title</code>", parse_mode=ParseMode.HTML)
            elif data.startswith("adm:ch_del:"):
                get_db(context).remove_required_channel(int(data.split(":")[2]), update.effective_user.id)
                await query.answer("Channel removed")
                await adm_h.admin_channels(update, context)
            elif data == "adm:tickets":
                await adm_h.admin_tickets(update, context)
            elif data.startswith("adm:tkt_rep:"):
                context.user_data["awaiting"] = "adm_ticket_reply"
                context.user_data["adm_target_id"] = int(data.split(":")[2])
                await query.message.reply_text("Type your reply message for this ticket:")
            elif data == "adm:settings":
                await adm_h.admin_settings(update, context)
            elif data == "adm:set_edit":
                context.user_data["awaiting"] = "adm_set_edit"
                await query.message.reply_text("Send: <code>key=value</code> (e.g. <code>min_withdraw_tokens=5000</code>)", parse_mode=ParseMode.HTML)
            elif data == "adm:set_maint":
                db = get_db(context)
                nxt = "0" if db.get_setting("maintenance_mode", "0") == "1" else "1"
                db.set_setting("maintenance_mode", nxt, admin_id=update.effective_user.id)
                await query.answer(f"Maintenance {'ON' if nxt == '1' else 'OFF'}")
                await adm_h.admin_settings(update, context)
            elif data == "adm:broadcast":
                await adm_h.admin_broadcast_menu(update, context)
            elif data.startswith("adm:bc_seg:"):
                seg = data.split(":")[2]
                context.user_data["bc_seg"] = seg
                context.user_data["awaiting"] = "adm_broadcast"
                await query.message.reply_text(
                    f"📢 Send text or photo+caption for segment <b>{seg}</b>.\n"
                    "Optional button line at end:\n<code>BUTTON: Join Now | https://t.me/priyankagrow</code>",
                    parse_mode=ParseMode.HTML,
                )
            elif data == "adm:exp:users":
                await adm_h.admin_export_csv(update, context, "users")
            elif data == "adm:exp:wds":
                await adm_h.admin_export_csv(update, context, "wds")
    except Exception:
        logger.exception("Error handling callback %s", data)
        if query:
            with suppress(TelegramError):
                await query.answer("⚠️ Please try again in a sec.", show_alert=True)


# ------------------------------------------------------------------
# TEXT & PHOTO ROUTER
# ------------------------------------------------------------------
async def text_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text:
        return
    txt = update.message.text.strip()

    # Reply keyboard buttons always break out of pending input state
    menu_dispatch = [
        ("btn_earn", user_h.show_earn_menu),
        ("btn_daily", user_h.show_daily_bonus),
        ("btn_refer", user_h.show_refer),
        ("btn_wallet", user_h.show_wallet),
        ("btn_withdraw", wd_h.start_withdraw),
        ("btn_leaderboard", lambda u, c: user_h.show_leaderboard(u, c, "earn", "week")),
        ("btn_how", user_h.show_how_it_works),
        ("btn_support", sup_h.show_support_menu),
        ("btn_settings", user_h.show_settings),
    ]
    for btn_key, handler_fn in menu_dispatch:
        if txt in all_button_texts(btn_key):
            context.user_data.pop("awaiting", None)
            await handler_fn(update, context)
            return

    awaiting = context.user_data.get("awaiting")
    if awaiting == "promo_code":
        await user_h.handle_promo_text(update, context, txt)
    elif awaiting == "settings_payout_details":
        await user_h.handle_settings_payout_text(update, context, txt)
    elif awaiting == "wd_amount":
        await wd_h.handle_wd_amount_text(update, context, txt)
    elif awaiting == "wd_details":
        await wd_h.handle_wd_details_text(update, context, txt)
    elif awaiting == "support_message":
        await sup_h.handle_support_message_text(update, context, txt)
    elif awaiting == "adm_wd_paid_ref":
        await adm_h.handle_adm_wd_paid_ref(update, context, txt)
    elif awaiting == "adm_wd_rej_reason":
        await adm_h.handle_adm_wd_rej_reason(update, context, txt)
    elif awaiting == "adm_new_task":
        await adm_h.handle_adm_new_task(update, context, txt)
    elif awaiting == "adm_user_search":
        await adm_h.handle_adm_user_search(update, context, txt)
    elif awaiting == "adm_user_balance":
        await adm_h.handle_adm_user_balance(update, context, txt)
    elif awaiting == "adm_new_promo":
        await adm_h.handle_adm_new_promo(update, context, txt)
    elif awaiting == "adm_add_channel":
        await adm_h.handle_adm_add_channel(update, context, txt)
    elif awaiting == "adm_ticket_reply":
        await adm_h.handle_adm_ticket_reply(update, context, txt)
    elif awaiting == "adm_set_edit":
        await adm_h.handle_adm_set_edit(update, context, txt)
    elif awaiting == "adm_broadcast":
        await adm_h.handle_adm_broadcast_send(update, context)
    else:
        await user_h.show_main_menu(update, context)


async def photo_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    awaiting = context.user_data.get("awaiting")
    if awaiting == "task_proof":
        await task_h.handle_proof_photo(update, context)
    elif awaiting == "adm_broadcast":
        await adm_h.handle_adm_broadcast_send(update, context)


# ------------------------------------------------------------------
# GLOBAL ERROR HANDLER
# ------------------------------------------------------------------
async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.exception("Unhandled exception in bot update: %s", context.error)


# ------------------------------------------------------------------
# BACKGROUND JOBS (No apscheduler required)
# ------------------------------------------------------------------
async def background_worker(app: Application) -> None:
    db: Database = app.bot_data["db"]
    last_backup_day = ""
    while True:
        try:
            # 1) Validate matured referrals (24h channel-stay rule)
            due = db.get_pending_referrals_due()
            for r in due:
                still_ok, _ = await check_all_required_channels(app.bot, db, r["referee_tg_id"])
                res = db.finalize_referral(r["ref_row_id"], still_ok)
                if res and res["status"] == "valid" and res["reward"] > 0 and res.get("referrer_notif"):
                    with suppress(TelegramError):
                        await app.bot.send_message(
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
                            await app.bot.send_message(
                                chat_id=res["referrer_tg_id"],
                                text=tr(
                                    res.get("referrer_lang", "en"),
                                    "ref_milestone_notif",
                                    count=res["valid_count"],
                                    bonus=res["milestone_awarded"],
                                ),
                                parse_mode=ParseMode.HTML,
                            )

            # 2) Opt-in daily bonus reminder
            for u in db.get_users_for_daily_reminder():
                msg = (
                    "🎁 Your <b>Daily Bonus</b> is ready! Tap /daily to claim and keep your streak alive 🔥"
                    if u["language"] == "en"
                    else "🎁 आपका <b>डेली बोनस</b> तैयार है! स्ट्रीक जारी रखने के लिए /daily भेजें 🔥"
                )
                with suppress(TelegramError):
                    await app.bot.send_message(chat_id=u["telegram_id"], text=msg, parse_mode=ParseMode.HTML)
                db.mark_daily_reminded(u["telegram_id"])
                await asyncio.sleep(0.05)

            # 3) Daily SQLite backup
            from db import utc_now
            today_key = utc_now().strftime("%Y-%m-%d")
            if today_key != last_backup_day:
                bpath = db.backup_database()
                logger.info("Daily DB backup saved: %s", bpath)
                last_backup_day = today_key
        except Exception:
            logger.exception("Background worker error")

        await asyncio.sleep(300)  # run every 5 minutes


async def post_init(app: Application) -> None:
    me = await app.bot.get_me()
    db: Database = app.bot_data["db"]
    if me.username and not db.get_setting("bot_username"):
        db.set_setting("bot_username", me.username)
    logger.info("Started @%s (id=%s)", me.username, me.id)
    app.bot_data["bg_task"] = asyncio.create_task(background_worker(app))


async def post_shutdown(app: Application) -> None:
    bg = app.bot_data.get("bg_task")
    if bg:
        bg.cancel()
        with suppress(asyncio.CancelledError):
            await bg
    db: Database = app.bot_data.get("db")
    if db:
        db.close()


def build_application(token: str, db_path=DB_PATH) -> Application:
    db = Database(db_path)
    app = (
        Application.builder()
        .token(token)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )
    app.bot_data["db"] = db

    # Commands (PRD Section 15)
    app.add_handler(CommandHandler("start", user_h.cmd_start))
    app.add_handler(CommandHandler("menu", user_h.show_main_menu))
    app.add_handler(CommandHandler("balance", user_h.show_wallet))
    app.add_handler(CommandHandler("daily", user_h.show_daily_bonus))
    app.add_handler(CommandHandler("refer", user_h.show_refer))
    app.add_handler(CommandHandler("withdraw", wd_h.start_withdraw))
    app.add_handler(CommandHandler("tasks", task_h.show_tasks))
    app.add_handler(CommandHandler("help", sup_h.show_support_menu))
    app.add_handler(CommandHandler("faq", sup_h.show_faq))
    app.add_handler(CommandHandler("support", sup_h.start_support_ticket))
    app.add_handler(CommandHandler("admin", adm_h.cmd_admin))

    # Inline button callbacks
    app.add_handler(CallbackQueryHandler(callback_router))

    # Photos & text input
    app.add_handler(MessageHandler(filters.PHOTO, photo_router))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_router))

    app.add_error_handler(error_handler)
    return app


def main() -> None:
    if not BOT_TOKEN:
        print(
            "ERROR: BOT_TOKEN is not set.\n"
            "Copy priyanka_grow_bot/.env.example to priyanka_grow_bot/.env and set BOT_TOKEN & ADMIN_IDS.\n"
            "NEVER commit or share your BOT_TOKEN publicly.",
            file=sys.stderr,
        )
        sys.exit(1)

    app = build_application(BOT_TOKEN)
    if WEBHOOK_URL:
        logger.info("Running in WEBHOOK mode at %s", WEBHOOK_URL)
        app.run_webhook(
            listen="0.0.0.0",
            port=WEBHOOK_PORT,
            url_path="telegram-webhook",
            webhook_url=WEBHOOK_URL,
            secret_token=WEBHOOK_SECRET or None,
        )
    else:
        logger.info("Running in LONG-POLLING mode (local / dev)")
        app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
