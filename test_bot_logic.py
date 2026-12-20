"""
Comprehensive Automated Logic & Anti-Fraud Test Suite for Priyanka Grow Bot.
Tests DB schema, welcome bonus idempotency, daily streak, lucky spin limits,
promo codes, 24h referral validation + milestones, task completion + commission,
withdrawal eligibility + atomic lock/refund/paid + duplicate payout flag,
support tickets, admin logs, backups, and CSV exports.
"""
from __future__ import annotations

import tempfile
from datetime import timedelta
from pathlib import Path

from db import Database, utc_iso, utc_now


def run_all_tests() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        db = Database(Path(tmp) / "test.db")
        try:
            # 1. Required channel seeded
            chs = db.list_required_channels()
            assert len(chs) == 1 and chs[0]["channel_username"] == "@priyankagrow", f"Bad channels: {chs}"

            # 2. User creation + self-referral block
            u1, is_new = db.upsert_user(1001, "alice", "Alice", referrer_tg_id=1001)
            assert is_new and u1["referrer_id"] is None, "Self-referral must be blocked"

            # 3. Verify & welcome bonus idempotency
            c1, b1 = db.mark_verified_and_grant_welcome(1001)
            c2, b2 = db.mark_verified_and_grant_welcome(1001)
            assert c1 is True and b1 == 50, "First welcome bonus should credit 50"
            assert c2 is False and b2 == 0, "Welcome bonus must not credit twice"

            # 4. Daily bonus + cooldown + streak increment + reset
            ok, d1 = db.claim_daily_bonus(1001)
            assert ok and d1["streak"] == 1 and d1["total"] == 10
            ok2, d2 = db.claim_daily_bonus(1001)
            assert not ok2 and d2["error"] == "cooldown"
            # Simulate 26h ago -> streak becomes 2 (+5)
            with db._lock:
                db._conn.execute("UPDATE users SET last_daily_at=? WHERE telegram_id=1001", (utc_iso(utc_now() - timedelta(hours=26)),))
            ok3, d3 = db.claim_daily_bonus(1001)
            assert ok3 and d3["streak"] == 2 and d3["streak_extra"] == 5 and d3["total"] == 15
            # Simulate 60h ago -> streak resets to 1
            with db._lock:
                db._conn.execute("UPDATE users SET last_daily_at=? WHERE telegram_id=1001", (utc_iso(utc_now() - timedelta(hours=60)),))
            ok4, d4 = db.claim_daily_bonus(1001)
            assert ok4 and d4["streak"] == 1 and d4["streak_extra"] == 0

            # 5. Lucky spin daily limit (3 plays/day)
            for i in range(3):
                ok, sp = db.play_spin(1001)
                assert ok and sp["used"] == i + 1
            ok, sp4 = db.play_spin(1001)
            assert not ok and sp4["error"] == "limit_reached"

            # 6. Promo code create / redeem / duplicate block
            ok, code = db.create_promo("GROW50", 50, 2, None, admin_id=999)
            assert ok and code == "GROW50"
            ok, p1 = db.redeem_promo(1001, "grow50")
            assert ok and p1["reward"] == 50
            ok, p2 = db.redeem_promo(1001, "GROW50")
            assert not ok and p2["error"] == "already_used"

            # 7. Referral 24h stay validation + leave rejection + task commission
            u2, _ = db.upsert_user(1002, "bob", "Bob", referrer_tg_id=1001)
            u3, _ = db.upsert_user(1003, "carol", "Carol", referrer_tg_id=1001)
            u4, _ = db.upsert_user(1004, "dave", "Dave", referrer_tg_id=1001)
            u5, _ = db.upsert_user(1005, "eve", "Eve", referrer_tg_id=1001)
            for uid in (1002, 1003, 1004, 1005):
                db.mark_verified_and_grant_welcome(uid)

            # Should NOT be due yet
            assert len(db.get_pending_referrals_due()) == 0
            # Backdate verified_at by 25h
            with db._lock:
                db._conn.execute("UPDATE referrals SET verified_at=?", (utc_iso(utc_now() - timedelta(hours=25)),))
            due = db.get_pending_referrals_due()
            assert len(due) == 4

            alice_before = db.get_user(1001)["balance"]
            # Bob, Carol, Dave stay -> valid (+300); Eve leaves -> rejected (+0)
            for row in due:
                if row["referee_tg_id"] == 1005:
                    res = db.finalize_referral(row["ref_row_id"], still_member=False)
                    assert res["status"] == "rejected"
                else:
                    res = db.finalize_referral(row["ref_row_id"], still_member=True)
                    assert res["status"] == "valid" and res["reward"] == 100
                    # Idempotency check
                    assert db.finalize_referral(row["ref_row_id"], still_member=True) is None
            assert db.get_user(1001)["balance"] == alice_before + 300

            # 8. Tasks + idempotent completion + 5% referrer commission
            tid = db.create_task("Join Sponsor", "Demo", "join", 100, "https://t.me/priyankagrow", "@priyankagrow", 10, 1, admin_id=999)
            alice_b4_comm = db.get_user(1001)["balance"]
            ok, t_res = db.complete_task(tid, u2["id"])
            assert ok and t_res["reward"] == 100 and t_res["commission"]["amount"] == 5
            assert db.get_user(1001)["balance"] == alice_b4_comm + 5
            ok2, t_err = db.complete_task(tid, u2["id"])
            assert not ok2 and t_err["error"] == "already_completed"

            # 9. Proof task flow
            ptid = db.create_task("Screenshot Task", "Send proof", "proof", 60, "https://example.com", "", 5, 0, admin_id=999)
            assert db.submit_task_proof(ptid, u2["id"], "file_abc123", "Done!")
            assert len(db.list_pending_proofs()) == 1
            ok, pr = db.complete_task(ptid, u2["id"], reviewed_by=999)
            assert ok and pr["reward"] == 60
            assert len(db.list_pending_proofs()) == 0

            # 10. Withdrawal eligibility checks (age, balance, channel re-check)
            elig_early = db.check_withdrawal_eligibility(1001, is_channel_member=False)
            assert not elig_early["eligible"]
            assert any("Rejoin" in m for m in elig_early["missing_en"])
            assert any("Account age" in m for m in elig_early["missing_en"])

            # Make Alice eligible: balance +12000, age 5 days
            db.admin_adjust_balance(1001, 12000, "Test seed", admin_id=999)
            with db._lock:
                db._conn.execute("UPDATE users SET joined_at=? WHERE telegram_id=1001", (utc_iso(utc_now() - timedelta(days=5)),))

            # User saves UPI; Bob saves SAME UPI -> anti-fraud duplicate flag!
            ok, dup1, _ = db.save_payout(1001, "UPI", "alice@okaxis")
            assert ok and not dup1
            ok, dup2, cnt2 = db.save_payout(1002, "UPI", "ALICE@okaxis")
            assert ok and dup2 and cnt2 == 1
            assert db.get_user(1002)["status"] == "flagged"

            # Create withdrawal -> cancel -> refund verified
            bal_before = db.get_user(1001)["balance"]
            ok, wd1 = db.create_withdrawal(1001, 10000, "UPI", "alice@okaxis", is_channel_member=True)
            assert ok and wd1["code"] == "WD-000001" and wd1["flagged"] == 1  # duplicate UPI shared with Bob
            assert db.get_user(1001)["balance"] == bal_before - 10000
            assert db.get_user(1001)["pending_balance"] == 10000

            ok, _ = db.update_withdrawal_status(wd1["id"], "cancelled", by_user_tg_id=1001)
            assert ok
            assert db.get_user(1001)["balance"] == bal_before
            assert db.get_user(1001)["pending_balance"] == 0

            # Second withdrawal -> processing -> paid
            ok, wd2 = db.create_withdrawal(1001, 10000, "UPI", "alice@okaxis", is_channel_member=True)
            assert ok and wd2["code"] == "WD-000002"
            ok, _ = db.update_withdrawal_status(wd2["id"], "processing", admin_id=999)
            assert ok
            ok, paid = db.update_withdrawal_status(wd2["id"], "paid", admin_id=999, txn_ref="UTR998877")
            assert ok and paid["status"] == "paid" and db.get_user(1001)["total_withdrawn"] == 10000

            # Third withdrawal rejected -> refunded
            db.admin_adjust_balance(1001, 10000, "Topup", admin_id=999)
            ok, wd3 = db.create_withdrawal(1001, 10000, "UPI", "alice@okaxis", is_channel_member=True)
            assert ok
            bal_after_lock = db.get_user(1001)["balance"]
            ok, rej = db.update_withdrawal_status(wd3["id"], "rejected", admin_id=999, reason="Name mismatch")
            assert ok and rej["status"] == "rejected"
            assert db.get_user(1001)["balance"] == bal_after_lock + 10000

            # 11. Support ticket & reply
            tk = db.create_ticket(1001, "When will my payout arrive?")
            assert tk and tk["code"] == "SUP-000001"
            replied = db.reply_ticket(tk["id"], "It has been paid!", admin_id=999)
            assert replied and replied["status"] == "answered"

            # 12. Leaderboards, stats, CSV exports, backup
            assert len(db.leaderboard_earners(weekly=True)) >= 2
            assert len(db.leaderboard_referrers(weekly=True)) == 1
            st = db.get_stats()
            assert st["total_users"] == 5 and st["wd_paid"] == 10000 and st["flagged_users"] == 1

            u_csv = db.export_users_csv()
            w_csv = db.export_withdrawals_csv()
            assert u_csv.exists() and u_csv.stat().st_size > 100
            assert w_csv.exists() and w_csv.stat().st_size > 100
            bkp = db.backup_database()
            assert bkp.exists() and bkp.stat().st_size > 1024

            print("ALL 12 TEST SUITES PASSED ✅")
        finally:
            db.close()


if __name__ == "__main__":
    run_all_tests()
