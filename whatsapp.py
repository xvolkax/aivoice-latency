"""
whatsapp.py — site-visit confirmation + reminder messages (MVP).

Scope (intentionally small):
  • Booking confirmation when a site visit is booked.
  • 24h-before and 2h-before reminders.
NOT building: campaigns, bulk/broadcast, marketing, WhatsApp CRM.

Provider: Meta WhatsApp Cloud API. Set in .env:
  WHATSAPP_TOKEN     = permanent access token
  WHATSAPP_PHONE_ID  = the WhatsApp phone-number id
Degrades gracefully: if not configured, messages are composed + recorded with
status "logged" (so the workflow/UI works) but not actually sent.

NOTE: Meta requires an approved TEMPLATE for business-initiated messages outside
the 24h customer-service window. For production, register a template and switch
send() to the template payload. Free-form text works inside the 24h window.
"""

import os
import re

import requests
from loguru import logger

_API = "https://graph.facebook.com/v21.0"
# AiSensy WhatsApp Business API (BSP) — permanent API key, no token expiry.
_AISENSY_API = "https://backend.aisensy.com/campaign/t1/api/v2"


def _wa_cfg() -> dict:
    """The agency's WhatsApp settings from the dashboard config (best-effort)."""
    try:
        from config_store import load_config
        return load_config().get("whatsapp", {}) or {}
    except Exception:
        return {}


def _provider() -> str:
    """Active WhatsApp provider: 'aisensy' (BSP, recommended) or 'meta' (Cloud API).

    Explicit `whatsapp.provider` wins; otherwise auto-pick AiSensy when an
    AiSensy API key is present, else fall back to Meta env credentials.
    """
    cfg = _wa_cfg()
    p = (cfg.get("provider") or "").strip().lower()
    if p in ("aisensy", "meta"):
        return p
    return "aisensy" if cfg.get("aisensyApiKey") else "meta"


def is_configured() -> bool:
    """True if the active provider has working credentials."""
    if _provider() == "aisensy":
        return bool(_wa_cfg().get("aisensyApiKey"))
    return bool(os.getenv("WHATSAPP_TOKEN") and os.getenv("WHATSAPP_PHONE_ID"))


def _normalize(phone: str) -> str:
    """Indian mobile -> E.164 digits (prepend 91 if a bare 10-digit number)."""
    d = re.sub(r"\D", "", phone or "")
    if len(d) == 10:
        d = "91" + d
    return d


def _send_aisensy(phone: str, campaign: str, params: list, user_name: str = "Customer") -> dict:
    """Send an approved template via an AiSensy API campaign. `campaign` is the
    AiSensy campaign name; `params` fill the template body {{1}}, {{2}}, ... in order."""
    digits = _normalize(phone)
    if not digits:
        return {"status": "no_phone"}
    key = _wa_cfg().get("aisensyApiKey")
    if not (key and campaign):
        logger.info(f"📱 AiSensy not fully configured — message logged (not sent) to {digits}")
        return {"status": "logged"}
    try:
        r = requests.post(
            _AISENSY_API,
            json={
                "apiKey": key,
                "campaignName": campaign,
                "destination": digits,
                "userName": user_name or "Customer",
                "templateParams": [str(p) for p in (params or [])],
            },
            timeout=15,
        )
        if r.status_code < 300:
            return {"status": "sent"}
        logger.warning(f"AiSensy send failed {r.status_code}: {r.text[:200]}")
        return {"status": "failed", "error": f"{r.status_code}: {r.text[:160]}"}
    except Exception as e:
        logger.warning(f"AiSensy send error: {e}")
        return {"status": "failed", "error": str(e)}


def send(phone: str, text: str) -> dict:
    """Send a WhatsApp text. Returns {status, error?}.
    status: sent | logged (not configured) | failed | no_phone.

    NOTE: Free-form text only delivers INSIDE the 24h customer-service window
    (i.e. the customer messaged you recently). For business-initiated messages
    (our case), use send_template() with an approved template — otherwise Meta
    accepts the call (200) but does NOT deliver."""
    digits = _normalize(phone)
    if not digits:
        return {"status": "no_phone"}
    if _provider() == "aisensy":
        # AiSensy is template/campaign-based; free-form business-initiated text
        # isn't supported. The flow uses send_template() instead.
        logger.info("📱 AiSensy provider — free-form send() skipped (use a template/campaign)")
        return {"status": "logged"}
    if not is_configured():
        logger.info(f"📱 WhatsApp not connected — message logged (not sent) to {digits}")
        return {"status": "logged"}
    try:
        r = requests.post(
            f"{_API}/{os.getenv('WHATSAPP_PHONE_ID')}/messages",
            headers={"Authorization": f"Bearer {os.getenv('WHATSAPP_TOKEN')}",
                     "Content-Type": "application/json"},
            json={"messaging_product": "whatsapp", "to": digits,
                  "type": "text", "text": {"body": text}},
            timeout=15,
        )
        if r.status_code < 300:
            return {"status": "sent"}
        logger.warning(f"WhatsApp send failed {r.status_code}: {r.text[:200]}")
        return {"status": "failed", "error": f"{r.status_code}: {r.text[:160]}"}
    except Exception as e:
        logger.warning(f"WhatsApp send error: {e}")
        return {"status": "failed", "error": str(e)}


def send_template(phone: str, template: str, lang: str, params: list, user_name: str = None) -> dict:
    """Send an APPROVED template message with body parameters. This is what
    actually delivers business-initiated confirmations to any customer.
    `params` fill the template body's {{1}}, {{2}}, ... in order.

    Routes to AiSensy (campaign API) or Meta Cloud API based on the configured
    provider. For AiSensy, `template` is the AiSensy campaign name.
    """
    if _provider() == "aisensy":
        return _send_aisensy(phone, template, params, user_name or (params[0] if params else "Customer"))
    digits = _normalize(phone)
    if not digits:
        return {"status": "no_phone"}
    if not is_configured():
        logger.info(f"📱 WhatsApp not connected — template logged (not sent) to {digits}")
        return {"status": "logged"}
    body = {
        "messaging_product": "whatsapp", "to": digits, "type": "template",
        "template": {"name": template, "language": {"code": lang or "en_US"}},
    }
    if params:
        body["template"]["components"] = [{
            "type": "body",
            "parameters": [{"type": "text", "text": str(p)} for p in params],
        }]
    try:
        r = requests.post(
            f"{_API}/{os.getenv('WHATSAPP_PHONE_ID')}/messages",
            headers={"Authorization": f"Bearer {os.getenv('WHATSAPP_TOKEN')}",
                     "Content-Type": "application/json"},
            json=body, timeout=15,
        )
        if r.status_code < 300:
            return {"status": "sent"}
        logger.warning(f"WhatsApp template send failed {r.status_code}: {r.text[:200]}")
        return {"status": "failed", "error": f"{r.status_code}: {r.text[:160]}"}
    except Exception as e:
        logger.warning(f"WhatsApp template send error: {e}")
        return {"status": "failed", "error": str(e)}


# --------------------------------------------------------------------------- #
# Message templates
# --------------------------------------------------------------------------- #
def _fmt_date(date_str: str) -> str:
    """YYYY-MM-DD -> 'Sunday, 29 June'. Pass-through if not parseable."""
    if not date_str:
        return ""
    try:
        from datetime import datetime
        return datetime.strptime(date_str, "%Y-%m-%d").strftime("%A, %d %B")
    except Exception:
        return date_str


def compose_confirmation(lead: dict, agency: str, maps_link: str = "") -> str:
    name = lead.get("name") or "ji"
    project = lead.get("project") or lead.get("location") or "humari property"
    date = _fmt_date(lead.get("date"))
    time = lead.get("time") or ""
    when = " ".join(x for x in [date, time] if x) or "scheduled time"
    lines = [
        f"Namaste {name},",
        "",
        "Aapka site visit confirm ho gaya hai. ✅",
        f"Project: {project}",
        f"Date & Time: {when}",
    ]
    if lead.get("location"):
        lines.append(f"Location: {lead['location']}")
    if maps_link:
        lines.append(f"Map: {maps_link}")
    lines += ["", "Kisi badlav ke liye humein call karein.", f"– {agency}"]
    return "\n".join(lines)


def compose_reminder(lead: dict, kind: str, maps_link: str = "") -> str:
    time = lead.get("time") or "scheduled time"
    when = "kal" if kind == "24h" else "aaj"
    msg = f"Reminder: Aapka site visit {when} {time} baje hai."
    if maps_link:
        msg += f"\nLocation: {maps_link}"
    elif lead.get("location"):
        msg += f"\nLocation: {lead['location']}"
    return msg


# --- Template parameter builders (must match the approved template body) ---
def confirmation_params(lead: dict, agency: str) -> list:
    """5 params for the site_visit_confirmation template:
    {{1}} name, {{2}} project, {{3}} date & time, {{4}} location, {{5}} agency."""
    date = _fmt_date(lead.get("date"))
    time = lead.get("time") or ""
    when = " ".join(x for x in [date, time] if x) or "scheduled time"
    return [
        lead.get("name") or "Customer",
        lead.get("project") or lead.get("location") or "our property",
        when,
        lead.get("location") or "our office",
        agency,
    ]


def reminder_params(lead: dict, kind: str) -> list:
    """3 params for the site_visit_reminder template:
    {{1}} name, {{2}} when (kal/aaj + time), {{3}} location."""
    when = ("kal" if kind == "24h" else "aaj") + " " + (lead.get("time") or "")
    return [
        lead.get("name") or "Customer",
        when.strip(),
        lead.get("location") or "our office",
    ]
