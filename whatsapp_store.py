"""
whatsapp_store.py — tracks WhatsApp confirmation + reminder status per call/lead.

Stored in whatsapp_log.json, keyed by call id:
{
  "<call_id>": {
    "name": "...", "phone": "...",
    "confirmation": {"status": "sent|logged|failed|disabled", "ts": "...", "text": "..."},
    "reminders": [
      {"type": "24h", "due_at": "ISO", "status": "scheduled|sent|logged|skipped", "ts": null},
      {"type": "2h",  "due_at": "ISO", "status": "scheduled", "ts": null}
    ]
  }
}
"""

import json
import os
from datetime import datetime

_PATH = os.path.join(os.path.dirname(__file__), "whatsapp_log.json")


def _load() -> dict:
    if not os.path.exists(_PATH):
        return {}
    try:
        with open(_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return {}


def _save(data: dict):
    with open(_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def record(call_id: str, entry: dict):
    data = _load()
    data[call_id] = entry
    _save(data)


def get(call_id: str) -> dict:
    return _load().get(call_id, {})


def all_entries() -> dict:
    return _load()


def due_reminders(now: datetime | None = None) -> list:
    """Return [(call_id, reminder_index, entry)] for reminders due to send now."""
    now = now or datetime.now()
    out = []
    for cid, entry in _load().items():
        for i, rem in enumerate(entry.get("reminders", [])):
            if rem.get("status") != "scheduled":
                continue
            try:
                due = datetime.fromisoformat(rem["due_at"])
            except Exception:
                continue
            if due <= now:
                out.append((cid, i, entry))
    return out


def mark_reminder(call_id: str, index: int, status: str):
    data = _load()
    if call_id in data and 0 <= index < len(data[call_id].get("reminders", [])):
        data[call_id]["reminders"][index]["status"] = status
        data[call_id]["reminders"][index]["ts"] = datetime.now().isoformat(timespec="seconds")
        _save(data)


def stats() -> dict:
    """Aggregate counts for analytics."""
    data = _load()
    confirmations_sent = sum(1 for e in data.values()
                             if e.get("confirmation", {}).get("status") in ("sent", "logged"))
    reminders_sent = sum(1 for e in data.values() for r in e.get("reminders", [])
                         if r.get("status") in ("sent", "logged"))
    reminders_scheduled = sum(1 for e in data.values() for r in e.get("reminders", [])
                              if r.get("status") == "scheduled")
    return {
        "confirmations_sent": confirmations_sent,
        "reminders_sent": reminders_sent,
        "reminders_scheduled": reminders_scheduled,
    }
