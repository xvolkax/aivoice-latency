r"""
dashboard.py — client-facing white-theme reports dashboard.

Run:  .\.venv\Scripts\python.exe dashboard.py
Open: http://localhost:8080

Shows call analytics + transcripts captured by the voice agent (call_logs.json).
"""

import os
import re

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, UploadFile, File, Form, Body
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse, StreamingResponse

load_dotenv(override=True)  # playground LLM calls need OPENROUTER_API_KEY

from call_store import load_calls, compute_stats
from config_store import load_config, save_config
import knowledge_store

app = FastAPI(title="Voice Agent Dashboard")

COMPANY_NAME = "Shree Balaji Properties"
_REC_DIR = os.path.join(os.path.dirname(__file__), "recordings")


# ===================== AI SETUP: business configuration ==================== #
@app.get("/api/config")
async def api_get_config():
    """Full agency-editable AI configuration for the AI Setup screens."""
    return JSONResponse(load_config())


@app.put("/api/config")
async def api_put_config(patch: dict = Body(...)):
    """Merge a partial config update (one section at a time) and persist."""
    return JSONResponse(save_config(patch))


# ===================== AI SETUP: business knowledge ======================== #
@app.get("/api/knowledge")
async def api_list_knowledge():
    return JSONResponse({"documents": knowledge_store.list_documents()})


@app.get("/api/knowledge/summary")
async def api_knowledge_summary():
    """'What the AI Knows' + WHERE it comes from. Counts Business Profile as a
    real knowledge source (it's in the AI's prompt), plus connected CRM sources
    and uploaded files. Every number is traceable to a real source."""
    s = knowledge_store.knowledge_summary()
    cfg = load_config()
    bp, crm = cfg["businessProfile"], cfg["crm"]

    # ---- Business Profile as a knowledge source ----
    bp_provides = []
    if (bp.get("description") or "").strip():
        bp_provides.append("Business Description")
    if bp.get("areasServed"):
        bp_provides.append("Service Areas")
    if bp.get("propertyTypes"):
        bp_provides.append("Property Types")
    profile_active = bool((bp.get("companyName") or "").strip()) and bool(bp_provides)

    sheets_lead_on = bool(crm.get("leadSheetUrl"))
    sheets_know_on = bool(crm.get("knowledgeSheetUrl"))
    uploads = s["ready"]
    uploads_on = uploads > 0

    # ---- Live read of the Knowledge Sheet (Properties/FAQs/Company Info) ----
    sheet = {}
    try:
        import sheets as gsheets
        sheet = gsheets.knowledge_counts(crm.get("knowledgeSheetUrl")) or {}
    except Exception:
        sheet = {}
    sheet_props = sheet.get("properties", 0)
    sheet_faqs = sheet.get("faqs", 0)

    # ---- Combined entity counts (uploads + sheet + profile) ----
    profile_locs = bp.get("areasServed") or []
    profile_types = bp.get("propertyTypes") or []
    locations = sorted(set(s["locations"]) | set(profile_locs) | set(sheet.get("locations", [])))
    types = sorted(set(s["types"]) | set(profile_types) | set(sheet.get("types", [])))
    properties = s["properties"] + sheet_props
    faqs = s["faqs"] + sheet_faqs
    price_mins = [x for x in [s["priceMin"], sheet.get("priceMin")] if x]
    price_maxs = [x for x in [s["priceMax"], sheet.get("priceMax")] if x]
    price_min = min(price_mins) if price_mins else None
    price_max = max(price_maxs) if price_maxs else None

    # ---- Dynamic knowledge-source count (Business Profile + Knowledge Sheet + Uploads) ----
    source_count = sum([profile_active, sheets_know_on, uploads_on])

    know_detail = "Not connected"
    if sheets_know_on:
        know_detail = f"{sheet_props} properties · {sheet_faqs} FAQs" if (sheet_props or sheet_faqs) else "Connected"

    sources = [
        {"key": "profile", "name": "Business Profile", "connected": profile_active,
         "provides": bp_provides, "detail": "Not set up yet" if not profile_active else ""},
        {"key": "knowsheet", "name": "Google Sheets (Knowledge)", "connected": sheets_know_on,
         "provides": ["Properties", "FAQs", "Company Info"] if sheets_know_on else [], "detail": know_detail},
        {"key": "uploads", "name": "Uploaded Files", "connected": uploads_on,
         "provides": [], "detail": f"{uploads} file{'' if uploads == 1 else 's'}"},
    ]

    # ---- Source attribution (prefer the source that actually has the data) ----
    attribution = {
        "locations": "Business Profile" if profile_locs else ("Knowledge Sheet" if sheet.get("locations") else ("Uploaded Files" if s["locations"] else None)),
        "types": "Business Profile" if profile_types else ("Knowledge Sheet" if sheet.get("types") else ("Uploaded Files" if s["types"] else None)),
        "faqs": "Knowledge Sheet" if sheet_faqs else ("Uploaded Files" if s["faqs"] else None),
        "properties": "Knowledge Sheet" if sheet_props else ("Uploaded Files" if s["properties"] else None),
        "price": "Knowledge Sheet" if sheet.get("priceMin") else ("Uploaded Files" if s["priceMin"] else None),
    }

    # ---- Knowledge Health + actionable recommendation ----
    checks = [
        {"label": "Business Profile", "have": profile_active},
        {"label": "Service Areas", "have": bool(locations)},
        {"label": "Property Types", "have": bool(types)},
        {"label": "Property Inventory", "have": properties > 0},
        {"label": "Pricing Information", "have": bool(price_min or price_max)},
        {"label": "FAQs", "have": faqs > 0},
    ]
    have = [c["label"] for c in checks if c["have"]]
    missing = [c["label"] for c in checks if not c["have"]]
    core_ok = profile_active and bool(locations) and bool(types)
    health = "Excellent" if not missing else ("Good" if core_ok else "Incomplete")

    if not missing:
        recommendation = "Aapki AI ke paas poori jaankari hai. Bas test karke live ho jaiye!"
    else:
        tips = []
        if "Property Inventory" in missing:
            tips.append("property inventory")
        if "FAQs" in missing:
            tips.append("FAQ")
        if "Pricing Information" in missing:
            tips.append("pricing")
        recommendation = (f"AI ke jawab behtar karne ke liye {', '.join(tips)} add karein "
                          f"(Knowledge Sheet ya file upload)." if tips
                          else "Business Profile poora bharein taaki AI sahi jaankari de sake.")

    return JSONResponse({
        "sources": sources,
        "sourceCount": source_count,
        "lastUpdated": s["lastUpdated"],
        "properties": properties, "faqs": faqs,
        "locations": locations, "types": types,
        "priceMin": price_min, "priceMax": price_max,
        "uploadCount": uploads,
        "sheetConnected": sheets_know_on, "leadSheetConnected": sheets_lead_on,
        "attribution": attribution,
        "health": {"status": health, "have": have, "missing": missing, "recommendation": recommendation},
        "companyName": bp.get("companyName"),
    })


@app.post("/api/knowledge/upload")
async def api_upload_knowledge(file: UploadFile = File(...)):
    data = await file.read()
    rec = knowledge_store.add_document(file.filename, data, kind="file")
    return JSONResponse(rec)


@app.post("/api/knowledge/text")
async def api_add_knowledge_text(title: str = Form(...), text: str = Form(...)):
    rec = knowledge_store.add_document(f"{title}.txt", text.encode("utf-8"), kind="text")
    return JSONResponse(rec)


@app.delete("/api/knowledge/{doc_id}")
async def api_delete_knowledge(doc_id: str):
    ok = knowledge_store.delete_document(doc_id)
    return JSONResponse({"ok": ok}, status_code=200 if ok else 404)


# ===================== AI SETUP: playground (test the AI) ================== #
@app.post("/api/playground")
async def api_playground(body: dict = Body(...)):
    """Run a single test message through the SAME prompt the live agent uses,
    STREAMING the reply so it feels instant. The knowledge sources used are
    returned up-front in the X-Sources-Used header."""
    import json as _json
    message = (body or {}).get("message", "").strip()
    history = (body or {}).get("history", [])
    if not message:
        return JSONResponse({"error": "empty message"}, status_code=400)

    from persona import build_system_prompt
    from openai import OpenAI
    client = OpenAI(api_key=os.getenv("OPENROUTER_API_KEY"), base_url="https://openrouter.ai/api/v1")
    msgs = [{"role": "system", "content": build_system_prompt()}]
    for h in history[-8:]:
        if h.get("role") in ("user", "assistant") and h.get("content"):
            msgs.append({"role": h["role"], "content": h["content"]})
    msgs.append({"role": "user", "content": message})

    # Knowledge sources used (cheap — sheet reads are cached).
    cfg = load_config()
    bp = cfg["businessProfile"]
    used = []
    if (bp.get("companyName") or "").strip() and (bp.get("areasServed") or bp.get("propertyTypes")):
        used.append("Business Profile")
    try:
        import sheets as gsheets
        kc = gsheets.knowledge_counts(cfg["crm"].get("knowledgeSheetUrl")) or {}
        if kc.get("properties"):
            used.append("Properties Sheet")
        if kc.get("faqs"):
            used.append("FAQs Sheet")
        if kc.get("hasCompanyInfo"):
            used.append("Company Info")
    except Exception:
        pass
    if knowledge_store.knowledge_summary()["ready"] > 0:
        used.append("Uploaded Files")

    def gen():
        try:
            stream = client.chat.completions.create(
                model=os.getenv("OPENROUTER_MODEL") or "openai/gpt-4o-mini",
                messages=msgs, temperature=0.4, max_tokens=120, stream=True,
            )
            for chunk in stream:
                delta = chunk.choices[0].delta.content if chunk.choices else None
                if delta:
                    yield delta
        except Exception as e:
            yield f"[error: {e}]"

    return StreamingResponse(gen(), media_type="text/plain; charset=utf-8",
                             headers={"X-Sources-Used": _json.dumps(used)})


@app.get("/api/sheets/status")
async def api_sheets_status():
    """Tells the UI whether the server is connected to Google, and which email
    the agency must share their sheets with."""
    try:
        import sheets as gsheets
        return JSONResponse({"configured": gsheets.is_configured(),
                             "serviceAccountEmail": gsheets.service_account_email()})
    except Exception as e:
        return JSONResponse({"configured": False, "serviceAccountEmail": "", "error": str(e)})


@app.post("/api/sheets/test")
async def api_sheets_test(body: dict = Body(...)):
    """Test a sheet link (used by the Connect page 'Test connection' buttons)."""
    import sheets as gsheets
    return JSONResponse(gsheets.check((body or {}).get("url", "")))


@app.get("/api/recordings/{name}")
async def api_recording(name: str):
    # Only allow safe filenames (no path traversal).
    if not re.fullmatch(r"[\w.-]+\.wav", name):
        return JSONResponse({"error": "invalid"}, status_code=400)
    path = os.path.join(_REC_DIR, name)
    if not os.path.exists(path):
        return JSONResponse({"error": "not found"}, status_code=404)
    return FileResponse(path, media_type="audio/wav")


@app.get("/api/calls")
async def api_calls():
    calls = load_calls()
    calls_sorted = sorted(calls, key=lambda r: r.get("started_at", ""), reverse=True)
    # Attach WhatsApp confirmation/reminder status to each call for the UI.
    try:
        import whatsapp_store
        walog = whatsapp_store.all_entries()
        for c in calls_sorted:
            c["whatsapp"] = walog.get(c.get("id"), {})
    except Exception:
        pass
    return JSONResponse({"stats": compute_stats(calls), "calls": calls_sorted})


@app.get("/api/whatsapp/status")
async def api_whatsapp_status():
    """Provider connection + aggregate WhatsApp metrics."""
    try:
        import whatsapp, whatsapp_store
        return JSONResponse({"configured": whatsapp.is_configured(), **whatsapp_store.stats()})
    except Exception as e:
        return JSONResponse({"configured": False, "error": str(e),
                             "confirmations_sent": 0, "reminders_sent": 0, "reminders_scheduled": 0})


# ===================== OUTBOUND DIALER / CAMPAIGN ========================== #
@app.get("/api/dialer/status")
async def api_dialer_status():
    import dialer_store
    return JSONResponse({"running": dialer_store.is_running(), **dialer_store.stats()})


@app.post("/api/dialer/add")
async def api_dialer_add(body: dict = Body(...)):
    import dialer_store
    leads = body.get("leads") or []
    added = dialer_store.add_leads(leads)
    return JSONResponse({"added": added, "running": dialer_store.is_running(), **dialer_store.stats()})


@app.post("/api/dialer/run")
async def api_dialer_run():
    import dialer_store
    dialer_store.set_running(True)
    return JSONResponse({"running": True, **dialer_store.stats()})


@app.post("/api/dialer/pause")
async def api_dialer_pause():
    import dialer_store
    dialer_store.set_running(False)
    return JSONResponse({"running": False, **dialer_store.stats()})


@app.post("/api/dialer/clear")
async def api_dialer_clear():
    import dialer_store
    removed = dialer_store.clear_finished()
    return JSONResponse({"removed": removed, **dialer_store.stats()})


def _reminder_worker():
    """Background loop: send any reminders whose time has arrived."""
    import time as _t
    import whatsapp, whatsapp_store
    while True:
        try:
            cfg = load_config()
            wa = cfg.get("whatsapp", {})
            maps = wa.get("mapsLink", "")
            tmpl = wa.get("reminderTemplate")
            lang = wa.get("templateLang") or "en_US"
            for cid, idx, entry in whatsapp_store.due_reminders():
                rem = entry["reminders"][idx]
                lead = entry.get("lead") or {"name": entry.get("name")}
                if tmpl:
                    res = whatsapp.send_template(entry.get("phone", ""), tmpl, lang,
                                                 whatsapp.reminder_params(lead, rem["type"]))
                else:
                    text = whatsapp.compose_reminder(lead, rem["type"], maps)
                    res = whatsapp.send(entry.get("phone", ""), text)
                whatsapp_store.mark_reminder(cid, idx, res["status"] if res["status"] in ("sent", "logged") else "skipped")
        except Exception:
            pass
        _t.sleep(60)


@app.on_event("startup")
def _start_reminder_worker():
    import threading
    threading.Thread(target=_reminder_worker, daemon=True).start()


@app.get("/", response_class=HTMLResponse)
async def index():
    return HTML_PAGE.replace("{{COMPANY}}", COMPANY_NAME)


HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{{COMPANY}} — Call Reports</title>
<style>
  :root{
    --bg:#f6f7fb; --card:#ffffff; --ink:#1f2430; --muted:#6b7280;
    --line:#e8eaf0; --brand:#4f46e5; --brand-soft:#eef0fe; --ok:#0f9d58;
    --shadow:0 1px 3px rgba(16,24,40,.06),0 1px 2px rgba(16,24,40,.04);
  }
  *{box-sizing:border-box}
  body{margin:0;font-family:'Segoe UI',system-ui,-apple-system,sans-serif;
    background:var(--bg);color:var(--ink);}
  header{background:#fff;border-bottom:1px solid var(--line);padding:18px 28px;
    display:flex;align-items:center;justify-content:space-between;position:sticky;top:0;z-index:5;}
  header h1{font-size:18px;margin:0;font-weight:650}
  header .sub{color:var(--muted);font-size:13px;margin-top:2px}
  .badge{background:var(--brand-soft);color:var(--brand);font-size:12px;font-weight:600;
    padding:6px 12px;border-radius:999px}
  .wrap{max-width:1100px;margin:24px auto;padding:0 20px}
  .cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:14px;margin-bottom:24px}
  .card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px;box-shadow:var(--shadow)}
  .card .label{color:var(--muted);font-size:12.5px;font-weight:600;text-transform:uppercase;letter-spacing:.03em}
  .card .value{font-size:26px;font-weight:700;margin-top:8px}
  .panel{background:var(--card);border:1px solid var(--line);border-radius:14px;box-shadow:var(--shadow);overflow:hidden}
  .panel .head{padding:16px 20px;border-bottom:1px solid var(--line);display:flex;justify-content:space-between;align-items:center}
  .panel .head h2{font-size:15px;margin:0;font-weight:650}
  button.refresh{background:var(--brand);color:#fff;border:0;border-radius:9px;padding:8px 14px;font-size:13px;font-weight:600;cursor:pointer}
  table{width:100%;border-collapse:collapse;font-size:14px}
  th{ text-align:left;color:var(--muted);font-weight:600;font-size:12px;text-transform:uppercase;letter-spacing:.03em;padding:12px 20px;border-bottom:1px solid var(--line)}
  td{padding:14px 20px;border-bottom:1px solid var(--line)}
  tr:last-child td{border-bottom:0}
  tr.call-row:hover{background:#fafbff;cursor:pointer}
  .pill{font-size:12px;font-weight:600;padding:3px 9px;border-radius:999px;background:#eef9f0;color:var(--ok)}
  .pill.gray{background:#f1f2f6;color:var(--muted)}
  .empty{padding:48px;text-align:center;color:var(--muted)}
  /* transcript modal */
  .overlay{position:fixed;inset:0;background:rgba(16,24,40,.45);display:none;align-items:center;justify-content:center;z-index:20;padding:20px}
  .overlay.open{display:flex}
  .modal{background:#fff;border-radius:16px;max-width:620px;width:100%;max-height:82vh;overflow:auto;box-shadow:0 20px 50px rgba(16,24,40,.25)}
  .modal .mhead{padding:18px 22px;border-bottom:1px solid var(--line);display:flex;justify-content:space-between;align-items:center;position:sticky;top:0;background:#fff}
  .modal .mhead h3{margin:0;font-size:16px}
  .modal .mbody{padding:18px 22px}
  .x{border:0;background:#f1f2f6;border-radius:8px;width:32px;height:32px;cursor:pointer;font-size:16px;color:var(--muted)}
  .msg{margin:0 0 12px;display:flex;gap:10px}
  .msg .who{font-weight:650;min-width:54px}
  .msg.caller .who{color:var(--brand)}
  .msg.priya .who{color:var(--ok)}
  .msg .txt{color:#374151}
  .muted{color:var(--muted)}
</style>
</head>
<body>
  <header>
    <div>
      <h1>{{COMPANY}}</h1>
      <div class="sub">AI Receptionist — Call Reports</div>
    </div>
    <span class="badge">Priya • Live</span>
  </header>

  <div class="wrap">
    <div class="cards" id="cards"></div>

    <div class="panel">
      <div class="head">
        <h2>Recent Calls</h2>
        <button class="refresh" onclick="load()">↻ Refresh</button>
      </div>
      <div id="tableArea"></div>
    </div>
  </div>

  <div class="overlay" id="overlay" onclick="if(event.target===this)closeModal()">
    <div class="modal">
      <div class="mhead"><h3 id="mTitle">Transcript</h3><button class="x" onclick="closeModal()">✕</button></div>
      <div class="mbody" id="mBody"></div>
    </div>
  </div>

<script>
let CALLS = [];

function fmtTime(iso){
  if(!iso) return "-";
  const d = new Date(iso);
  return d.toLocaleString('en-IN',{day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit'});
}
function fmtDur(s){ s=s||0; return Math.floor(s/60)+"m "+(s%60)+"s"; }

async function load(){
  const res = await fetch('/api/calls');
  const data = await res.json();
  CALLS = data.calls;
  renderCards(data.stats);
  renderTable(data.calls);
}

function renderCards(s){
  const cards = [
    ["Total Calls", s.total_calls],
    ["Today", s.today_calls],
    ["Total Minutes", s.total_minutes],
    ["Avg Duration", s.avg_duration],
    ["Leads Captured", s.leads_captured],
    ["Est. Cost (₹)", s.est_cost_inr],
  ];
  document.getElementById('cards').innerHTML = cards.map(c=>
    `<div class="card"><div class="label">${c[0]}</div><div class="value">${c[1]}</div></div>`
  ).join('');
}

function renderTable(calls){
  const area = document.getElementById('tableArea');
  if(!calls.length){ area.innerHTML = '<div class="empty">Abhi tak koi call nahi aayi. Jab call aayegi, yahan report dikhegi.</div>'; return; }
  let rows = calls.map((c,i)=>`
    <tr class="call-row" onclick="openModal(${i})">
      <td>${fmtTime(c.started_at)}</td>
      <td>${c.caller_name||'<span class="muted">—</span>'}</td>
      <td>${c.caller_phone?`<span class="pill">${c.caller_phone}</span>`:'<span class="pill gray">No number</span>'}</td>
      <td>${fmtDur(c.duration_seconds)}</td>
      <td>${c.num_turns}</td>
      <td>₹${c.est_cost_inr}</td>
      <td class="muted">View ›</td>
    </tr>`).join('');
  area.innerHTML = `<table><thead><tr>
      <th>Time</th><th>Caller</th><th>Phone</th><th>Duration</th><th>Turns</th><th>Cost</th><th></th>
    </tr></thead><tbody>${rows}</tbody></table>`;
}

function openModal(i){
  const c = CALLS[i];
  document.getElementById('mTitle').textContent =
    (c.caller_name||'Caller') + (c.caller_phone? ' • '+c.caller_phone : '');
  const body = (c.transcript||[]).map(m=>{
    const cls = m.speaker==='Priya'?'priya':'caller';
    return `<div class="msg ${cls}"><span class="who">${m.speaker}</span><span class="txt">${m.text}</span></div>`;
  }).join('') || '<div class="muted">No transcript.</div>';
  document.getElementById('mBody').innerHTML =
    `<div class="muted" style="margin-bottom:14px">${fmtTime(c.started_at)} · ${fmtDur(c.duration_seconds)} · ${c.end_reason||''}</div>` + body;
  document.getElementById('overlay').classList.add('open');
}
function closeModal(){ document.getElementById('overlay').classList.remove('open'); }

load();
setInterval(load, 15000); // auto-refresh every 15s
</script>
</body>
</html>"""


if __name__ == "__main__":
    print("📊 Dashboard: http://localhost:8080")
    uvicorn.run(app, host="0.0.0.0", port=8080, log_level="warning")
