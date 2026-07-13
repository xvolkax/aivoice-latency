"""
demo_guard.py — abuse / cost protection for the PUBLIC Vaniz Live-Demo number.

Enforced at the /answer webhook (BEFORE the AI pipeline starts), so blocked
calls cost nothing. Designed to be quiet for genuine testers (reviewers,
investors, prospects) while stopping spam, robocalls and cost abuse.

Limits (per caller number, per IST day) — all env-configurable:
  • DEMO_MAX_COMPLETED   completed demo calls/day        (default 3)
  • DEMO_MAX_ATTEMPTS    connected attempts/day          (default 5)
  • DEMO_COOLDOWN_MIN    wait after a completed call      (default 5 min)
  • rapid-repeat guard   >=2 attempts within 2 minutes -> "please wait"
  • WHITELIST_NUMBERS    comma-separated, bypass everything
Duration + no-speech limits are applied inside the pipeline (see main.py).

State: demo_calls.json (per-number attempts / completed / blocked + timestamps).
Everything degrades gracefully — on any error we ALLOW the call (never block a
genuine user because of a storage glitch).
"""

import json
import os
import time
from datetime import datetime, timezone, timedelta

from loguru import logger

_PATH = os.path.join(os.path.dirname(__file__), "demo_calls.json")
LIMIT_MSG = ("Thank you for trying Vaniz. The daily demo limit for this number "
             "has been reached. Please contact us for a personalized demonstration.")
WAIT_MSG = "Please wait a few minutes before trying another demo call."
BUSY_MSG = ("Our live demo is receiving a lot of calls right now. "
            "Please try again in a few minutes.")
CAPACITY_MSG = ("Our live demo has reached its capacity for today. "
                "Please contact us for a personalized demonstration.")
BLOCK_MSG = "This number is not able to access the Vaniz demo. Please contact us for a demonstration."


def _cfg():
    return {
        "enabled": (os.getenv("DEMO_GUARD_ENABLED", "true").strip().lower() == "true"),
        "number": (os.getenv("DEMO_NUMBER") or os.getenv("VOBIZ_PHONE_NUMBER") or "").strip(),
        "max_completed": int(os.getenv("DEMO_MAX_COMPLETED", "3")),
        "max_attempts": int(os.getenv("DEMO_MAX_ATTEMPTS", "5")),
        "cooldown_min": float(os.getenv("DEMO_COOLDOWN_MIN", "5")),
        "rapid_window": float(os.getenv("DEMO_RAPID_WINDOW_SEC", "120")),
        "cost_per_min": float(os.getenv("DEMO_COST_PER_MIN_INR", "3.0")),
        "max_duration": float(os.getenv("DEMO_MAX_DURATION", "300")),
        # Account-wide protections (industry best-practice: per-number limits are
        # not enough — a distributed attack uses many numbers, so cap TOTAL
        # volume + concurrent load too, like Twilio/telephony fraud guides).
        "global_daily_max": int(os.getenv("DEMO_GLOBAL_DAILY_MAX", "100")),
        "max_concurrent": int(os.getenv("DEMO_MAX_CONCURRENT", "5")),
        "whitelist": [w.strip() for w in (os.getenv("WHITELIST_NUMBERS", "").split(",")) if w.strip()],
        "blocklist": [b.strip() for b in (os.getenv("DEMO_BLOCKLIST", "").split(",")) if b.strip()],
    }


# In-memory concurrency tracker (voice_server + pipeline share one process).
# Auto-resets on restart; stale entries are purged so a dropped call can't wedge it.
_active = {}   # normalised phone -> monotonic-ish start timestamp


def _norm(p: str) -> str:
    """Last 10 digits — robust to +91 / spaces / leading zeros."""
    digits = "".join(ch for ch in (p or "") if ch.isdigit())
    return digits[-10:] if len(digits) >= 10 else digits


def enabled() -> bool:
    return _cfg()["enabled"]


def should_guard(to_number: str) -> bool:
    """Guard only inbound calls to the demo line. If DEMO_NUMBER is set and the
    call is to a different number, skip (that's a real client line, not the demo)."""
    c = _cfg()
    if not c["enabled"]:
        return False
    num = c["number"]
    if num and to_number and _norm(to_number) != _norm(num):
        return False
    return True


def is_whitelisted(phone: str) -> bool:
    p = _norm(phone)
    return bool(p) and any(_norm(w) == p for w in _cfg()["whitelist"])


def is_blocklisted(phone: str) -> bool:
    p = _norm(phone)
    return bool(p) and any(_norm(b) == p for b in _cfg()["blocklist"])


def _purge_active():
    """Drop concurrency slots older than one max-call-duration (dropped calls)."""
    c = _cfg()
    ttl = c["max_duration"] + 90
    now = time.time()
    for k in [k for k, ts in _active.items() if now - ts > ttl]:
        _active.pop(k, None)


def _global_attempts_today(d) -> int:
    today = _today()
    return sum(len([a for a in rec.get("attempts", []) if a.get("day") == today])
               for rec in d.get("numbers", {}).values())


def _load():
    if not os.path.exists(_PATH):
        return {"numbers": {}}
    try:
        with open(_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"numbers": {}}


def _save(d):
    try:
        with open(_PATH, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.warning(f"demo_guard: save failed: {e}")


def _today() -> str:
    return datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime("%Y-%m-%d")


def check_and_record_attempt(phone: str):
    """Called at /answer for inbound demo calls.
    Returns (allowed: bool, reason: str, message: str).
    Records an 'attempt' only when allowed; logs blocked calls separately."""
    try:
        c = _cfg()
        if is_whitelisted(phone):
            return True, "whitelist", ""
        if is_blocklisted(phone):
            logger.info(f"📵 demo blocklisted {_norm(phone)}")
            return False, "blocklist", BLOCK_MSG
        key = _norm(phone) or "unknown"
        now = time.time()
        today = _today()
        d = _load()
        rec = d["numbers"].setdefault(key, {"attempts": [], "completed": [], "blocked": []})

        att_today = [a for a in rec["attempts"] if a.get("day") == today]
        comp_today = [x for x in rec["completed"] if x.get("day") == today]
        last_comp = max([x["ts"] for x in rec["completed"]], default=0)
        recent = [a for a in rec["attempts"] if now - a.get("ts", 0) < c["rapid_window"]]

        _purge_active()

        reason, msg = None, ""
        # 1) Account-wide daily volume cap (stops distributed / viral abuse).
        if _global_attempts_today(d) >= c["global_daily_max"]:
            reason, msg = "global_capacity", CAPACITY_MSG
        # 2) Concurrency cap (bounds peak simultaneous AI cost).
        elif len(_active) >= c["max_concurrent"] and key not in _active:
            reason, msg = "concurrency", BUSY_MSG
        # 3) Per-number daily limits.
        elif len(comp_today) >= c["max_completed"] or len(att_today) >= c["max_attempts"]:
            reason, msg = "daily_limit", LIMIT_MSG
        # 4) Cooldown after a completed call.
        elif last_comp and (now - last_comp) < c["cooldown_min"] * 60:
            reason, msg = "cooldown", WAIT_MSG
        # 5) Rapid-repeat velocity check (1 retry allowed, 3rd rapid call blocked).
        elif len(recent) >= 2:
            reason, msg = "rapid_repeat", WAIT_MSG

        if reason:
            rec["blocked"].append({"ts": now, "day": today, "reason": reason})
            _save(d)
            logger.info(f"📵 demo blocked {key}: {reason}")
            return False, reason, msg

        rec["attempts"].append({"ts": now, "day": today})
        _active[key] = now          # occupy a concurrency slot
        _save(d)
        return True, "allowed", ""
    except Exception as e:
        logger.warning(f"demo_guard: check failed ({e}) — allowing call")
        return True, "error_allow", ""


def record_completed(phone: str, duration_seconds: float):
    """Called from the pipeline when a demo call ends normally."""
    try:
        c = _cfg()
        key = _norm(phone) or "unknown"
        _active.pop(key, None)      # free the concurrency slot
        dur = max(0, int(duration_seconds or 0))
        cost = round((dur / 60.0) * c["cost_per_min"], 2)
        d = _load()
        rec = d["numbers"].setdefault(key, {"attempts": [], "completed": [], "blocked": []})
        rec["completed"].append({"ts": time.time(), "day": _today(), "duration": dur, "cost": cost})
        _save(d)
        logger.info(f"📊 demo completed {key}: {dur}s ~₹{cost}")
    except Exception as e:
        logger.warning(f"demo_guard: record_completed failed: {e}")


def stats() -> dict:
    """Simple analytics for the demo line."""
    d = _load()
    today = _today()
    total = secs = blocked = callers = comp_today = 0
    cost = 0.0
    for rec in d.get("numbers", {}).values():
        comp = rec.get("completed", [])
        if comp or rec.get("attempts"):
            callers += 1
        total += len(comp)
        comp_today += len([x for x in comp if x.get("day") == today])
        secs += sum(x.get("duration", 0) for x in comp)
        cost += sum(x.get("cost", 0) for x in comp)
        blocked += len(rec.get("blocked", []))
    avg = int(secs / total) if total else 0
    _purge_active()
    return {
        "total_demo_calls": total,
        "unique_callers": callers,
        "avg_duration_sec": avg,
        "avg_duration": f"{avg // 60}m {avg % 60}s",
        "est_spend_inr": round(cost, 2),
        "blocked_calls": blocked,
        "active_now": len(_active),
        "calls_today": _global_attempts_today(d),
        "completed_today": comp_today,
    }
