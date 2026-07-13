"""
call_store.py — persists each call as a record and provides simple analytics
for the client dashboard. Records are stored as JSON lines in call_logs.json.

A record looks like:
{
  "id": "...",
  "started_at": "2026-06-28T01:24:00",
  "ended_at":   "2026-06-28T01:27:30",
  "duration_seconds": 210,
  "end_reason": "client disconnected",
  "caller_name": "Mayuresh Kumar",
  "caller_phone": "8789192262",
  "num_turns": 12,
  "est_cost_inr": 8.4,
  "transcript": [{"speaker": "Priya", "text": "..."}, ...]
}
"""

import json
import os
import re
import uuid
import wave
from datetime import datetime, date

_STORE_PATH = os.path.join(os.path.dirname(__file__), "call_logs.json")
_REC_DIR = os.path.join(os.path.dirname(__file__), "recordings")


def _write_wav(call_id: str, audio: bytes, sample_rate: int) -> str | None:
    """Save merged call audio (16-bit PCM mono) as a WAV. Returns the API path."""
    if not audio:
        return None
    os.makedirs(_REC_DIR, exist_ok=True)
    path = os.path.join(_REC_DIR, f"{call_id}.wav")
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)  # 16-bit
        w.setframerate(sample_rate or 16000)
        w.writeframes(audio)
    return f"/api/recordings/{call_id}.wav"

# Rough per-minute processing cost (₹) — keep in sync with your stack.
_COST_PER_MIN_INR = 3.0


def _extract_phone(user_texts: list[str]) -> str | None:
    """Find a 10-digit Indian mobile number in the caller's speech."""
    joined = " ".join(user_texts)
    # normalise: keep digits and spaces
    digits_only = re.sub(r"[^\d]", "", joined)
    m = re.search(r"[6-9]\d{9}", digits_only)
    return m.group(0) if m else None


def _extract_name(messages: list[dict]) -> str | None:
    """Best-effort caller name: look for 'mera naam ... hai' patterns."""
    for m in messages:
        if (m.get("role") if isinstance(m, dict) else None) != "user":
            continue
        text = m.get("content") if isinstance(m, dict) else None
        if not isinstance(text, str):
            continue
        match = re.search(r"(?:naam|name)\s+(?:hai\s+)?([A-Za-z\u0900-\u097F]+(?:\s+[A-Za-z\u0900-\u097F]+){0,2})", text, re.IGNORECASE)
        if match:
            return match.group(1).strip()
    return None


def build_transcript(messages: list[dict]) -> list[dict]:
    """Convert LLM context messages into a clean [{speaker, text}] transcript."""
    out = []
    for m in messages:
        role = m.get("role") if isinstance(m, dict) else getattr(m, "role", None)
        content = m.get("content") if isinstance(m, dict) else getattr(m, "content", None)
        if role not in ("user", "assistant") or not content:
            continue
        if isinstance(content, list):
            content = " ".join(p.get("text", "") for p in content if isinstance(p, dict)).strip()
        out.append({"speaker": "Priya" if role == "assistant" else "Caller", "text": content})
    return out


def save_call(messages: list[dict], started_at: datetime, ended_at: datetime, end_reason: str,
              audio: bytes | None = None, sample_rate: int = 16000, extracted: dict | None = None):
    """Build and persist a call record. `extracted` (from the LLM) wins over regex."""
    extracted = extracted or {}
    transcript = build_transcript(messages)
    user_texts = [t["text"] for t in transcript if t["speaker"] == "Caller"]
    duration = max(0, int((ended_at - started_at).total_seconds()))
    call_id = uuid.uuid4().hex[:12]

    recording = None
    try:
        recording = _write_wav(call_id, audio, sample_rate)
    except Exception:
        recording = None

    bmin = extracted.get("budget_min_inr")
    bmax = extracted.get("budget_max_inr")
    budget_mid = None
    if bmin or bmax:
        lo, hi = bmin or bmax, bmax or bmin
        budget_mid = (lo + hi) / 2

    phone = extracted.get("phone") or _extract_phone(user_texts)
    # A valid Indian mobile is exactly 10 digits and starts with 6-9. If the
    # captured number fails this, flag it so the agency knows to re-verify
    # (STT can drop digits in spoken Hindi number sequences).
    phone_digits = re.sub(r"\D", "", phone) if phone else ""
    phone_valid = bool(re.fullmatch(r"[6-9]\d{9}", phone_digits))

    record = {
        "id": call_id,
        "started_at": started_at.isoformat(timespec="seconds"),
        "ended_at": ended_at.isoformat(timespec="seconds"),
        "duration_seconds": duration,
        "end_reason": end_reason,
        "caller_name": extracted.get("name") or _extract_name(messages),
        "caller_phone": phone,
        "phone_valid": phone_valid,
        "budget_min_inr": bmin,
        "budget_max_inr": bmax,
        "budget_mid_inr": budget_mid,
        "location": extracted.get("location"),
        "property_type": extracted.get("property_type"),
        "wants_site_visit": bool(extracted.get("wants_site_visit")),
        "appointment_when": extracted.get("appointment_when"),
        "appointment_date": extracted.get("appointment_date"),
        "appointment_time": extracted.get("appointment_time"),
        "intent": extracted.get("intent"),
        "source": extracted.get("source") or "Unknown",
        "sentiment": extracted.get("sentiment"),
        "summary": extracted.get("summary"),
        "num_turns": len(transcript),
        "est_cost_inr": round((duration / 60) * _COST_PER_MIN_INR, 2),
        "recording": recording,
        "transcript": transcript,
    }

    records = load_calls()
    records.append(record)
    with open(_STORE_PATH, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)
    return record


def load_calls() -> list[dict]:
    """Load all saved call records (newest handling left to caller)."""
    if not os.path.exists(_STORE_PATH):
        return []
    try:
        with open(_STORE_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return []


def compute_stats(records: list[dict]) -> dict:
    """Aggregate metrics for the dashboard summary cards."""
    total = len(records)
    total_secs = sum(r.get("duration_seconds", 0) for r in records)
    today_str = date.today().isoformat()
    today_calls = sum(1 for r in records if r.get("started_at", "").startswith(today_str))
    leads = sum(1 for r in records if r.get("caller_phone"))
    est_cost = round(sum(r.get("est_cost_inr", 0) for r in records), 2)
    avg_secs = int(total_secs / total) if total else 0
    return {
        "total_calls": total,
        "today_calls": today_calls,
        "total_minutes": round(total_secs / 60, 1),
        "avg_duration": f"{avg_secs // 60}m {avg_secs % 60}s",
        "leads_captured": leads,
        "est_cost_inr": est_cost,
    }
