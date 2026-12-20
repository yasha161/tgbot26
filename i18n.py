"""
Multi-language strings for Priyanka Grow Bot (English & Hindi).
All UI text is kept here so new languages can be added effortlessly.
"""
from __future__ import annotations

STRINGS: dict[str, dict[str, str]] = {
    "en": {
        # Buttons (Reply Menu)
        "btn_earn": "💰 Earn Tokens",
        "btn_daily": "🎁 Daily Bonus",
        "btn_refer": "👥 Refer & Earn",
        "btn_wallet": "💼 My Wallet",
        "btn_withdraw": "🏧 Withdraw",
        "btn_leaderboard": "🏆 Leaderboard",
        "btn_how": "ℹ️ How It Works",
        "btn_support": "🆘 Support",
        "btn_settings": "⚙️ Settings",
        # Inline common
        "btn_join_channel": "📢 Join Channel",
        "btn_verify": "✅ I Joined, Verify",
        "btn_back_menu": "🏠 Main Menu",
        "btn_cancel": "❌ Cancel",
        "btn_confirm": "✅ Confirm",
        "btn_share_ref": "📤 Share Referral Link",
        "btn_tasks": "📋 View Tasks",
        "btn_spin": "🎰 Lucky Spin",
        "btn_promo": "🎟 Promo Code",
        "btn_history": "📜 Txn History",
        "btn_wd_history": "🏧 Withdraw History",
        "btn_faq": "❓ FAQ",
        "btn_contact_support": "🎫 Contact Support",
        # Gate & Welcome
        "join_gate_msg": (
            "✨ <b>MONEY MONK</b>  •  <i>Earn Rewards</i>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "🔒 <b>One Quick Step to Unlock</b>\n"
            "Join our official channel(s) below to activate your wallet & claim your welcome bonus:\n\n"
            "{channels_list}\n\n"
            "<i>Joined? Tap</i> <b>✅ I Joined, Verify</b> <i>below.</i>"
        ),
        "join_gate_failed": "⚠️ Not joined yet! Join channel & tap Verify.",
        "welcome_msg": (
            "💎 <b>WELCOME TO MONEY MONK, {first_name}!</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "Turn free minutes into real rewards:\n\n"
            "  1️⃣  Claim your <b>Daily Bonus</b> + streaks\n"
            "  2️⃣  Complete quick <b>Partner Tasks</b>\n"
            "  3️⃣  <b>Invite Friends</b> & earn big bonuses\n\n"
            "{bonus_line}\n\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "<i>Pick an option below to start earning</i> 👇"
        ),
        "bonus_credited_line": "🎁 <b>+{welcome_bonus} Tokens</b> Welcome Bonus credited!",
        "bonus_already_line": "✅ <b>Verified!</b> Your wallet is live and ready.",
        "maintenance_msg": "🛠 <b>Quick Upgrade</b>\nBack in a few minutes!",
        "banned_msg": "🚫 <b>Account Suspended</b>\nReason: {reason}\n\nAppeal via /support",
        "rate_limit": "⏳ Easy! Wait a second.",
        # Earn Menu
        "earn_menu": (
            "💰 <b>EARN TOKENS</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "Choose your fastest way to earn:\n\n"
            "  🎁  <b>Daily Bonus</b> — Every 24h + streak boost\n"
            "  📋  <b>Tasks</b> — Channels, links & quick proofs\n"
            "  🎰  <b>Lucky Spin</b> — <b>{spin_left}/{spin_limit}</b> plays left today\n"
            "  🎟  <b>Promo Code</b> — Redeem bonus codes\n"
            "  👥  <b>Refer & Earn</b> — <b>+{ref_reward} tokens</b> / friend\n\n"
            "━━━━━━━━━━━━━━━━━━━━"
        ),
        # Daily Bonus
        "daily_claimed": (
            "🎁 <b>DAILY BONUS CLAIMED</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "  • Base Reward: <b>+{base}</b>\n"
            "  • Streak (Day {streak}): <b>+{streak_extra}</b>\n"
            "  • Rank Boost: <b>×{mult}</b>\n\n"
            "✅ <b>+{total} Tokens</b> added to wallet!\n"
            "<i>Come back in 24h to keep your streak</i> 🔥"
        ),
        "daily_cooldown": "⏳ Claimed! Next bonus in <b>{h}h {m}m</b>.",
        # Spin Game
        "spin_result": (
            "🎰 <b>LUCKY SPIN</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "🎉 You won <b>+{reward} Tokens</b>!\n"
            "Spins left today: <b>{left}/{limit}</b>"
        ),
        "spin_limit": "🎰 No spins left ({limit}/{limit}). Back tomorrow!",
        # Promo
        "promo_ask": "🎟 Send your <b>promo code</b> below:",
        "promo_ok": "✅ Code <b>{code}</b> applied — <b>+{reward} Tokens</b>!",
        "promo_err_invalid": "⚠️ Invalid promo code.",
        "promo_err_expired": "⌛ Promo code expired.",
        "promo_err_limit_full": "⚠️ Promo limit reached.",
        "promo_err_already_used": "⚠️ Already redeemed this code.",
        # Wallet
        "wallet_msg": (
            "💼 <b>MY WALLET</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "🏅 Rank: <b>{rank}</b> (×{mult})   •   🔥 Streak: <b>{streak}d</b> <i>(Best {best}d)</i>\n\n"
            "  💰 Available:   <b>{balance:,} tk</b>  <i>(≈ ₹{bal_inr})</i>\n"
            "  ⏳ Pending:      <b>{pending:,} tk</b>\n"
            "  📈 Total Earned: <b>{earned:,} tk</b>\n"
            "  🏦 Withdrawn:    <b>{withdrawn:,} tk</b>\n"
            "  👥 Referrals:    <b>{valid_refs} valid</b>  <i>({pending_refs} pending)</i>\n\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "💱 <b>{rate} tk = ₹1</b>  •  Min Withdraw: <b>{min_wd:,} tk</b> (₹{min_wd_inr})"
        ),
        "history_empty": "📜 No transactions yet. Start completing tasks or claim your Daily Bonus!",
        "history_hdr": "📜 <b>Transaction History</b> (Page {page}/{pages})\n\n{lines}",
        # Refer
        "refer_msg": (
            "👥 <b>Refer & Earn</b>\n\n"
            "Invite friends with your unique link:\n"
            "<code>{ref_link}</code>\n\n"
            "• Reward per valid friend: <b>+{ref_reward} tokens</b>\n"
            "• Validation rule: Friend must join & stay {hold_hours}h in required channel(s)\n"
            "{comm_line}\n"
            "🏆 Milestones: 10 refs = +{m10} | 50 refs = +{m50}\n\n"
            "📊 <b>Your Stats</b>\n"
            "• Total Invited: <b>{total}</b>\n"
            "• Valid (Credited): <b>{valid}</b>\n"
            "• Pending ({hold_hours}h check): <b>{pending}</b>\n"
            "• Rejected: <b>{rejected}</b>"
        ),
        "ref_joined_notif": "🎉 <b>{name}</b> joined using your link & stayed verified! <b>+{reward} tokens</b> credited!",
        "ref_milestone_notif": "🏆 <b>Milestone Bonus!</b> You reached {count} valid referrals and earned <b>+{bonus} tokens</b>!",
        # Tasks
        "tasks_empty": "📋 No tasks available right now. Check back soon or invite friends!",
        "tasks_hdr": "📋 <b>Available Tasks</b>\n\nComplete tasks below to earn tokens. Verified sponsors carry a ✅ Sponsor tag.",
        "task_detail": (
            "{sponsor_tag}<b>{title}</b>\n"
            "{desc}\n\n"
            "Type: <b>{ttype}</b>\n"
            "Reward: <b>+{reward} tokens</b>\n"
            "Slots left: <b>{slots}</b>\n\n"
            "Tap <b>▶️ Start Task</b>, complete it, then tap <b>✅ Verify</b>."
        ),
        "task_done": "✅ Task verified! <b>+{reward} tokens</b> credited for <b>{title}</b>.",
        "task_not_joined": "⚠️ Join {channel} first!",
        "task_wait": "⏳ Wait {sec}s, then tap Verify.",
        "task_proof_ask": "📸 Please send a <b>screenshot photo</b> (with optional note) as proof for <b>{title}</b>:",
        "task_proof_submitted": "📨 Proof submitted for <b>{title}</b>! Admin will review it shortly.",
        "task_proof_approved": "🎉 Your proof for <b>{title}</b> was approved! <b>+{reward} tokens</b> credited.",
        "task_proof_rejected": "❌ Your proof for <b>{title}</b> was rejected.\nReason: {reason}",
        "task_already": "✅ You already completed this task (or quota is full).",
        # Withdraw
        "wd_ineligible": (
            "🏧 <b>Withdrawal Requirements Not Met</b>\n\n"
            "You still need:\n{missing}\n\n"
            "Keep earning and try again once unlocked!"
        ),
        "wd_choose_method": (
            "🏧 <b>WITHDRAW TOKENS</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "Available: <b>{balance:,} tk</b> (≈ ₹{bal_inr})\n"
            "Limits: <b>{min_bal:,} – {max_bal:,} tk</b>  •  Time: <b>{proc_time}</b>\n"
            "{fee_line}\n"
            "Select your payout method:"
        ),
        "wd_ask_amount": "💰 Enter <b>tokens to withdraw</b> (<b>{min_bal:,}</b> to <b>{limit_bal:,}</b>):",
        "wd_bad_amount": "⚠️ Enter a number between <b>{min_bal:,}</b> and <b>{limit_bal:,}</b>.",
        "wd_ask_details_UPI": "📲 Enter your <b>UPI ID</b> (e.g., name@okaxis / 98xxxxxxxx@ybl):",
        "wd_ask_details_Paytm": "📲 Enter your <b>10-digit Paytm number</b>:",
        "wd_ask_details_Bank": "🏦 Enter your bank details in one line:\n<code>Account No | IFSC | Account Holder Name</code>",
        "wd_summary": (
            "🧾 <b>Confirm Withdrawal Request</b>\n\n"
            "• Tokens Locked: <b>{amount:,}</b>\n"
            "• Fee: <b>{fee:,}</b>\n"
            "• Net Payout: <b>{net:,} tokens (≈ ₹{rupees})</b>\n"
            "• Method: <b>{method}</b>\n"
            "• Details: <code>{details}</code>\n"
            "• Processing Time: <b>{proc_time}</b>\n\n"
            "Tap <b>✅ Confirm</b> to submit your request."
        ),
        "wd_created": (
            "✅ <b>Withdrawal Request Submitted!</b>\n\n"
            "Request ID: <b>{code}</b>\n"
            "Amount: <b>{amount:,} tokens (≈ ₹{rupees})</b>\n"
            "Status: <b>Pending</b>\n"
            "Processing Time: <b>{proc_time}</b>\n\n"
            "You can cancel while Pending from My Wallet → Withdraw History."
        ),
        "wd_cancelled": "❌ Withdrawal cancelled.",
        "wd_paid_notif": "✅ <b>Withdrawal Paid!</b>\nRequest: <b>{code}</b>\nAmount: <b>₹{rupees}</b> ({amount:,} tokens)\nRef: <code>{ref}</code>",
        "wd_rejected_notif": "❌ <b>Withdrawal Rejected</b>\nRequest: <b>{code}</b>\nReason: {reason}\n\n💰 <b>{amount:,} tokens</b> have been refunded to your wallet.",
        # Leaderboard
        "lb_header": "🏆 <b>Leaderboard — {title}</b>\n\n{lines}",
        "lb_empty": "🏆 No entries yet. Be the first on the leaderboard!",
        # How It Works & FAQ & Support
        "how_msg": (
            "ℹ️ <b>How to Earn — Easy Steps</b>\n\n"
            "1️⃣ Join required channel(s) & claim your <b>+{welcome} token</b> welcome bonus.\n"
            "2️⃣ Claim your <b>Daily Bonus</b> every 24h (build streaks up to +{streak_max} extra!).\n"
            "3️⃣ Complete <b>Tasks</b> (join partner channels, visit links, submit proofs).\n"
            "4️⃣ Invite friends using your referral link (<b>+{ref_reward} tokens</b> per valid friend after {hold}h stay).\n"
            "5️⃣ Spin the <b>Lucky Wheel</b> daily & redeem promo codes.\n"
            "6️⃣ Withdraw via UPI/Paytm/Bank once you reach <b>{min_wd:,} tokens</b> (≈ ₹{min_wd_inr}).\n\n"
            "💱 Rate: <b>{rate} tokens = ₹1</b>\n"
            "📣 Payment Proofs: {proofs}\n"
            "📜 Terms: {terms} | Privacy: {privacy}\n\n"
            "<i>Note: Rewards are sponsored by partner tasks and ads. Never guaranteed or unlimited — follow fair-use rules.</i>"
        ),
        "faq_msg": (
            "❓ <b>Frequently Asked Questions</b>\n\n"
            "<b>Q: How do tokens convert to ₹?</b>\n"
            "A: {rate} tokens = ₹1 (visible anytime in My Wallet).\n\n"
            "<b>Q: Why is my referral still Pending?</b>\n"
            "A: To prevent fake joins, friends must stay in the required channel for {hold} hours.\n\n"
            "<b>Q: How long do withdrawals take?</b>\n"
            "A: Usually {proc_time} after admin review.\n\n"
            "<b>Q: Why was my account flagged?</b>\n"
            "A: Using the same UPI/payout details across multiple accounts or rapid suspicious referrals triggers manual review.\n\n"
            "Need help? Support: {support}"
        ),
        "support_menu": "🆘 <b>Support Center</b>\n\nOfficial Support: <b>{support}</b>\nChoose an option below:",
        "support_ask": "🎫 Type your support message clearly below (or tap Cancel). You'll get a ticket ID!",
        "support_created": "✅ Ticket <b>{code}</b> created! Our admin team will reply right here in chat.",
        "support_reply_notif": "💬 <b>Support Reply ({code})</b>\n\n{reply}",
        # Settings
        "settings_msg": (
            "⚙️ <b>Settings</b>\n\n"
            "• Language: <b>{lang_label}</b>\n"
            "• Notifications: <b>{notif_label}</b>\n"
            "• Saved Payout: <b>{payout}</b>"
        ),
        "payout_saved": "✅ Payout saved: <b>{method}</b> — <code>{details}</code>",
        "payout_dup_warn": "\n⚠️ <i>Notice: This payout detail appears on another account and has been flagged for manual review.</i>",
    },
    "hi": {
        "btn_earn": "💰 टोकन कमाएं",
        "btn_daily": "🎁 डेली बोनस",
        "btn_refer": "👥 रेफर करें",
        "btn_wallet": "💼 मेरा वॉलेट",
        "btn_withdraw": "🏧 निकासी",
        "btn_leaderboard": "🏆 लीडरबोर्ड",
        "btn_how": "ℹ️ कैसे कमाएं",
        "btn_support": "🆘 सहायता",
        "btn_settings": "⚙️ सेटिंग्स",
        "btn_join_channel": "📢 चैनल जॉइन करें",
        "btn_verify": "✅ जॉइन कर लिया, वेरीफाई करें",
        "btn_back_menu": "🏠 मुख्य मेनू",
        "btn_cancel": "❌ रद्द करें",
        "btn_confirm": "✅ पुष्टि करें",
        "btn_share_ref": "📤 रेफरल लिंक शेयर करें",
        "btn_tasks": "📋 टास्क देखें",
        "btn_spin": "🎰 लकी स्पिन",
        "btn_promo": "🎟 प्रोमो कोड",
        "btn_history": "📜 लेन-देन इतिहास",
        "btn_wd_history": "🏧 निकासी इतिहास",
        "btn_faq": "❓ FAQ",
        "btn_contact_support": "🎫 सपोर्ट से संपर्क",
        "join_gate_msg": (
            "✨ <b>MONEY MONK</b>  •  <i>इनाम कमाएं</i>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "🔒 <b>अनलॉक करने के लिए एक छोटा स्टेप</b>\n"
            "वॉलेट चालू करने और वेलकम बोनस पाने के लिए नीचे चैनल जॉइन करें:\n\n"
            "{channels_list}\n\n"
            "<i>जॉइन करके नीचे</i> <b>✅ जॉइन कर लिया, वेरीफाई करें</b> <i>दबाएं।</i>"
        ),
        "join_gate_failed": "⚠️ अभी जॉइन नहीं हुआ! जॉइन कर Verify दबाएं।",
        "welcome_msg": (
            "💎 <b>MONEY MONK में स्वागत है, {first_name}!</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "खाली समय को असली रिवॉर्ड में बदलें:\n\n"
            "  1️⃣  रोज़ <b>डेली बोनस</b> और स्ट्रीक पाएं\n"
            "  2️⃣  आसान <b>पार्टनर टास्क</b> पूरे करें\n"
            "  3️⃣  <b>दोस्तों को जोड़ें</b> और बड़ा बोनस पाएं\n\n"
            "{bonus_line}\n\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "<i>शुरू करने के लिए नीचे विकल्प चुनें</i> 👇"
        ),
        "bonus_credited_line": "🎁 <b>+{welcome_bonus} टोकन</b> वेलकम बोनस जुड़ गया!",
        "bonus_already_line": "✅ <b>वेरीफाइड!</b> आपका वॉलेट चालू है।",
        "maintenance_msg": "🛠 <b>बॉट अपडेट हो रहा है</b>\nथोड़ी देर में वापस आएं!",
        "banned_msg": "🚫 <b>अकाउंट सस्पेंड</b>\nकारण: {reason}\n\nअपील: /support",
        "rate_limit": "⏳ थोड़ा धीरे टैप करें।",
        "earn_menu": (
            "💰 <b>टोकन कमाएं</b>\n\n"
            "• 🎁 <b>डेली बोनस:</b> हर 24 घंटे में क्लेम + स्ट्रीक बोनस\n"
            "• 📋 <b>टास्क:</b> पार्टनर चैनल, लिंक विज़िट और प्रूफ टास्क\n"
            "• 🎰 <b>लकी स्पिन:</b> आज {spin_left}/{spin_limit} चांस बाकी\n"
            "• 🎟 <b>प्रोमो कोड:</b> खास बोनस कोड रिडीम करें\n"
            "• 👥 <b>रेफर करें:</b> हर वैलिड दोस्त पर +{ref_reward} टोकन!"
        ),
        "daily_claimed": (
            "🎁 <b>डेली बोनस मिल गया!</b>\n\n"
            "• बेस रिवॉर्ड: +{base} टोकन\n"
            "• स्ट्रीक बोनस (दिन {streak}): +{streak_extra} टोकन\n"
            "• रैंक मल्टीप्लायर: ×{mult}\n"
            "━━━━━━━━━━━━━━\n"
            "✅ <b>कुल जोड़ा गया: +{total} टोकन</b>\n\n"
            "स्ट्रीक बनाए रखने के लिए 24 घंटे बाद फिर आएं! 🔥"
        ),
        "daily_cooldown": "⏳ आपने आज का बोनस पहले ही ले लिया है!\nअगला क्लेम: <b>{h} घंटे {m} मिनट</b> बाद।",
        "spin_result": (
            "🎰 <b>लकी स्पिन रिज़ल्ट!</b>\n\n"
            "🎉 आपने <b>+{reward} टोकन</b> जीते!\n"
            "आज बाकी चांस: <b>{left}/{limit}</b>"
        ),
        "spin_limit": "🎰 आज के सभी <b>{limit}</b> स्पिन पूरे हो चुके हैं। कल फिर खेलें! 🌙",
        "promo_ask": "🎟 अपना <b>प्रोमो कोड</b> लिखकर भेजें (या रद्द करें):",
        "promo_ok": "✅ प्रोमो <b>{code}</b> लागू! <b>+{reward} टोकन</b> वॉलेट में जुड़ गए।",
        "promo_err_invalid": "❌ अमान्य या बंद प्रोमो कोड।",
        "promo_err_expired": "⌛ इस प्रोमो कोड की समय-सीमा समाप्त हो गई है।",
        "promo_err_limit_full": "😔 इस प्रोमो कोड की अधिकतम सीमा पूरी हो चुकी है।",
        "promo_err_already_used": "⚠️ आप यह प्रोमो कोड पहले ही इस्तेमाल कर चुके हैं।",
        "wallet_msg": (
            "💼 <b>मेरा वॉलेट</b>\n\n"
            "🏅 रैंक: <b>{rank}</b> (×{mult} बोनस मल्टीप्लायर)\n"
            "🔥 डेली स्ट्रीक: <b>{streak} दिन</b> (बेस्ट: {best})\n\n"
            "💰 उपलब्ध बैलेंस: <b>{balance:,} टोकन</b> (≈ ₹{bal_inr})\n"
            "⏳ पेंडिंग निकासी: <b>{pending:,} टोकन</b>\n"
            "📈 कुल कमाई: <b>{earned:,} टोकन</b>\n"
            "🏦 कुल निकासी: <b>{withdrawn:,} टोकन</b>\n"
            "👥 वैलिड रेफरल: <b>{valid_refs}</b> (पेंडिंग: {pending_refs})\n\n"
            "💱 रेट: <b>{rate} टोकन = ₹1</b>\n"
            "🏧 न्यूनतम निकासी: <b>{min_wd:,} टोकन</b> (≈ ₹{min_wd_inr})"
        ),
        "history_empty": "📜 अभी कोई लेन-देन नहीं है। टास्क पूरे करें या डेली बोनस क्लेम करें!",
        "history_hdr": "📜 <b>लेन-देन इतिहास</b> (पेज {page}/{pages})\n\n{lines}",
        "refer_msg": (
            "👥 <b>रेफर करें और कमाएं</b>\n\n"
            "अपना यूनिक लिंक दोस्तों को शेयर करें:\n"
            "<code>{ref_link}</code>\n\n"
            "• हर वैलिड दोस्त पर: <b>+{ref_reward} टोकन</b>\n"
            "• नियम: दोस्त को चैनल जॉइन कर {hold_hours} घंटे रुकना ज़रूरी है\n"
            "{comm_line}\n"
            "🏆 माइलस्टोन: 10 रेफरल = +{m10} | 50 रेफरल = +{m50}\n\n"
            "📊 <b>आपके आँकड़े</b>\n"
            "• कुल इनवाइट: <b>{total}</b>\n"
            "• वैलिड (क्रेडिटेड): <b>{valid}</b>\n"
            "• पेंडिंग ({hold_hours}h चेक): <b>{pending}</b>\n"
            "• रिजेक्टेड: <b>{rejected}</b>"
        ),
        "ref_joined_notif": "🎉 <b>{name}</b> आपके लिंक से जुड़कर वेरीफाई हुए! <b>+{reward} टोकन</b> मिले!",
        "ref_milestone_notif": "🏆 <b>माइलस्टोन बोनस!</b> {count} वैलिड रेफरल पर <b>+{bonus} टोकन</b> मिले!",
        "tasks_empty": "📋 अभी कोई नया टास्क उपलब्ध नहीं है। जल्द वापस आएं!",
        "tasks_hdr": "📋 <b>उपलब्ध टास्क</b>\n\nटोकन कमाने के लिए नीचे टास्क पूरे करें।",
        "task_detail": (
            "{sponsor_tag}<b>{title}</b>\n"
            "{desc}\n\n"
            "प्रकार: <b>{ttype}</b>\n"
            "इनाम: <b>+{reward} टोकन</b>\n"
            "बाकी स्लॉट्स: <b>{slots}</b>\n\n"
            "पहले <b>▶️ Start Task</b> दबाएं, फिर <b>✅ वेरीफाई</b> करें।"
        ),
        "task_done": "✅ टास्क वेरीफाई हुआ! <b>{title}</b> के लिए <b>+{reward} टोकन</b> मिले।",
        "task_not_joined": "⚠️ पहले {channel} जॉइन करें!",
        "task_wait": "⏳ {sec}s रुकें, फिर Verify दबाएं।",
        "task_proof_ask": "📸 <b>{title}</b> के प्रूफ के लिए <b>स्क्रीनशॉट फोटो</b> भेजें:",
        "task_proof_submitted": "📨 <b>{title}</b> का प्रूफ सबमिट हो गया! एडमिन जल्द चेक करेंगे।",
        "task_proof_approved": "🎉 <b>{title}</b> का प्रूफ मंजूर हुआ! <b>+{reward} टोकन</b> क्रेडिट हुए।",
        "task_proof_rejected": "❌ <b>{title}</b> का प्रूफ अस्वीकार किया गया।\nकारण: {reason}",
        "task_already": "✅ आप यह टास्क पहले ही पूरा कर चुके हैं (या स्लॉट्स भर गए)।",
        "wd_ineligible": (
            "🏧 <b>निकासी की शर्तें पूरी नहीं हुईं</b>\n\n"
            "आपको अभी चाहिए:\n{missing}\n\n"
            "शर्तें पूरी होने के बाद दोबारा प्रयास करें!"
        ),
        "wd_choose_method": (
            "🏧 <b>टोकन निकासी</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "उपलब्ध: <b>{balance:,} tk</b> (≈ ₹{bal_inr})\n"
            "सीमा: <b>{min_bal:,} – {max_bal:,} tk</b>  •  समय: <b>{proc_time}</b>\n"
            "{fee_line}\n"
            "पेआउट मेथड चुनें:"
        ),
        "wd_ask_amount": "💰 निकालने की <b>टोकन संख्या</b> लिखें (<b>{min_bal:,}</b> से <b>{limit_bal:,}</b>):",
        "wd_bad_amount": "⚠️ कृपया <b>{min_bal:,}</b> से <b>{limit_bal:,}</b> के बीच लिखें।",
        "wd_ask_details_UPI": "📲 अपनी <b>UPI ID</b> लिखें (जैसे: name@okaxis):",
        "wd_ask_details_Paytm": "📲 अपना <b>10 अंकों का Paytm नंबर</b> लिखें:",
        "wd_ask_details_Bank": "🏦 बैंक विवरण एक लाइन में लिखें:\n<code>Account No | IFSC | Account Holder Name</code>",
        "wd_summary": (
            "🧾 <b>निकासी की पुष्टि करें</b>\n\n"
            "• लॉक टोकन: <b>{amount:,}</b>\n"
            "• फीस: <b>{fee:,}</b>\n"
            "• कुल पेआउट: <b>{net:,} टोकन (≈ ₹{rupees})</b>\n"
            "• माध्यम: <b>{method}</b>\n"
            "• विवरण: <code>{details}</code>\n"
            "• समय: <b>{proc_time}</b>\n\n"
            "सबमिट करने के लिए <b>✅ पुष्टि करें</b> दबाएं।"
        ),
        "wd_created": (
            "✅ <b>निकासी रिक्वेस्ट सबमिट!</b>\n\n"
            "रिक्वेस्ट ID: <b>{code}</b>\n"
            "राशि: <b>{amount:,} टोकन (≈ ₹{rupees})</b>\n"
            "स्थिति: <b>Pending</b>\n"
            "प्रोसेसिंग समय: <b>{proc_time}</b>"
        ),
        "wd_cancelled": "❌ निकासी रद्द की गई।",
        "wd_paid_notif": "✅ <b>पेमेंट पूरा हुआ!</b>\nरिक्वेस्ट: <b>{code}</b>\nराशि: <b>₹{rupees}</b> ({amount:,} टोकन)\nRef: <code>{ref}</code>",
        "wd_rejected_notif": "❌ <b>निकासी अस्वीकार हुई</b>\nरिक्वेस्ट: <b>{code}</b>\nकारण: {reason}\n\n💰 <b>{amount:,} टोकन</b> वॉलेट में वापस जोड़ दिए गए हैं।",
        "lb_header": "🏆 <b>लीडरबोर्ड — {title}</b>\n\n{lines}",
        "lb_empty": "🏆 अभी कोई डेटा नहीं है। पहले विजेता बनें!",
        "how_msg": (
            "ℹ️ <b>कमाई करने के आसान स्टेप्स</b>\n\n"
            "1️⃣ ज़रूरी चैनल जॉइन करें और <b>+{welcome} टोकन</b> पाएं।\n"
            "2️⃣ हर 24 घंटे में <b>डेली बोनस</b> लें (स्ट्रीक बोनस +{streak_max} तक!)।\n"
            "3️⃣ <b>टास्क</b> पूरे करें (पार्टनर चैनल, लिंक विज़िट, प्रूफ)।\n"
            "4️⃣ दोस्तों को रेफर करें (<b>+{ref_reward} टोकन</b> प्रति वैलिड दोस्त, {hold}h रहने पर)।\n"
            "5️⃣ रोज़ <b>लकी स्पिन</b> खेलें और प्रोमो कोड लगाएं।\n"
            "6️⃣ <b>{min_wd:,} टोकन</b> (≈ ₹{min_wd_inr}) होने पर UPI/Paytm/Bank में निकालें।\n\n"
            "💱 रेट: <b>{rate} टोकन = ₹1</b>\n"
            "📣 पेमेंट प्रूफ: {proofs}\n"
            "📜 नियम: {terms} | प्राइवेसी: {privacy}"
        ),
        "faq_msg": (
            "❓ <b>अक्सर पूछे जाने वाले सवाल (FAQ)</b>\n\n"
            "<b>प्र: टोकन रुपये में कैसे बदलते हैं?</b>\n"
            "उ: {rate} टोकन = ₹1।\n\n"
            "<b>प्र: रेफरल Pending क्यों दिख रहा है?</b>\n"
            "उ: दोस्त को चैनल में {hold} घंटे रुकना ज़रूरी है।\n\n"
            "<b>प्र: निकासी में कितना समय लगता है?</b>\n"
            "उ: आमतौर पर {proc_time}।\n\n"
            "सहायता संपर्क: {support}"
        ),
        "support_menu": "🆘 <b>सहायता केंद्र</b>\n\nऑफिशियल सपोर्ट: <b>{support}</b>\nनीचे विकल्प चुनें:",
        "support_ask": "🎫 अपनी समस्या विस्तार से लिखकर भेजें (आपको टिकट ID मिलेगी):",
        "support_created": "✅ टिकट <b>{code}</b> बन गया! हमारी टीम यहीं चैट में जवाब देगी।",
        "support_reply_notif": "💬 <b>सपोर्ट जवाब ({code})</b>\n\n{reply}",
        "settings_msg": (
            "⚙️ <b>सेटिंग्स</b>\n\n"
            "• भाषा: <b>{lang_label}</b>\n"
            "• नोटिफिकेशन: <b>{notif_label}</b>\n"
            "• सेव्ड पेआउट: <b>{payout}</b>"
        ),
        "payout_saved": "✅ पेआउट सेव हो गया: <b>{method}</b> — <code>{details}</code>",
        "payout_dup_warn": "\n⚠️ <i>सूचना: यह पेआउट विवरण दूसरे अकाउंट से मेल खाता है, इसलिए मैन्युअल रिव्यू के लिए फ्लैग किया गया है।</i>",
    },
}


def tr(lang: str, key: str, **kwargs) -> str:
    bucket = STRINGS.get(lang, STRINGS["en"])
    template = bucket.get(key, STRINGS["en"].get(key, key))
    if kwargs:
        try:
            return template.format(**kwargs)
        except (KeyError, ValueError):
            return template
    return template


def tr_db(db, lang: str, key: str, **kwargs) -> str:
    """Checks SQLite custom_messages override first (set via Web Dashboard), then falls back to i18n."""
    custom = db.get_custom_message(lang, key) if db is not None else None
    template = custom if custom else STRINGS.get(lang, STRINGS["en"]).get(key, STRINGS["en"].get(key, key))
    if kwargs:
        try:
            return template.format(**kwargs)
        except (KeyError, ValueError):
            return template
    return template


def all_button_texts(key: str) -> set[str]:
    return {STRINGS[lg][key] for lg in STRINGS if key in STRINGS[lg]}
