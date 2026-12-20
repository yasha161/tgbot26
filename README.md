# Priyanka Grow Bot (Telegram Earn Bot v1.0)

Complete, production-ready Telegram reward & referral bot built with **python-telegram-bot v22+** and **SQLite (WAL)**, matching the v1.0 PRD for **@priyankagrow**.

## Features Implemented
- **Mandatory Join Gate** (`@priyankagrow` + extra admin-managed channels via `getChatMember`), re-checked on every withdrawal.
- **English & Hindi (`i18n.py`)**, switchable in Settings.
- **Earning Modules**: Welcome bonus (once), Daily Check-in + Streak bonus, Partner Channel Tasks (`join`), Timer-based Visit Tasks (`visit`), Manual Screenshot Proof Tasks (`proof`), Lucky Spin (`3/day`), Promo Codes.
- **Referral System**: Unique `ref_<id>` links, 24-hour channel-stay anti-fraud hold, optional 5% task commission, milestone bonuses (`10` = +500, `50` = +3,000), referral leaderboard.
- **Wallet & Withdrawals**: Integer-only ledger, idempotent transactions, rank multipliers (`Bronze` → `Platinum`), paginated history, 7-point withdrawal validation, `WD-XXXXXX` request IDs, cancel while Pending, UPI/Paytm/Bank support, duplicate payout detection & velocity flags.
- **Support Tickets**: `/help`, `/faq`, `/support`, `SUP-XXXXXX` ticket IDs, in-chat admin replies.
- **Full Admin Panel (`/admin`)**: Stats, Segmented Broadcast (text/photo/button), Withdrawals Queue (Processing/Paid+UTR/Reject+Refund), Tasks CRUD + Proof Review, Users Search/Adjust/Ban/Unban, Promo Codes, Required Channels, Tickets, Settings Editor, CSV Exports.
- **Background Jobs**: Automatic 24h referral validation, opt-in daily reminders, and daily online SQLite backups (`backups/`).

## Quick Setup
1. **Create a Bot via `@BotFather`**:
   - Send `/newbot`, copy the `BOT_TOKEN`.
   - Use **separate tokens** for testing and production. Never share or commit your token!
2. **Add Bot as Admin of `@priyankagrow`**:
   - Channel Info → Administrators → Add Admin (needed so `getChatMember` works).
3. **Configure `.env`**:
   - Copy `.env.example` to `.env` inside `priyanka_grow_bot/`:
     ```powershell
     Copy-Item D:\Only-For-Think\priyanka_grow_bot\.env.example D:\Only-For-Think\priyanka_grow_bot\.env
     ```
   - Set `BOT_TOKEN`, `BOT_USERNAME`, and `ADMIN_IDS` (get your numeric ID from `@userinfobot`).
4. **Run Automated Tests**:
   ```powershell
   D:\Only-For-Think\.venv\Scripts\python.exe D:\Only-For-Think\priyanka_grow_bot\test_bot_logic.py
   ```
5. **Start the Bot (Local Polling Mode)**:
   ```powershell
   D:\Only-For-Think\.venv\Scripts\python.exe D:\Only-For-Think\priyanka_grow_bot\bot.py
   ```

## Production Webhook Mode
Set `WEBHOOK_URL=https://your-domain.com/telegram-webhook`, `WEBHOOK_PORT=8443`, and `WEBHOOK_SECRET=<random>` in `.env`. On a VPS, run behind HTTPS (Caddy/Nginx) and swap SQLite for PostgreSQL once exceeding ~10,000 active users.
