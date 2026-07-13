"""
sheets.py — Google Sheets integration for the AI agent (MVP).

Two sheets power the whole product:
  • LEAD SHEET      — the operational CRM. The AI appends/updates a lead row
                      after every call.
  • KNOWLEDGE SHEET — the AI's knowledge source. Tabs: Properties, FAQs,
                      Company Info. Read into the AI's prompt.

Auth: a Google service account. Set ONE of:
  GOOGLE_SERVICE_ACCOUNT_FILE = path to the service-account JSON, or
  GOOGLE_SERVICE_ACCOUNT_JSON = the JSON itself (inline).
Then the agency shares BOTH sheets with the service account email
(see service_account_email()) as an Editor. No GCP knowledge needed by them.

Everything degrades gracefully: if creds/URLs are missing or a call fails,
functions return safe empties and the rest of the app keeps working.
"""

import json
import os
import re
import time

from loguru import logger

_SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

# Lead Sheet column order (created if the sheet is empty).
LEAD_HEADERS = [
    "Lead ID", "Name", "Phone", "Source", "Budget", "Location",
    "Property Type", "Lead Score", "Status", "Appointment", "Notes", "Created At",
]

_client = None
_creds_info = None            # parsed service-account dict (for the email)
_cache = {}                   # url -> (ts, value) for knowledge reads
_CACHE_TTL = 300              # seconds


# --------------------------------------------------------------------------- #
# Credentials / client
# --------------------------------------------------------------------------- #
def _load_creds_info():
    global _creds_info
    if _creds_info is not None:
        return _creds_info
    raw = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON")
    path = os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE")
    # Convenience: auto-detect a service_account.json dropped in the project root,
    # so the owner doesn't have to edit .env at all.
    default_path = os.path.join(os.path.dirname(__file__), "service_account.json")
    try:
        if raw and raw.strip():
            _creds_info = json.loads(raw)
        elif path and os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                _creds_info = json.load(f)
        elif os.path.exists(default_path):
            with open(default_path, encoding="utf-8") as f:
                _creds_info = json.load(f)
        else:
            _creds_info = {}
    except Exception as e:
        logger.warning(f"sheets: could not parse service account creds: {e}")
        _creds_info = {}
    return _creds_info


def is_configured() -> bool:
    """True if service-account credentials are available."""
    return bool(_load_creds_info().get("client_email"))


def service_account_email() -> str:
    """The email the agency must share their sheets with (or '')."""
    return _load_creds_info().get("client_email", "")


def _get_client():
    global _client
    if _client is not None:
        return _client
    info = _load_creds_info()
    if not info:
        return None
    try:
        import gspread
        from google.oauth2.service_account import Credentials
        creds = Credentials.from_service_account_info(info, scopes=_SCOPES)
        _client = gspread.authorize(creds)
        return _client
    except Exception as e:
        logger.warning(f"sheets: client init failed: {e}")
        return None


def _extract_id(url: str) -> str | None:
    if not url:
        return None
    m = re.search(r"/spreadsheets/d/([a-zA-Z0-9-_]+)", url)
    if m:
        return m.group(1)
    # maybe they pasted a bare id
    return url.strip() if re.fullmatch(r"[a-zA-Z0-9-_]{20,}", url.strip()) else None


def _open(url: str):
    global _client
    sid = _extract_id(url)
    if not sid:
        return None
    # Retry on transient network faults (e.g. ConnectionReset on a cold/idle
    # connection). On failure we drop the cached client so a fresh gspread
    # session (new TCP + token) is built for the next attempt.
    last_err = None
    for attempt in range(3):
        cl = _get_client()
        if not cl:
            return None
        try:
            return cl.open_by_key(sid)
        except Exception as e:
            last_err = e
            _client = None  # force a fresh client on the next attempt
            if attempt < 2:
                time.sleep(0.6 * (attempt + 1))
    logger.warning(f"sheets: open failed after retries: {last_err}")
    return None


# --------------------------------------------------------------------------- #
# Connection health (for the Connect page "Test connection" button)
# --------------------------------------------------------------------------- #
def check(url: str) -> dict:
    if not url:
        return {"ok": False, "error": "No sheet link provided"}
    if not is_configured():
        return {"ok": False, "error": "Server not connected to Google yet (service account missing)"}
    ss = _open(url)
    if not ss:
        return {"ok": False, "error": "Could not open sheet — sharing/link sahi hai?"}
    try:
        tabs = [ws.title for ws in ss.worksheets()]
        return {"ok": True, "title": ss.title, "tabs": tabs}
    except Exception as e:
        return {"ok": False, "error": str(e)}


# --------------------------------------------------------------------------- #
# KNOWLEDGE SHEET — read Properties / FAQs / Company Info
# --------------------------------------------------------------------------- #
def _records(ss, *names):
    """Return rows (list of dicts) from the first worksheet whose title matches."""
    want = {n.lower().replace(" ", "") for n in names}
    for ws in ss.worksheets():
        if ws.title.lower().replace(" ", "") in want:
            try:
                return ws.get_all_records()
            except Exception:
                return []
    return []


def read_knowledge(url: str) -> dict:
    """Structured read of the Knowledge Sheet (cached, TTL). Safe empty on failure."""
    if not url:
        return {"properties": [], "faqs": [], "companyInfo": {}, "ok": False}
    now = time.time()
    hit = _cache.get(("read", url))
    if hit and now - hit[0] < _CACHE_TTL:
        return hit[1]
    ss = _open(url)
    if not ss:
        data = {"properties": [], "faqs": [], "companyInfo": {}, "ok": False}
        _cache[("read", url)] = (now, data)
        return data
    properties = _records(ss, "Properties")
    faqs = _records(ss, "FAQs", "FAQ")
    ci_rows = _records(ss, "Company Info", "CompanyInfo")
    company = {}
    for r in ci_rows:
        # Expect Field / Value columns (case-insensitive)
        keys = {k.lower(): v for k, v in r.items()}
        f, v = keys.get("field"), keys.get("value")
        if f:
            company[str(f)] = v
    data = {"properties": properties, "faqs": faqs, "companyInfo": company, "ok": True}
    _cache[("read", url)] = (now, data)
    return data


def knowledge_text(url: str) -> str:
    """Cached plain-text rendering of the Knowledge Sheet for the AI prompt."""
    if not url or not is_configured():
        return ""
    now = time.time()
    hit = _cache.get(url)
    if hit and now - hit[0] < _CACHE_TTL:
        return hit[1]
    data = read_knowledge(url)
    if not data.get("ok"):
        _cache[url] = (now, "")
        return ""
    lines = []
    if data["properties"]:
        lines.append("## Available Properties")
        for p in data["properties"][:60]:
            parts = [f"{k}: {v}" for k, v in p.items() if str(v).strip()]
            if parts:
                lines.append("- " + ", ".join(parts))
    if data["faqs"]:
        lines.append("\n## FAQs")
        for f in data["faqs"][:60]:
            keys = {k.lower(): v for k, v in f.items()}
            q, a = keys.get("question"), keys.get("answer")
            if q and a:
                lines.append(f"Q: {q}\nA: {a}")
    if data["companyInfo"]:
        lines.append("\n## Company Info")
        for k, v in data["companyInfo"].items():
            if str(v).strip():
                lines.append(f"{k}: {v}")
    text = "\n".join(lines).strip()
    _cache[url] = (now, text)
    return text


def knowledge_counts(url: str) -> dict:
    """Counts/entities from the Knowledge Sheet for the Knowledge Center."""
    if not url or not is_configured():
        return {}
    data = read_knowledge(url)
    if not data.get("ok"):
        return {}
    locations, types, prices = set(), set(), []
    for p in data["properties"]:
        keys = {k.lower(): str(v) for k, v in p.items()}
        if keys.get("location"):
            locations.add(keys["location"].strip())
        if keys.get("property type") or keys.get("type"):
            types.add((keys.get("property type") or keys.get("type")).strip())
        price = keys.get("price", "")
        praw = price.replace(",", "").strip()
        matched = False
        for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(crore|cr|lakh|lac|l)\b", praw.lower()):
            n, u = float(m.group(1)), m.group(2)
            prices.append(n * 10000000 if u in ("crore", "cr") else n * 100000)
            matched = True
        if not matched:
            # plain numeric price (e.g. 3200000) — use directly if it looks like rupees
            num = re.sub(r"[^\d.]", "", praw)
            try:
                val = float(num)
                if val >= 100000:
                    prices.append(val)
            except ValueError:
                pass
    return {
        "properties": len(data["properties"]),
        "faqs": len(data["faqs"]),
        "hasCompanyInfo": bool(data["companyInfo"]),
        "locations": sorted(l for l in locations if l),
        "types": sorted(t for t in types if t),
        "priceMin": int(min(prices)) if prices else None,
        "priceMax": int(max(prices)) if prices else None,
    }


# --------------------------------------------------------------------------- #
# LEAD SHEET — append / update a lead after a call
# --------------------------------------------------------------------------- #
def _lead_ws(ss):
    """Return the lead worksheet (first one), ensuring a header row exists."""
    ws = ss.sheet1
    try:
        first = ws.row_values(1)
    except Exception:
        first = []
    if not first:
        ws.update("A1", [LEAD_HEADERS])
    return ws


def upsert_lead(url: str, lead: dict) -> str | None:
    """Create or update a lead row (matched by phone). Returns 'created'/'updated'/None."""
    if not url or not is_configured():
        return None
    ss = _open(url)
    if not ss:
        return None
    try:
        ws = _lead_ws(ss)
        row = [
            lead.get("id", ""), lead.get("name", ""), lead.get("phone", ""),
            lead.get("source", "Unknown"), lead.get("budget", ""), lead.get("location", ""),
            lead.get("property_type", ""), lead.get("score", ""), lead.get("status", ""),
            lead.get("appointment", ""), lead.get("notes", ""), lead.get("created_at", ""),
        ]
        phone = (lead.get("phone") or "").strip()
        existing = None
        if phone:
            col = ws.col_values(3)  # "Phone" column
            for i, val in enumerate(col[1:], start=2):  # skip header
                if val.strip() == phone:
                    existing = i
                    break
        if existing:
            ws.update(f"A{existing}", [row])
            return "updated"
        ws.append_row(row, value_input_option="USER_ENTERED")
        return "created"
    except Exception as e:
        logger.warning(f"sheets: upsert_lead failed: {e}")
        return None
