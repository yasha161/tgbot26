"""
AI Intelligence Module for Money Monk Bot (@monymonkearn_bot).
Uses Gemini (google-genai SDK, gemini-2.5-flash) primary with OpenRouter fallback
and instant deterministic fallback so the bot stays fast & reliable.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any

import httpx

from config import GEMINI_API_KEY, LLM_BASE_URL, LLM_MODEL, OPENROUTER_API_KEY

logger = logging.getLogger("money_monk_ai")

_genai_client = None


def _get_genai_client():
    global _genai_client
    if _genai_client is not None:
        return _genai_client
    if not GEMINI_API_KEY:
        return None
    try:
        from google import genai
        _genai_client = genai.Client(api_key=GEMINI_API_KEY)
        return _genai_client
    except Exception as exc:
        logger.warning("Gemini client init failed: %s", exc)
        return None


def ai_status() -> dict[str, Any]:
    return {
        "gemini_configured": bool(GEMINI_API_KEY),
        "openrouter_configured": bool(OPENROUTER_API_KEY),
        "active_model": "gemini-2.5-flash" if GEMINI_API_KEY else (LLM_MODEL if OPENROUTER_API_KEY else "none"),
    }


def _extract_json(raw: str) -> dict[str, Any] | None:
    if not raw:
        return None
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE | re.DOTALL).strip()
    try:
        return json.loads(cleaned)
    except Exception:
        m = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                return None
    return None


def _call_gemini_sync(prompt: str, image_bytes: bytes | None = None, mime_type: str = "image/jpeg") -> str:
    client = _get_genai_client()
    if not client:
        return ""
    try:
        from google.genai import types
        contents: list[Any] = [prompt]
        if image_bytes:
            contents.append(types.Part.from_bytes(data=image_bytes, mime_type=mime_type))
        resp = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=contents,
        )
        return (resp.text or "").strip()
    except Exception as exc:
        logger.warning("Gemini call error: %s", exc)
        return ""


async def _call_openrouter(prompt: str) -> str:
    if not OPENROUTER_API_KEY:
        return ""
    try:
        async with httpx.AsyncClient(timeout=18.0) as client:
            resp = await client.post(
                f"{LLM_BASE_URL.rstrip('/')}/chat/completions",
                headers={
                    "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": LLM_MODEL,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.4,
                    "max_tokens": 500,
                },
            )
            if resp.status_code == 200:
                data = resp.json()
                return data["choices"][0]["message"]["content"].strip()
    except Exception as exc:
        logger.warning("OpenRouter fallback error: %s", exc)
    return ""


async def generate_text(prompt: str) -> str:
    text = await asyncio.to_thread(_call_gemini_sync, prompt)
    if text:
        return text
    return await _call_openrouter(prompt)


async def inspect_task_proof_image(
    image_bytes: bytes,
    task_title: str,
    task_desc: str,
    mime_type: str = "image/jpeg",
) -> dict[str, Any]:
    """Uses Gemini Vision to pre-check a user's screenshot proof for admin review."""
    prompt = (
        "You are an anti-fraud reviewer for a Telegram rewards bot.\n"
        f"Task title: {task_title}\n"
        f"Task instructions: {task_desc}\n\n"
        "Analyze the attached screenshot and reply ONLY in strict JSON:\n"
        '{"verdict": "LIKELY_VALID" | "SUSPICIOUS" | "UNCLEAR", "confidence": 0-100, "reason": "short 1-line explanation"}\n'
        "Look for: matching app/channel/action, blank/random/meme images, cropped or edited text."
    )
    raw = await asyncio.to_thread(_call_gemini_sync, prompt, image_bytes, mime_type)
    parsed = _extract_json(raw)
    if parsed and parsed.get("verdict") in ("LIKELY_VALID", "SUSPICIOUS", "UNCLEAR"):
        return {
            "verdict": parsed["verdict"],
            "confidence": int(parsed.get("confidence", 50)),
            "reason": str(parsed.get("reason", ""))[:200],
            "source": "gemini",
        }
    return {
        "verdict": "UNCLEAR",
        "confidence": 0,
        "reason": "AI unavailable — please verify manually.",
        "source": "fallback",
    }


def compute_local_risk(user: dict[str, Any], ref_stats: dict[str, int], dup_count: int = 0) -> dict[str, Any]:
    """Zero-latency deterministic fraud risk score (0-100)."""
    score = 0
    reasons: list[str] = []
    if user.get("status") == "banned":
        score += 90
        reasons.append("Account banned")
    if user.get("status") == "flagged":
        score += 45
        reasons.append(user.get("flag_reason") or "Manually/auto flagged")
    if dup_count > 0:
        score += 40
        reasons.append(f"Payout details shared with {dup_count} other account(s)")
    if ref_stats.get("rejected", 0) >= 3:
        score += 25
        reasons.append(f"{ref_stats['rejected']} rejected referrals")
    if ref_stats.get("pending", 0) >= 10:
        score += 20
        reasons.append(f"{ref_stats['pending']} pending referrals burst")
    score = min(100, score)
    level = "HIGH" if score >= 60 else ("MEDIUM" if score >= 30 else "LOW")
    return {
        "score": score,
        "level": level,
        "reasons": reasons or ["Clean activity profile"],
    }


async def analyze_user_risk_ai(
    user: dict[str, Any],
    ref_stats: dict[str, int],
    dup_count: int,
    recent_wds: list[dict[str, Any]],
) -> dict[str, Any]:
    base = compute_local_risk(user, ref_stats, dup_count)
    prompt = (
        "You are a concise fraud analyst for Money Monk Telegram rewards bot.\n"
        f"User: status={user.get('status')}, balance={user.get('balance')}, earned={user.get('total_earned')}, "
        f"withdrawn={user.get('total_withdrawn')}, streak={user.get('streak_count')}, "
        f"refs={ref_stats}, duplicate_payout_accounts={dup_count}, recent_withdrawals={len(recent_wds)}.\n"
        f"Rule score={base['score']}/100 ({', '.join(base['reasons'])}).\n"
        "Give a sharp 2-sentence recommendation (Approve / Hold for review / Ban) with reason. No markdown."
    )
    ai_note = await generate_text(prompt)
    base["summary"] = ai_note or f"Rule-based risk: {base['level']} ({base['score']}/100). " + "; ".join(base["reasons"])
    return base


async def generate_rank_coach_tip(user: dict[str, Any], rank_info: dict[str, Any], ref_stats: dict[str, int], lang: str = "en") -> str:
    """Fast personalized rank tip for user wallet."""
    lang_label = "Hindi (Devanagari, friendly & short)" if lang == "hi" else "English (friendly & crisp)"
    if rank_info["next_rank"]:
        fallback = (
            f"🎯 {rank_info['remaining']:,} और टोकन कमाएं और <b>{rank_info['next_rank']}</b> अनलॉक करें!"
            if lang == "hi"
            else f"🎯 Earn <b>{rank_info['remaining']:,}</b> more tokens to unlock <b>{rank_info['next_rank']}</b>!"
        )
    else:
        fallback = (
            "👑 आप <b>Platinum</b> रैंक पर हैं — ×1.10 बोनस चालू है!"
            if lang == "hi"
            else "👑 You reached <b>Platinum</b> — ×1.10 bonus multiplier active!"
        )

    prompt = (
        f"Write ONE super short motivating tip (max 20 words, no hashtags, plain text) in {lang_label} "
        f"for a Money Monk rewards bot user. Rank={rank_info['rank']}, Earned={user.get('total_earned')}, "
        f"NextRank={rank_info.get('next_rank')}, TokensLeft={rank_info.get('remaining')}, "
        f"Streak={user.get('streak_count')} days, ValidRefs={ref_stats.get('valid')}."
    )
    out = await generate_text(prompt)
    if out and len(out) <= 220:
        return out.replace("*", "").strip()
    return fallback


async def draft_bot_message(purpose: str, topic: str, lang: str = "en") -> str:
    """Drafts crisp Telegram HTML messages for Dashboard Welcome/Broadcast/Task copywriter."""
    lang_label = "Hindi (Devanagari + light Hinglish emojis)" if lang == "hi" else "English (modern, punchy, friendly)"
    prompt = (
        f"Write a short, attractive Telegram bot message using ONLY simple Telegram HTML tags (<b>, <i>, <code>) in {lang_label}.\n"
        f"Brand: Money Monk (@monymonkearn_bot)\n"
        f"Purpose: {purpose}\n"
        f"Topic / Notes: {topic}\n"
        "Rules: Keep under 90 words, clean scannable lines with subtle emojis, no markdown backticks or **bold**, never promise guaranteed/unlimited money."
    )
    out = await generate_text(prompt)
    return out or f"💎 <b>Money Monk</b>\n\n{topic}"
