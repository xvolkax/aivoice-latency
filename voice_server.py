"""
voice_server.py — outbound telephony server for Priya (Vobiz-native).

Flow:
  POST /start  -> calls Vobiz Call API (from=DID, to=lead, answer_url=/answer)
  POST /answer -> returns <Stream> XML pointing Vobiz at wss://PUBLIC_URL/ws
  WS  /ws      -> Vobiz streams μ-law 8k audio; we build a Pipecat
                  FastAPIWebsocketTransport + VobizFrameSerializer and run the
                  EXISTING run_bot() pipeline (STT/LLM/TTS + post-call chain).

Run:   .\.venv\Scripts\python.exe voice_server.py     (port 7860)
Expose: ngrok http 7860   ->  set PUBLIC_URL in .env to the https URL.

Reuses (unchanged): run_bot, extractor, call_store, sheets, whatsapp, persona.
Adds NO new infrastructure (no Daily/Asterisk/FreeSWITCH/RTP bridge/DB).
"""

import os
import time
import asyncio
import urllib.parse
from datetime import datetime, timezone, timedelta

import aiohttp
import uvicorn
from contextlib import asynccontextmanager
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query, Request, WebSocket
from fastapi.responses import HTMLResponse, JSONResponse
from loguru import logger

load_dotenv(override=True)

import dialer_store
import demo_guard
from call_store import load_calls

# Pre-load the heavy pipeline + telephony imports AT STARTUP (not during a call).
# The first call previously paid a ~7s blocking import cost while Vobiz's
# WebSocket was open, which stalled the event loop and dropped the call (1006).
from main import run_bot
from pipecat.serializers.vobiz import VobizFrameSerializer, parse_vobiz_start
from pipecat.transports.websocket.fastapi import (
    FastAPIWebsocketParams, FastAPIWebsocketTransport,
)
from pipecat.runner.types import WebSocketRunnerArguments
from pipecat.audio.vad.silero import SileroVADAnalyzer

VOBIZ_API = "https://api.vobiz.ai/api/v1"


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _public_host():
    """Return (host, protocol) from PUBLIC_URL (ngrok/cloud)."""
    pub = (os.getenv("PUBLIC_URL") or "").strip().rstrip("/")
    if not pub:
        raise RuntimeError("PUBLIC_URL not set — Vobiz can't reach this server. "
                           "Run ngrok and set PUBLIC_URL in .env.")
    if pub.startswith("https://"):
        return pub[len("https://"):], "https"
    if pub.startswith("http://"):
        return pub[len("http://"):], "http"
    return pub, "https"


async def make_vobiz_call(session, to_number: str, from_number: str, answer_url: str):
    """Originate an outbound call via Vobiz REST API. `from` = caller ID (the DID)."""
    auth_id = os.getenv("VOBIZ_AUTH_ID")
    auth_token = os.getenv("VOBIZ_AUTH_TOKEN")
    if not auth_id or not auth_token:
        raise RuntimeError("VOBIZ_AUTH_ID / VOBIZ_AUTH_TOKEN missing in .env")

    url = f"{VOBIZ_API}/Account/{auth_id}/Call/"
    headers = {"Content-Type": "application/json", "X-Auth-ID": auth_id, "X-Auth-Token": auth_token}
    data = {"to": to_number, "from": from_number, "answer_url": answer_url, "answer_method": "POST"}
    logger.info(f"☎️  Vobiz dial: from={from_number} to={to_number} answer_url={answer_url}")

    async with session.post(url, headers=headers, json=data) as r:
        text = await r.text()
        logger.info(f"Vobiz API {r.status}: {text}")
        if r.status not in (200, 201, 202):
            raise Exception(f"Vobiz API error ({r.status}): {text}")
        import json as _j
        return _j.loads(text)


# --------------------------------------------------------------------------- #
# App
# --------------------------------------------------------------------------- #
@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.session = aiohttp.ClientSession()
    app.state.last_ws_connect = 0.0        # monotonic ts of last answered call (WS)
    # Warm up the Silero VAD model so the FIRST call doesn't block loading it.
    try:
        logger.info("Warming up Silero VAD model…")
        SileroVADAnalyzer()
        logger.info("✅ VAD warm. Server ready for calls.")
    except Exception as e:
        logger.warning(f"VAD warmup skipped: {e}")
    dispatcher_task = asyncio.create_task(_dialer_loop(app))
    yield
    dispatcher_task.cancel()
    await app.state.session.close()


app = FastAPI(lifespan=lifespan)


@app.post("/start")
async def start_call(request: Request):
    """Trigger an outbound AI call. Body: {to: '+91...', from: '+91...'(optional)}."""
    body = await request.json()
    to_number = str(body.get("to") or body.get("phone_number") or "").strip()
    if not to_number:
        raise HTTPException(400, "Missing 'to' phone number")
    from_number = (body.get("from") or os.getenv("VOBIZ_PHONE_NUMBER") or "").strip()
    if not from_number:
        raise HTTPException(400, "No caller ID — set VOBIZ_PHONE_NUMBER or pass 'from'")

    host, protocol = _public_host()
    answer_url = f"{protocol}://{host}/answer?direction=outbound"
    try:
        result = await make_vobiz_call(request.app.state.session, to_number, from_number, answer_url)
    except Exception as e:
        raise HTTPException(500, f"Failed to initiate call: {e}")
    return JSONResponse({"status": "call_initiated", "to": to_number, "from": from_number,
                         "vobiz": result})


@app.api_route("/answer", methods=["GET", "POST"])
async def answer(request: Request, CallUUID: str = Query(None)):
    """Vobiz fetches this when the call connects → tell it to open the media stream.

    This is the EXACT format the official Vobiz-X-Pipecat repo uses: a bare
    `<Stream bidirectional="true" audioTrack="inbound" ...>` whose TEXT content
    is the wss URL. It IS bidirectional — Vobiz forwards the caller's audio to
    us AND plays back the audio we send (our `playAudio` events). The wire
    format (μ-law 8k) is negotiated via the `start` event.

    NOTE: Do NOT switch to `<Connect><Stream url=.../>` — Vobiz does not open
    the WebSocket for that form (the docs page is misleading; the repo is the
    source of truth).
    """
    host, _ = _public_host()
    # Parse caller (From) and called (To) numbers from the Vobiz webhook —
    # form params on POST, falling back to query string.
    params = {}
    try:
        if request.method == "POST":
            params = dict(await request.form())
    except Exception:
        params = {}
    for k, v in request.query_params.items():
        params.setdefault(k, v)
    from_number = (params.get("From") or params.get("from") or "").strip()
    to_number = (params.get("To") or params.get("to") or "").strip()

    # direction flows /answer -> /ws so the pipeline knows whether to greet
    # first (inbound: caller dialed us) or wait for the caller (outbound: we
    # dialed them). Outbound answer_urls carry ?direction=outbound; inbound
    # (Vobiz Application answer URL) has no param, so default to inbound.
    direction = (params.get("direction") or "inbound").strip()

    # ---- Abuse / cost guard for the PUBLIC live-demo line (inbound only) ----
    # Enforced BEFORE the AI pipeline starts, so blocked calls cost nothing.
    demo = False
    if direction == "inbound" and demo_guard.should_guard(to_number):
        demo = True
        allowed, reason, msg = demo_guard.check_and_record_attempt(from_number)
        if not allowed:
            logger.info(f"📵 /answer demo blocked ({reason}) for {from_number or 'unknown'}")
            block_xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
                         f'<Response>\n  <Speak>{msg}</Speak>\n  <Hangup/>\n</Response>')
            return HTMLResponse(content=block_xml, media_type="application/xml")

    ws_url = f"wss://{host}/ws?direction={direction}"
    if demo:
        import urllib.parse as _up
        ws_url += "&demo=1&caller=" + _up.quote(from_number)
    encoding = os.getenv("VOBIZ_ENCODING", "audio/x-mulaw")
    rate = os.getenv("VOBIZ_SAMPLE_RATE", "8000")
    # '&' must be XML-escaped inside the <Stream> text; Vobiz un-escapes it back
    # to a real query string before opening the WebSocket.
    ws_url_xml = ws_url.replace("&", "&amp;")
    xml = (f'<?xml version="1.0" encoding="UTF-8"?>\n'
           f'<Response>\n'
           f'  <Stream bidirectional="true" audioTrack="inbound" '
           f'contentType="{encoding};rate={rate}" keepCallAlive="true">{ws_url_xml}</Stream>\n'
           f'</Response>')
    logger.info(f"📄 /answer XML → bidirectional Stream to {ws_url}")
    return HTMLResponse(content=xml, media_type="application/xml")


@app.api_route("/recording-ready", methods=["GET", "POST"])
async def recording_ready(request: Request):
    return HTMLResponse(content="<Response></Response>", media_type="application/xml")


@app.api_route("/transfer", methods=["GET", "POST"])
async def transfer(request: Request):
    """Vobiz fetches this when the bot forwards the call → dial the human agent.

    Triggered by the bot's `transfer_to_human` tool, which calls the Vobiz
    Transfer API with this URL as the new XML for the caller's leg. The agent
    number comes from the dashboard (Call Routing → forwardingNumber), falling
    back to the TRANSFER_AGENT_NUMBER env var.
    """
    agent = ""
    try:
        from config_store import forwarding_number
        agent = forwarding_number()
    except Exception:
        agent = ""
    if not agent:
        # No agent configured — just hang up gracefully.
        xml = '<?xml version="1.0" encoding="UTF-8"?>\n<Response></Response>'
        return HTMLResponse(content=xml, media_type="application/xml")
    # Vobiz XML wants raw digits WITHOUT a leading '+' and a nested <Number>
    # element (see docs.vobiz.ai/xml/dial). Passing "+91..." as <Dial> text
    # shorthand does NOT route — that's why the transfer API returned 202 but
    # the agent's phone never rang.
    agent_digits = agent.lstrip("+")
    caller_id = (os.getenv("VOBIZ_PHONE_NUMBER") or "").strip().lstrip("+")
    caller_attr = f' callerId="{caller_id}"' if caller_id else ""
    pub = (os.getenv("PUBLIC_URL") or "").strip().rstrip("/")
    if pub and not pub.startswith("http"):
        pub = "https://" + pub
    action_attr = f' action="{pub}/dial-status" method="POST"' if pub else ""
    xml = (f'<?xml version="1.0" encoding="UTF-8"?>\n'
           f'<Response>\n'
           f'  <Dial timeout="30"{caller_attr}{action_attr}>\n'
           f'    <Number>{agent_digits}</Number>\n'
           f'  </Dial>\n'
           f'</Response>')
    logger.info(f"📞➡️  /transfer XML → dialing human agent {agent_digits} (callerId={caller_id or 'default'})")
    return HTMLResponse(content=xml, media_type="application/xml")


@app.api_route("/dial-status", methods=["GET", "POST"])
async def dial_status(request: Request):
    """Vobiz posts the Dial outcome here after a transfer attempt.

    Lets us see WHY a transfer didn't connect (DialStatus=busy/no-answer/failed/
    timeout, plus the B-leg hangup cause) instead of guessing.
    """
    try:
        if request.method == "POST":
            data = dict(await request.form())
        else:
            data = dict(request.query_params)
    except Exception:
        data = {}
    logger.info(
        f"📞➡️  Dial result: DialStatus={data.get('DialStatus')} "
        f"ring={data.get('DialRingStatus')} hangupCause={data.get('DialHangupCause')} "
        f"bLeg={data.get('DialBLegUUID')}"
    )
    return HTMLResponse(
        content='<?xml version="1.0" encoding="UTF-8"?>\n<Response></Response>',
        media_type="application/xml",
    )


@app.websocket("/ws")
async def ws(websocket: WebSocket):
    """Vobiz media stream → existing Pipecat pipeline via VobizFrameSerializer."""
    await websocket.accept()
    app.state.last_ws_connect = time.monotonic()   # call was answered (dialer uses this)
    logger.info("🔌 Vobiz WebSocket connected")
    try:
        # Read Vobiz 'start' event to learn stream/call IDs + negotiated wire format.
        parsed = await parse_vobiz_start(websocket)
        logger.info(f"Vobiz start: call={parsed.get('call_id')} stream={parsed.get('stream_id')} "
                    f"fmt=({parsed.get('encoding')}, {parsed.get('sample_rate')})")

        serializer = VobizFrameSerializer(
            stream_id=parsed["stream_id"],
            call_id=parsed.get("call_id"),
            auth_id=os.getenv("VOBIZ_AUTH_ID", ""),
            auth_token=os.getenv("VOBIZ_AUTH_TOKEN", ""),
            params=VobizFrameSerializer.InputParams(
                vobiz_sample_rate=parsed.get("sample_rate") or 8000,
                encoding=parsed.get("encoding") or "audio/x-mulaw",
                auto_hang_up=True,
            ),
        )

        transport = FastAPIWebsocketTransport(
            websocket=websocket,
            params=FastAPIWebsocketParams(
                audio_in_enabled=True,
                audio_out_enabled=True,
                add_wav_header=False,        # CRITICAL for telephony
                serializer=serializer,
            ),
        )

        runner_args = WebSocketRunnerArguments(websocket=websocket)
        runner_args.handle_sigint = False

        direction = (websocket.query_params.get("direction") or "inbound").strip()
        is_inbound = direction == "inbound"
        is_demo = websocket.query_params.get("demo") == "1"
        demo_caller = websocket.query_params.get("caller") or ""
        await run_bot(transport, runner_args, telephony=True,
                      call_id=parsed.get("call_id"), inbound=is_inbound,
                      demo=is_demo, demo_caller=demo_caller)
        logger.info("✅ Call pipeline finished")
    except Exception as e:
        import traceback
        logger.error(f"WS error: {e}\n{traceback.format_exc()}")
        try:
            await websocket.close()
        except Exception:
            pass


# --------------------------------------------------------------------------- #
# Outbound dialer — sequential batch calling with retry + call-time window.
# One call at a time (safe for a single DID + avoids spam-flagging). Outcomes
# are read back from call_store (the newest record after we dial = this call).
# --------------------------------------------------------------------------- #
def _within_call_window() -> bool:
    """True if the current IST time is inside the allowed calling hours."""
    start = int(os.getenv("DIALER_START_HOUR", "9"))
    end = int(os.getenv("DIALER_END_HOUR", "21"))
    ist = datetime.now(timezone(timedelta(hours=5, minutes=30)))
    return start <= ist.hour < end


def _classify_outcome(rec: dict):
    """(success, outcome) from a saved call record — decides done vs retry."""
    reason = rec.get("end_reason", "") or ""
    dur = rec.get("duration_seconds", 0) or 0
    turns = rec.get("num_turns", 0) or 0
    if reason == "conversation complete" or reason == "max duration" or turns >= 4:
        return True, "conversation complete"
    if reason == "voicemail":
        return False, "voicemail"
    if reason == "idle timeout":
        return False, "idle timeout"
    if reason == "client disconnected":
        if dur >= 15 and turns >= 2:
            return True, "conversation complete"   # they genuinely talked
        return False, "short"
    return False, "default"


async def _dial_and_wait(app: FastAPI, job: dict):
    """Place one call and block until we can classify its outcome, then record it."""
    phone = job["phone"]
    existing = {c["id"] for c in load_calls()}
    t0 = time.monotonic()
    try:
        host, protocol = _public_host()
        answer_url = f"{protocol}://{host}/answer?direction=outbound"
        from_number = os.getenv("VOBIZ_PHONE_NUMBER", "").strip()
        await make_vobiz_call(app.state.session, phone, from_number, answer_url)
    except Exception as e:
        logger.warning(f"📇 Dialer: failed to place call to {phone}: {e}")
        dialer_store.record_outcome(phone, "failed", False)
        return

    dialer_store.mark_calling(phone)
    answer_wait = float(os.getenv("DIALER_ANSWER_WAIT", "45"))
    max_wait = float(os.getenv("DIALER_MAX_CALL_WAIT", "360"))
    answered = False

    while time.monotonic() - t0 < max_wait:
        await asyncio.sleep(3)
        new = [c for c in load_calls() if c["id"] not in existing]
        if new:  # call answered AND finished (record saved on hang-up)
            success, outcome = _classify_outcome(new[-1])
            dialer_store.record_outcome(phone, outcome, success)
            logger.info(f"📇 Dialer outcome {phone}: {outcome} (success={success})")
            return
        if app.state.last_ws_connect >= t0:
            answered = True   # WS connected after we dialed -> live call in progress
        if not answered and (time.monotonic() - t0) > answer_wait:
            dialer_store.record_outcome(phone, "no_answer", False)
            logger.info(f"📇 Dialer outcome {phone}: no_answer")
            return
    # Safety: waited too long without a saved record.
    dialer_store.record_outcome(phone, "default", False)
    logger.info(f"📇 Dialer outcome {phone}: timed_out")


async def _dialer_loop(app: FastAPI):
    """Background dispatcher: dials due leads one-at-a-time while running + in window."""
    gap = float(os.getenv("DIALER_INTER_CALL_GAP", "8"))
    logger.info("📇 Dialer dispatcher started (paused; POST /dialer/run to begin)")
    while True:
        try:
            if not dialer_store.is_running():
                await asyncio.sleep(3)
                continue
            if not _within_call_window():
                await asyncio.sleep(60)
                continue
            job = dialer_store.next_due()
            if not job:
                await asyncio.sleep(5)
                continue
            logger.info(f"📇 Dialer: calling {job['phone']} (attempt {job['attempts'] + 1})")
            await _dial_and_wait(app, job)
            await asyncio.sleep(gap)
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.warning(f"📇 Dialer loop error: {e}")
            await asyncio.sleep(5)


@app.post("/dialer/add")
async def dialer_add(request: Request):
    """Add leads to the queue. Body: {"leads": [{"phone": "+91...", "name": "..."}]}."""
    body = await request.json()
    leads = body.get("leads") or []
    added = dialer_store.add_leads(leads)
    return JSONResponse({"added": added, **dialer_store.stats()})


@app.post("/dialer/run")
async def dialer_run(request: Request):
    dialer_store.set_running(True)
    logger.info("📇 Dialer: RUN")
    return JSONResponse({"running": True, "in_window": _within_call_window(), **dialer_store.stats()})


@app.post("/dialer/pause")
async def dialer_pause(request: Request):
    dialer_store.set_running(False)
    logger.info("📇 Dialer: PAUSED")
    return JSONResponse({"running": False, **dialer_store.stats()})


@app.get("/dialer/status")
async def dialer_status(request: Request):
    return JSONResponse({"running": dialer_store.is_running(),
                         "in_window": _within_call_window(), **dialer_store.stats()})


@app.post("/dialer/clear")
async def dialer_clear(request: Request):
    removed = dialer_store.clear_finished()
    return JSONResponse({"removed": removed, **dialer_store.stats()})


@app.get("/demo/stats")
async def demo_stats(request: Request):
    """Admin-only analytics for the live-demo line. Requires header
    'X-Admin-Key: <ADMIN_API_KEY>'. Returns 401 otherwise (safe-by-default:
    if ADMIN_API_KEY is unset, access is denied)."""
    import hmac
    admin_key = (os.getenv("ADMIN_API_KEY") or "").strip()
    provided = request.headers.get("X-Admin-Key", "")
    if not admin_key or not hmac.compare_digest(provided, admin_key):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    return JSONResponse(demo_guard.stats())


if __name__ == "__main__":
    port = int(os.getenv("VOICE_PORT", "7860"))
    print(f"📞 Priya outbound voice server: http://localhost:{port}")
    print("   1) ngrok http", port, " 2) set PUBLIC_URL in .env  3) POST /start {to, from}")
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="info")
