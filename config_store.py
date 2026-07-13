"""
config_store.py — single source of truth for AGENCY-EDITABLE AI configuration.

The dashboard "AI Setup" section writes here; the voice agent (persona.py) reads
here to build its system prompt at the start of every call. This is what lets an
agency owner configure the AI themselves — no code, no support ticket.

Stored as ai_config.json (simple, human-readable). Knowledge-base files are
tracked separately in knowledge_store.py.
"""

import json
import os
from copy import deepcopy

_CFG_PATH = os.path.join(os.path.dirname(__file__), "ai_config.json")

# --------------------------------------------------------------------------- #
# DEFAULTS — sensible starting point (matches the original hardcoded persona).
# Every key the app reads must exist here so the UI never sees `undefined`.
# --------------------------------------------------------------------------- #
DEFAULTS = {
    "businessProfile": {
        "companyName": "Shree Balaji Properties",
        "description": "Hum residential plots aur flats bechte hain Patna aur "
                       "aas-paas ke areas mein. Site visit book karke humara "
                       "executive aage ki detail deta hai.",
        "city": "Patna",
        "areasServed": ["Gandhi Maidan", "Kankarbagh", "Boring Road", "Danapur"],
        "propertyTypes": ["2BHK Flat", "3BHK Flat", "Residential Plot", "Commercial"],
        "contactPhone": "",
        "contactEmail": "",
        "businessHours": "subah 10 baje se shaam 7 baje tak, Monday se Saturday",
    },
    "persona": {
        # tone: professional | friendly | luxury | custom
        "tone": "friendly",
        "language": "Hinglish",
        "shortAnswers": True,
        "customInstructions": "",
        "agentName": "Priya",
    },
    "callRouting": {
        "forwardingNumber": "",
        "backupNumber": "",
        "transferOnUnknown": True,
        "rules": [
            # {"condition": "...", "action": "..."}
        ],
    },
    "leadRules": {
        # rupee thresholds on stated budget
        "hotMinInr": 4000000,    # ₹40L+
        "warmMinInr": 2000000,   # ₹20L–₹40L
        "requirePhoneForHot": True,
        "customNotes": "",
    },
    "crm": {
        # MVP: two Google Sheets are the primary integration.
        "leadSheetUrl": "",        # AI writes/updates leads here
        "knowledgeSheetUrl": "",   # AI reads business knowledge from here
        # Advanced integrations (Coming Soon — not part of onboarding).
        "hubspot": {"connected": False, "token": ""},
        "zoho": {"connected": False, "token": ""},
    },
    "whatsapp": {
        # Auto WhatsApp after a site visit is booked. Both default ON.
        "confirmationsEnabled": True,
        "remindersEnabled": True,
        "mapsLink": "",   # optional Google Maps link added to messages
        # Provider: "aisensy" (BSP — permanent key, easy onboarding, agency's own
        # number) or "meta" (raw Meta Cloud API). AiSensy is recommended.
        "provider": "aisensy",
        "aisensyApiKey": "",   # agency pastes this from their AiSensy project
        # Approved template / AiSensy campaign names. For AiSensy these are the
        # CAMPAIGN names; for Meta they are the approved template names.
        "confirmationTemplate": "",
        "reminderTemplate": "",
        "templateLang": "en_US",
    },
}

# Tone -> personality + style hints injected into the prompt.
TONE_PRESETS = {
    "professional": "Formal, precise aur businesslike. Polite par seedhi baat, "
                    "bina extra casual words ke.",
    "friendly": "Warm, polite aur patient — jaise ek achhi Indian receptionist. "
                "'ji', 'achha', 'theek hai' jaise natural words use karti hai.",
    "luxury": "Premium, refined aur attentive — jaise ek high-end property concierge. "
              "Caller ko valued feel karati hai, calm aur confident tone.",
    "custom": "",
}


def _deep_merge(base: dict, override: dict) -> dict:
    """Recursively merge override into a copy of base."""
    out = deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config() -> dict:
    """Return the full config (defaults merged with whatever is saved)."""
    saved = {}
    if os.path.exists(_CFG_PATH):
        try:
            with open(_CFG_PATH, encoding="utf-8") as f:
                saved = json.load(f)
        except (json.JSONDecodeError, OSError):
            saved = {}
    return _deep_merge(DEFAULTS, saved)


def save_config(patch: dict) -> dict:
    """Merge `patch` into the saved config and persist. Returns the full config."""
    current = load_config()
    merged = _deep_merge(current, patch or {})
    with open(_CFG_PATH, "w", encoding="utf-8") as f:
        json.dump(merged, f, ensure_ascii=False, indent=2)
    return merged


def normalize_msisdn(num: str) -> str:
    """Normalize a phone number to E.164 (India-first) so telephony dialing works
    even when a customer enters a bare 10-digit number in the dashboard.

    Accepts: '9608107440', '09608107440', '91 96081 07440', '+919608107440',
    '+1...'. Returns '' if it can't be turned into a plausible dialable number.
    """
    import re
    if not num:
        return ""
    s = re.sub(r"[^\d+]", "", str(num))
    had_plus = s.startswith("+")
    digits = re.sub(r"\D", "", s)
    if not had_plus:
        digits = digits.lstrip("0")          # strip trunk/leading zeros
    if len(digits) == 10 and digits[0] in "6789":
        return "+91" + digits                # bare Indian mobile
    if len(digits) == 12 and digits.startswith("91"):
        return "+" + digits                  # 91XXXXXXXXXX
    if had_plus and 10 <= len(digits) <= 15:
        return "+" + digits                  # already E.164 (any country)
    return ""


def forwarding_number() -> str:
    """The human-transfer number: dashboard Call Routing → forwardingNumber first,
    else TRANSFER_AGENT_NUMBER env — normalized to E.164. '' if none/invalid."""
    num = ""
    try:
        num = ((load_config().get("callRouting") or {}).get("forwardingNumber") or "").strip()
    except Exception:
        num = ""
    if not num:
        num = (os.getenv("TRANSFER_AGENT_NUMBER") or "").strip()
    return normalize_msisdn(num)
