"""
dialer_store.py — persistent lead queue for the outbound dialer.

Stores jobs in dialer_queue.json. Each job tracks call attempts, outcome, and
retry scheduling. The dispatcher (in voice_server.py) reads due jobs, places
calls one-at-a-time, and updates outcomes here.

Job shape:
{
  "phone": "+919876543210",   # E.164, unique key
  "name": "Rahul",
  "status": "queued" | "calling" | "retry" | "done" | "failed",
  "attempts": 0,
  "last_outcome": null,       # e.g. "conversation complete" | "voicemail" | "no_answer"
  "last_attempt_at": null,    # ISO
  "next_due_at": null,        # ISO — earliest time to (re)dial
  "added_at": "..."           # ISO
}

Stored as {"running": bool, "jobs": [job, ...]} so BOTH the dashboard (control)
and the voice_server dispatcher (worker) share state via one file — no IPC.
"""

import json
import os
import re
import threading
from datetime import datetime, timedelta

_PATH = os.path.join(os.path.dirname(__file__), "dialer_queue.json")
_LOCK = threading.Lock()

MAX_ATTEMPTS = int(os.getenv("DIALER_MAX_ATTEMPTS", "3"))

# Retry backoff (minutes) by outcome kind.
RETRY_MINUTES = {
    "voicemail": 60,       # switched off / will retry later
    "no_answer": 30,       # rang, not answered
    "idle timeout": 30,    # answered but no engagement
    "failed": 10,          # provider/API error
    "short": 20,           # answered but hung up almost immediately
    "default": 30,
}


def _norm(phone: str) -> str:
    """E.164-ish: keep + and digits; prepend +91 for bare 10-digit India numbers."""
    p = (phone or "").strip()
    digits = re.sub(r"\D", "", p)
    if len(digits) == 10:
        return "+91" + digits
    if p.startswith("+"):
        return "+" + digits
    return "+" + digits if digits else ""


def _load() -> dict:
    if not os.path.exists(_PATH):
        return {"running": False, "jobs": []}
    try:
        with open(_PATH, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):          # migrate old list-only format
            return {"running": False, "jobs": data}
        data.setdefault("running", False)
        data.setdefault("jobs", [])
        return data
    except (json.JSONDecodeError, OSError):
        return {"running": False, "jobs": []}


def _save(data: dict):
    with open(_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def is_running() -> bool:
    return bool(_load().get("running"))


def set_running(running: bool):
    with _LOCK:
        data = _load()
        data["running"] = bool(running)
        _save(data)


def add_leads(leads: list) -> int:
    """Add leads [{phone, name}] to the queue. Dedupe by phone. Returns count added."""
    with _LOCK:
        data = _load()
        jobs = data["jobs"]
        by_phone = {j["phone"]: j for j in jobs}
        added = 0
        now = datetime.now().isoformat(timespec="seconds")
        for lead in leads:
            phone = _norm(lead.get("phone") or lead.get("to") or "")
            if not phone or phone in by_phone:
                continue
            jobs.append({
                "phone": phone,
                "name": (lead.get("name") or "").strip(),
                "status": "queued",
                "attempts": 0,
                "last_outcome": None,
                "last_attempt_at": None,
                "next_due_at": None,
                "added_at": now,
            })
            by_phone[phone] = jobs[-1]
            added += 1
        _save(data)
        return added


def next_due():
    """Return the next job due to dial (status queued/retry, next_due_at passed), or None."""
    with _LOCK:
        now = datetime.now()
        for j in _load()["jobs"]:
            if j["status"] not in ("queued", "retry"):
                continue
            due = j.get("next_due_at")
            if due and datetime.fromisoformat(due) > now:
                continue
            return dict(j)
        return None


def mark_calling(phone: str):
    _update(phone, status="calling", last_attempt_at=datetime.now().isoformat(timespec="seconds"),
            attempts_inc=True)


def record_outcome(phone: str, outcome: str, success: bool):
    """Update a job after its call finished. Applies retry/backoff or marks done/failed."""
    with _LOCK:
        data = _load()
        for j in data["jobs"]:
            if j["phone"] != phone:
                continue
            j["last_outcome"] = outcome
            if success:
                j["status"] = "done"
                j["next_due_at"] = None
            elif j["attempts"] >= MAX_ATTEMPTS:
                j["status"] = "failed"
                j["next_due_at"] = None
            else:
                mins = RETRY_MINUTES.get(outcome, RETRY_MINUTES["default"])
                j["status"] = "retry"
                j["next_due_at"] = (datetime.now() + timedelta(minutes=mins)).isoformat(timespec="seconds")
            break
        _save(data)


def _update(phone: str, attempts_inc: bool = False, **fields):
    with _LOCK:
        data = _load()
        for j in data["jobs"]:
            if j["phone"] == phone:
                if attempts_inc:
                    j["attempts"] = j.get("attempts", 0) + 1
                j.update(fields)
                break
        _save(data)


def stats() -> dict:
    data = _load()
    jobs = data["jobs"]
    by_status = {}
    for j in jobs:
        by_status[j["status"]] = by_status.get(j["status"], 0) + 1
    return {"total": len(jobs), "by_status": by_status, "jobs": jobs}


def clear_finished() -> int:
    """Remove done/failed jobs. Returns count removed."""
    with _LOCK:
        data = _load()
        keep = [j for j in data["jobs"] if j["status"] not in ("done", "failed")]
        removed = len(data["jobs"]) - len(keep)
        data["jobs"] = keep
        _save(data)
        return removed
