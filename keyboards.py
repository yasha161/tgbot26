"""
Inline & Reply Keyboards for Priyanka Grow Bot.
"""
from __future__ import annotations

from urllib.parse import quote_plus
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup

from i18n import tr


def reply_main_menu(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        [
            [tr(lang, "btn_earn"), tr(lang, "btn_daily")],
            [tr(lang, "btn_refer"), tr(lang, "btn_wallet")],
            [tr(lang, "btn_withdraw"), tr(lang, "btn_leaderboard")],
            [tr(lang, "btn_how"), tr(lang, "btn_support")],
            [tr(lang, "btn_settings")],
        ],
        resize_keyboard=True,
        input_field_placeholder="Choose an option...",
    )


def inline_main_menu(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(tr(lang, "btn_earn"), callback_data="menu:earn"),
                InlineKeyboardButton(tr(lang, "btn_daily"), callback_data="menu:daily"),
            ],
            [
                InlineKeyboardButton(tr(lang, "btn_refer"), callback_data="menu:refer"),
                InlineKeyboardButton(tr(lang, "btn_wallet"), callback_data="menu:wallet"),
            ],
            [
                InlineKeyboardButton(tr(lang, "btn_withdraw"), callback_data="menu:withdraw"),
                InlineKeyboardButton(tr(lang, "btn_leaderboard"), callback_data="menu:lb:earn:week"),
            ],
            [
                InlineKeyboardButton(tr(lang, "btn_how"), callback_data="menu:how"),
                InlineKeyboardButton(tr(lang, "btn_support"), callback_data="menu:support"),
            ],
            [
                InlineKeyboardButton(tr(lang, "btn_settings"), callback_data="menu:settings"),
            ],
        ]
    )


def join_gate_keyboard(lang: str, channels: list[dict]) -> InlineKeyboardMarkup:
    rows = []
    for ch in channels:
        uname = ch["channel_username"]
        if uname.startswith("@"):
            url = f"https://t.me/{uname[1:]}"
            label = f"📢 Join {ch.get('title') or uname}"
            rows.append([InlineKeyboardButton(label, url=url)])
    rows.append([InlineKeyboardButton(tr(lang, "btn_verify"), callback_data="gate:verify")])
    return InlineKeyboardMarkup(rows)


def earn_menu_keyboard(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(tr(lang, "btn_tasks"), callback_data="menu:tasks"),
                InlineKeyboardButton(tr(lang, "btn_daily"), callback_data="menu:daily"),
            ],
            [
                InlineKeyboardButton(tr(lang, "btn_spin"), callback_data="earn:spin"),
                InlineKeyboardButton(tr(lang, "btn_promo"), callback_data="earn:promo"),
            ],
            [InlineKeyboardButton(tr(lang, "btn_refer"), callback_data="menu:refer")],
            [InlineKeyboardButton(tr(lang, "btn_back_menu"), callback_data="menu:home")],
        ]
    )


def wallet_keyboard(lang: str) -> InlineKeyboardMarkup:
    coach_lbl = "✨ AI Rank Coach" if lang == "en" else "✨ AI रैंक टिप"
    upi_lbl = "💳 Add / Change UPI" if lang == "en" else "💳 UPI जोड़ें / बदलें"
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(tr(lang, "btn_history"), callback_data="wallet:hist:0"),
                InlineKeyboardButton(tr(lang, "btn_wd_history"), callback_data="wallet:wdhist"),
            ],
            [
                InlineKeyboardButton(upi_lbl, callback_data="set:upi"),
                InlineKeyboardButton(coach_lbl, callback_data="wallet:aicoach"),
            ],
            [InlineKeyboardButton(tr(lang, "btn_withdraw"), callback_data="menu:withdraw")],
            [InlineKeyboardButton(tr(lang, "btn_back_menu"), callback_data="menu:home")],
        ]
    )


def history_pagination_keyboard(lang: str, page: int, total_pages: int) -> InlineKeyboardMarkup:
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("◀ Prev", callback_data=f"wallet:hist:{page - 1}"))
    if page + 1 < total_pages:
        nav.append(InlineKeyboardButton("Next ▶", callback_data=f"wallet:hist:{page + 1}"))
    rows = [nav] if nav else []
    rows.append([InlineKeyboardButton("💼 Wallet", callback_data="menu:wallet"),
                 InlineKeyboardButton(tr(lang, "btn_back_menu"), callback_data="menu:home")])
    return InlineKeyboardMarkup(rows)


def refer_keyboard(lang: str, ref_link: str, custom_share_text: str = "") -> InlineKeyboardMarkup:
    if (custom_share_text or "").strip():
        raw_share = custom_share_text.strip()
    elif lang == "hi":
        raw_share = (
            "रुको… लोग Telegram पर रोज़ 2 मिनट के टास्क से UPI निकाल रहे हैं? 👀\n"
            "मैंने भी ट्राई किया, तुरंत बोनस मिला — खुद चेक कर लो (50 टोकन फ्री) 👇"
        )
    else:
        raw_share = (
            "Wait… log Telegram par roz 2 min tasks se UPI withdraw kar rahe hain? 👀\n"
            "Maine try kiya & first bonus instant mila — khud dekh lo (50 tokens free) 👇"
        )
    share_text = quote_plus(raw_share)
    share_url = f"https://t.me/share/url?url={quote_plus(ref_link)}&text={share_text}"
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(tr(lang, "btn_share_ref"), url=share_url)],
            [InlineKeyboardButton("🏆 Referral Leaderboard", callback_data="menu:lb:ref:week")],
            [InlineKeyboardButton(tr(lang, "btn_back_menu"), callback_data="menu:home")],
        ]
    )


def leaderboard_keyboard(lang: str, mode: str, period: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(f"{'• ' if mode == 'earn' else ''}💰 Top Earners", callback_data=f"menu:lb:earn:{period}"),
                InlineKeyboardButton(f"{'• ' if mode == 'ref' else ''}👥 Top Referrers", callback_data=f"menu:lb:ref:{period}"),
            ],
            [
                InlineKeyboardButton(f"{'• ' if period == 'week' else ''}📅 Weekly", callback_data=f"menu:lb:{mode}:week"),
                InlineKeyboardButton(f"{'• ' if period == 'all' else ''}🌟 All-Time", callback_data=f"menu:lb:{mode}:all"),
            ],
            [InlineKeyboardButton(tr(lang, "btn_back_menu"), callback_data="menu:home")],
        ]
    )


def tasks_list_keyboard(lang: str, tasks: list[dict]) -> InlineKeyboardMarkup:
    rows = []
    icon_map = {"join": "📢", "visit": "🔗", "proof": "📸"}
    for t in tasks[:20]:
        ic = icon_map.get(t["type"], "📋")
        sp = "✅ " if t.get("is_sponsor") else ""
        st = " (⏳)" if t.get("user_status") == "pending" else ""
        rows.append([InlineKeyboardButton(f"{ic} {sp}{t['title']} (+{t['reward']}){st}", callback_data=f"task:open:{t['id']}")])
    rows.append([InlineKeyboardButton(tr(lang, "btn_back_menu"), callback_data="menu:earn")])
    return InlineKeyboardMarkup(rows)


def task_action_keyboard(lang: str, task: dict) -> InlineKeyboardMarkup:
    tid = task["id"]
    rows = []
    if task["type"] in ("join", "visit"):
        rows.append([InlineKeyboardButton("▶️ Start Task", url=task["link"])])
        rows.append([InlineKeyboardButton("✅ Verify", callback_data=f"task:verify:{tid}")])
    elif task["type"] == "proof":
        if task["link"].startswith("http"):
            rows.append([InlineKeyboardButton("▶️ Open Link", url=task["link"])])
        rows.append([InlineKeyboardButton("📸 Submit Screenshot Proof", callback_data=f"task:proof:{tid}")])
    rows.append([InlineKeyboardButton("◀ Back to Tasks", callback_data="menu:tasks")])
    return InlineKeyboardMarkup(rows)


def withdraw_methods_keyboard(lang: str, methods: list[str], has_saved_upi: bool = False) -> InlineKeyboardMarkup:
    upi_lbl = "🔄 Change UPI ID" if has_saved_upi else "💳 Add UPI ID"
    if lang == "hi":
        upi_lbl = "🔄 UPI ID बदलें" if has_saved_upi else "💳 UPI ID जोड़ें"
    btns = [InlineKeyboardButton(m, callback_data=f"wd:method:{m}") for m in methods]
    return InlineKeyboardMarkup([
        btns,
        [InlineKeyboardButton(upi_lbl, callback_data="set:upi")],
        [InlineKeyboardButton(tr(lang, "btn_cancel"), callback_data="menu:home")],
    ])


def withdraw_amount_keyboard(lang: str, min_bal: int, limit_bal: int) -> InlineKeyboardMarkup:
    presets = [v for v in (min_bal, 2500, 5000, 10000) if min_bal <= v <= limit_bal]
    # Deduplicate keeping order
    seen = set()
    uniq = []
    for v in presets:
        if v not in seen:
            seen.add(v)
            uniq.append(v)
    rows = []
    if uniq:
        rows.append([InlineKeyboardButton(f"{v:,} tk", callback_data=f"wd:amt:{v}") for v in uniq[:3]])
    row2 = []
    if limit_bal > min_bal and limit_bal not in uniq[:3]:
        row2.append(InlineKeyboardButton(f"Max ({limit_bal:,} tk)", callback_data=f"wd:amt:{limit_bal}"))
    cust_lbl = "✏️ Custom Points" if lang == "en" else "✏️ कस्टम पॉइंट्स"
    row2.append(InlineKeyboardButton(cust_lbl, callback_data="wd:amt:custom"))
    rows.append(row2)
    rows.append([InlineKeyboardButton(tr(lang, "btn_cancel"), callback_data="menu:home")])
    return InlineKeyboardMarkup(rows)


def withdraw_confirm_keyboard(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(tr(lang, "btn_confirm"), callback_data="wd:confirm"),
                InlineKeyboardButton(tr(lang, "btn_cancel"), callback_data="wd:cancel"),
            ]
        ]
    )


def support_keyboard(
    lang: str,
    support_username: str = "",
    alt_contact: str = "",
    channel_url: str = "",
) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(tr(lang, "btn_faq"), callback_data="sup:faq"),
            InlineKeyboardButton(tr(lang, "btn_contact_support"), callback_data="sup:new"),
        ]
    ]
    links = []
    su = (support_username or "").strip()
    if su.startswith("@") and len(su) > 1:
        links.append(InlineKeyboardButton("💬 Direct Support", url=f"https://t.me/{su[1:]}"))
    elif su.startswith("http"):
        links.append(InlineKeyboardButton("💬 Direct Support", url=su))
    cu = (channel_url or "").strip()
    if cu.startswith("http"):
        links.append(InlineKeyboardButton("👥 Support Group", url=cu))
    elif cu.startswith("@") and len(cu) > 1:
        links.append(InlineKeyboardButton("👥 Support Group", url=f"https://t.me/{cu[1:]}"))
    if links:
        rows.append(links)
    ac = (alt_contact or "").strip()
    if ac.startswith("@") and len(ac) > 1 and ac != su:
        rows.append([InlineKeyboardButton(f"🆔 {ac}", url=f"https://t.me/{ac[1:]}")])
    elif ac.startswith("http"):
        rows.append([InlineKeyboardButton("🔗 Other Contact", url=ac)])
    rows.append([InlineKeyboardButton(tr(lang, "btn_back_menu"), callback_data="menu:home")])
    return InlineKeyboardMarkup(rows)


def settings_keyboard(lang: str, notifications: int) -> InlineKeyboardMarkup:
    other_lang = "hi" if lang == "en" else "en"
    lang_btn = "🇮🇳 Switch to Hindi" if lang == "en" else "🇬🇧 English में बदलें"
    notif_btn = "🔔 Notifications: ON" if notifications else "🔕 Notifications: OFF"
    upi_btn = "💳 Add / Change UPI ID" if lang == "en" else "💳 UPI ID जोड़ें / बदलें"
    payout_btn = "🏦 Other Payout (Paytm/Bank)" if lang == "en" else "🏦 अन्य पेआउट (Paytm/Bank)"
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(upi_btn, callback_data="set:upi")],
            [InlineKeyboardButton(payout_btn, callback_data="set:payout")],
            [InlineKeyboardButton(lang_btn, callback_data=f"set:lang:{other_lang}")],
            [InlineKeyboardButton(notif_btn, callback_data="set:notif")],
            [InlineKeyboardButton(tr(lang, "btn_back_menu"), callback_data="menu:home")],
        ]
    )


def cancel_keyboard(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton(tr(lang, "btn_cancel"), callback_data="flow:cancel")]])


def back_home_keyboard(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton(tr(lang, "btn_back_menu"), callback_data="menu:home")]])


def admin_main_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("📊 Stats", callback_data="adm:stats"),
                InlineKeyboardButton("💳 Withdrawals", callback_data="adm:wds"),
            ],
            [
                InlineKeyboardButton("✅ Tasks", callback_data="adm:tasks"),
                InlineKeyboardButton("📸 Proofs", callback_data="adm:proofs"),
            ],
            [
                InlineKeyboardButton("👤 Users", callback_data="adm:users"),
                InlineKeyboardButton("📢 Broadcast", callback_data="adm:broadcast"),
            ],
            [
                InlineKeyboardButton("🎟 Promo Codes", callback_data="adm:promos"),
                InlineKeyboardButton("📢 Req Channels", callback_data="adm:channels"),
            ],
            [
                InlineKeyboardButton("🎫 Tickets", callback_data="adm:tickets"),
                InlineKeyboardButton("⚙️ Settings", callback_data="adm:settings"),
            ],
            [
                InlineKeyboardButton("📤 Export Users CSV", callback_data="adm:exp:users"),
                InlineKeyboardButton("📤 Export WD CSV", callback_data="adm:exp:wds"),
            ],
            [InlineKeyboardButton("🏠 User Menu", callback_data="menu:home")],
        ]
    )
