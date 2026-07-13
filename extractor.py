"""
extractor.py — LLM-based lead extraction from a call transcript.

Regex on code-mixed Hindi/Hinglish is unreliable (it grabbed "और या मेरा" as a
name). Instead we ask the LLM (OpenRouter gpt-4o-mini) to read the transcript
once at call-end and return clean, structured lead data as JSON.

Cost is tiny (~$0.0002/call). Called via asyncio.to_thread so it doesn't block.
"""

import json
import os
from datetime import datetime

from loguru import logger

_client = None


def _client_lazy():
    global _client
    if _client is None:
        from openai import OpenAI
        _client = OpenAI(
            api_key=os.getenv("OPENROUTER_API_KEY"),
            base_url="https://openrouter.ai/api/v1",
        )
    return _client


_PROMPT = """You are extracting structured lead data from a real-estate phone call transcript.
The conversation is in Hinglish (Hindi + English). The customer may correct themselves
(e.g. give a wrong name then the right one) — use the FINAL/corrected value.

SPEAKER LABELS: Each line is prefixed with a speaker.
- "{agent_name}" is the AI RECEPTIONIST/AGENT (works for {company}). This is NOT the customer.
- "Caller" is the CUSTOMER (the lead) — the person we are calling.

CRITICAL: Extract the CUSTOMER's details only — i.e. things the "Caller" says about
themselves. NEVER use the agent's name ("{agent_name}") or the company name
("{company}") as the customer's name. If the Caller never clearly states their OWN
name, return null for name. Do the same for every other field — only use info the
Caller actually provides.

Return ONLY a JSON object with these keys (use null if not clearly stated):
- name: the CUSTOMER's own full name as stated by the Caller (string or null; NEVER "{agent_name}" or "{company}")
- phone: 10-digit Indian mobile number, digits only (string or null)
- budget_min_inr: lower budget in rupees as a number, or null
- budget_max_inr: upper budget in rupees as a number, or null
- location: area/locality the customer wants (string or null)
- property_type: e.g. "1BHK Flat", "2BHK Flat", "3BHK Flat", "Residential Plot", "Commercial" (string or null)
- wants_site_visit: true if a site visit/appointment was requested, else false
- appointment_when: requested day/time exactly as said (string or null)
- appointment_date: the RESOLVED calendar date of the site visit in YYYY-MM-DD
  format, worked out from TODAY'S DATE given below (e.g. "kal" = tomorrow,
  "Saturday" = the coming Saturday). null if no visit/date.
- appointment_time: the time as a short string like "3:00 PM" (24h ok too), or null
- intent: short phrase, e.g. "Site Visit", "Price Enquiry", "Loan Enquiry", "General Info"
- source: where the lead came from IF the customer mentions it, one of exactly:
  "Facebook Ads", "Google Ads", "Website", "WhatsApp", "MagicBricks", "99acres",
  "Referral", "Manual", "Unknown". Use "Unknown" if not clearly stated.
- sentiment: "Positive", "Neutral", or "Negative"
- summary: ONE short English sentence summarising what the customer wants.

Transcript:
"""


def _agent_company():
    """Agent name + company from config (fallback to Priya / Shree Balaji Properties)."""
    try:
        from config_store import load_config
        cfg = load_config()
        name = (cfg["persona"].get("agentName") or "Priya").strip()
        company = (cfg["businessProfile"].get("companyName") or "Shree Balaji Properties").strip()
        return name, company
    except Exception:
        return "Priya", "Shree Balaji Properties"


def extract_lead(transcript_text: str) -> dict:
    """Return a dict of extracted lead fields (best-effort). Empty dict on failure."""
    if not transcript_text.strip():
        return {}
    try:
        today = datetime.now().strftime("%A, %d %B %Y")
        agent_name, company = _agent_company()
        prompt = (_PROMPT
                  .replace("{agent_name}", agent_name)
                  .replace("{company}", company)
                  .replace("Transcript:", f"TODAY'S DATE: {today}\n\nTranscript:"))
        r = _client_lazy().chat.completions.create(
            model=os.getenv("OPENROUTER_MODEL") or "openai/gpt-4o-mini",
            messages=[{"role": "user", "content": prompt + transcript_text}],
            response_format={"type": "json_object"},
            temperature=0,
            max_tokens=400,
        )
        data = json.loads(r.choices[0].message.content)
        # Guard: never let the agent's name or the company be recorded as the
        # customer's name (the LLM can mistake Priya's greeting for the caller).
        nm = (data.get("name") or "").strip()
        if nm and nm.lower() in (agent_name.lower(), company.lower()):
            data["name"] = None
        logger.info(f"🔎 Lead extracted: name={data.get('name')} phone={data.get('phone')} "
                    f"type={data.get('property_type')} loc={data.get('location')}")
        return data
    except Exception as e:
        logger.warning(f"Lead extraction failed: {e}")
        return {}
