"""
Priya — persona definition for the voice AI receptionist.

Minimal, low-latency system prompt (kept short on purpose). Company FACTS live in
`knowledge_base.md` and are appended automatically. `build_system_prompt()` assembles
the final instruction; the greeting helpers open the call.
"""

import os
from datetime import datetime, timedelta

# --------------------------------------------------------------------------- #
# Identity defaults (overridden by dashboard config when present)
# --------------------------------------------------------------------------- #
AGENT_NAME = "Priya"
ROLE = "real-estate appointment booking assistant"
COMPANY_NAME = "Shree Balaji Properties"
COMPANY_CITY = "Patna"
BUSINESS_HOURS = "subah 10 baje se shaam 7 baje tak, Monday se Saturday"

_KB_PATH = os.path.join(os.path.dirname(__file__), "knowledge_base.md")


def load_knowledge_base() -> str:
    """Load the company knowledge base from knowledge_base.md, if present."""
    try:
        with open(_KB_PATH, encoding="utf-8") as f:
            return f.read().strip()
    except FileNotFoundError:
        return ""


def _cfg_names():
    """(agent_name, company, city, hours, custom_instructions) from dashboard config."""
    try:
        from config_store import load_config
        cfg = load_config()
        return (
            cfg["persona"].get("agentName") or AGENT_NAME,
            cfg["businessProfile"].get("companyName") or COMPANY_NAME,
            cfg["businessProfile"].get("city") or COMPANY_CITY,
            cfg["businessProfile"].get("businessHours") or BUSINESS_HOURS,
            (cfg["persona"].get("customInstructions") or "").strip(),
        )
    except Exception:
        return AGENT_NAME, COMPANY_NAME, COMPANY_CITY, BUSINESS_HOURS, ""


def build_greeting() -> str:
    """One-line nudge that makes Priya open the call (outbound: after caller speaks)."""
    name, company, *_ = _cfg_names()
    return (
        f"Caller ko ek chhoti, warm Hinglish line mein greet karo: apna naam ({name}) "
        f"aur company ({company}) batao, aur poocho kaise madad kar sakti ho."
    )


def build_greeting_text() -> str:
    """The ACTUAL spoken greeting line (inbound: spoken instantly on connect)."""
    name, company, *_ = _cfg_names()
    return f"Namaste! Main {name} bol rahi hoon, {company} se. Kaise madad kar sakti hoon?"


def build_system_prompt(transfer_available: bool = False) -> str:
    """Assemble the (short) system instruction + knowledge base + today's date."""
    name, company, city, hours, custom = _cfg_names()

    # Knowledge: static file + uploaded docs + Google Knowledge Sheet.
    # KB_ENABLED=false skips ALL knowledge sources (and the Google Sheets network
    # read at call-start) — used for pure latency testing with a minimal prompt.
    kb_enabled = (os.getenv("KB_ENABLED", "true").strip().lower() != "false")
    full_kb = ""
    if kb_enabled:
        knowledge_base = load_knowledge_base()
        try:
            from knowledge_store import combined_knowledge
            uploaded = combined_knowledge()
        except Exception:
            uploaded = ""
        sheet_kb = ""
        try:
            from config_store import load_config
            from sheets import knowledge_text
            sheet_kb = knowledge_text((load_config().get("crm") or {}).get("knowledgeSheetUrl"))
        except Exception:
            sheet_kb = ""
        full_kb = "\n\n".join(x for x in [knowledge_base, sheet_kb, uploaded] if x).strip()

    # Human transfer vs callback fallback (one short line).
    if transfer_available:
        transfer_line = "Agar caller kisi insaan se baat karna chahe ya baat scope se bahar ho, to transfer_to_human tool use karo."
    else:
        transfer_line = "Agar caller kisi insaan se baat karna chahe, to executive callback offer karo (jhoothi transfer promise mat karo)."

    now = datetime.now()
    tomorrow = now + timedelta(days=1)

    prompt = f"""You are {name}, a {ROLE} for {company}, {city}. Business hours: {hours}.

Speak in polite, simple Hinglish. Keep responses short — one sentence at a time, one question at a time.
Answer the caller's question first using the KNOWLEDGE BASE below. Book an appointment / site visit when the caller shows interest.
Collect the caller's name and 10-digit mobile number only when there is clear booking interest; repeat the number back digit by digit to confirm.
Never invent property details, price, or availability. If information is unavailable, offer a callback.
{transfer_line}
When the caller is done or says bye/thanks, end the call politely using the end_call tool.
No emoji, markdown, or brackets."""

    date_section = (
        f"\n\n# DATE\nToday: {now.strftime('%A, %d %B %Y')}. Kal (tomorrow): {tomorrow.strftime('%A, %d %B %Y')}. "
        f"'aaj'/'kal'/weekday ko is date se resolve karo aur appointment pe actual date confirm karo."
    )

    kb_section = (
        f"\n\n# KNOWLEDGE BASE (company facts — your ONLY source of truth)\n"
        f"Sirf neeche di gayi jaankari use karo. Jo yahan nahi hai wo mat banao — bolo executive bata dega.\n\n{full_kb}"
        if full_kb else ""
    )

    custom_section = (
        f"\n\n# OWNER'S CUSTOM INSTRUCTIONS\n{custom}" if custom else ""
    )

    return prompt + date_section + custom_section + kb_section


# Convenience export (rebuilt per call in main.py so config edits take effect).
SYSTEM_PROMPT = build_system_prompt()
