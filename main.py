#
# Priya — a real-time Hinglish voice AI receptionist built on Pipecat.
#
# Stack:
#   Transport : Daily (WebRTC)  -> easy shareable web-link testing
#               (also runs on a local SmallWebRTC server with zero extra keys)
#   VAD       : Silero          -> noise-robust barge-in detection
#   STT       : Deepgram        -> fast streaming transcription (Hinglish via "multi")
#   LLM       : Groq            -> llama-3.1-8b-instant (ultra low latency)
#   TTS       : Cartesia        -> low-latency conversational voice
#
# Run it:
#   uv run main.py                 # local web UI at http://localhost:7860 (SmallWebRTC, no Daily key needed)
#   uv run main.py -t daily        # creates a Daily room and prints a shareable join URL
#
# For real PHONE calls (PSTN) instead of a web link, swap the transport for a
# telephony serializer (Twilio/Telnyx/Plivo). See the note near `bot()` below.
#

import asyncio
import os
import sys
import time
from datetime import datetime

# Windows consoles default to cp1252, which can't encode emoji or Devanagari.
# Force UTF-8 so startup logs and the Hinglish transcript print correctly.
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

from dotenv import load_dotenv
from loguru import logger

# Persist DEBUG logs to a file so we can diagnose calls after the fact.
logger.add("priya.log", level="DEBUG", rotation="5 MB", encoding="utf-8")

print("🚀 Starting Priya (Hinglish voice agent)...")
print("⏳ Loading models and imports (first run downloads the Silero VAD model)\n")

from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.audio.vad.vad_analyzer import VADParams
from pipecat.frames.frames import (
    BotStartedSpeakingFrame,
    BotStoppedSpeakingFrame,
    Frame,
    InterruptionFrame,
    LLMFullResponseEndFrame,
    LLMFullResponseStartFrame,
    LLMRunFrame,
    LLMTextFrame,
    TTSSpeakFrame,
    TranscriptionFrame,
    UserStartedSpeakingFrame,
    UserStoppedSpeakingFrame,
)
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.runner import PipelineRunner
from pipecat.pipeline.task import PipelineParams, PipelineTask
from pipecat.processors.audio.audio_buffer_processor import AudioBufferProcessor
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.adapters.schemas.function_schema import FunctionSchema
from pipecat.adapters.schemas.tools_schema import ToolsSchema
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.runner.types import RunnerArguments
from pipecat.runner.utils import create_transport
from pipecat.services.cartesia.tts import CartesiaTTSService
from pipecat.services.deepgram.stt import DeepgramSTTService
from pipecat.services.elevenlabs.tts import ElevenLabsTTSService
from pipecat.services.google.llm import GoogleLLMService, GoogleThinkingConfig
from pipecat.services.groq.llm import GroqLLMService
from pipecat.services.openrouter.llm import OpenRouterLLMService
from pipecat.services.openai.llm import OpenAILLMService
from pipecat.services.sarvam.stt import SarvamSTTService
from pipecat.services.sarvam.tts import SarvamTTSService
from pipecat.services.google.gemini_live.llm import GeminiLiveLLMService
from google.genai.types import ThinkingConfig as GeminiThinkingConfig
from pipecat.transcriptions.language import Language
from pipecat.transports.base_transport import BaseTransport, TransportParams

# NOTE: `DailyParams` is imported lazily inside bot() because the `daily-python`
# SDK has no Windows wheels. This keeps the bot runnable on Windows via the
# SmallWebRTC transport while still supporting Daily on Linux/macOS.

load_dotenv(override=True)

# --------------------------------------------------------------------------- #
# Persona — defined in persona.py (edit that file to customise the agent)
# --------------------------------------------------------------------------- #
from persona import build_system_prompt, build_greeting, build_greeting_text
from call_store import save_call

# Short, natural Hinglish backchannels — spoken the instant the LLM takes a beat,
# so the caller hears a human-like acknowledgement ("ji", "hmm") with no dead gap.
FILLER_PHRASES = ["Ji...", "Hmm...", "Achha...", "Ek second..."]


# --------------------------------------------------------------------------- #
# FillerProcessor
#
# Placed between the LLM and the TTS. When the user stops speaking we start a
# short timer; if the LLM has not begun responding before the timer fires, we
# inject a filler ("Ek second...") so the caller knows Priya is still there.
# Any sign that the bot is about to talk -- or that the user barged in again --
# cancels the pending filler.
# --------------------------------------------------------------------------- #
class FillerProcessor(FrameProcessor):
    def __init__(self, phrases, threshold_secs: float = 1.1):
        super().__init__()
        self._phrases = phrases
        self._threshold = threshold_secs
        self._task = None
        self._idx = 0

    async def _cancel_pending(self):
        if self._task and not self._task.done():
            await self.cancel_task(self._task)
        self._task = None

    async def _emit_filler(self):
        try:
            await asyncio.sleep(self._threshold)
            phrase = self._phrases[self._idx % len(self._phrases)]
            self._idx += 1
            logger.debug(f"LLM is slow -> injecting filler: {phrase!r}")
            await self.push_frame(TTSSpeakFrame(phrase))
        except asyncio.CancelledError:
            pass

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)

        if isinstance(frame, UserStoppedSpeakingFrame):
            # Caller finished a turn -> arm the "thinking" timer.
            await self._cancel_pending()
            self._task = self.create_task(self._emit_filler())
        elif isinstance(
            frame,
            (
                LLMFullResponseStartFrame,  # real answer is starting
                InterruptionFrame,          # barge-in happened
                UserStartedSpeakingFrame,   # caller talking again
            ),
        ):
            await self._cancel_pending()

        await self.push_frame(frame, direction)


# --------------------------------------------------------------------------- #
# ContextTrimmer
#
# Keeps the LLM context from growing unbounded over a long call. After each bot
# turn (between turns, so it's safe), trims history to the system prompt(s) plus
# the most recent N messages. Smaller context = lower, stable LLM latency + cost.
# --------------------------------------------------------------------------- #
class ContextTrimmer(FrameProcessor):
    """Keeps the LLM context small for low latency, while preserving a full,
    untrimmed transcript in `full_log` so call-end extraction sees the WHOLE
    conversation (budget/location/etc. are often said early and would otherwise
    be trimmed away before we read the context)."""

    def __init__(self, context: LLMContext, full_log: list, keep_last: int = 16):
        super().__init__()
        self._context = context
        self._keep = keep_last
        self._full = full_log
        self._seen = set()

    @staticmethod
    def _role(msg):
        return msg.get("role") if isinstance(msg, dict) else getattr(msg, "role", None)

    @staticmethod
    def _text(msg):
        content = msg.get("content") if isinstance(msg, dict) else getattr(msg, "content", None)
        if isinstance(content, list):
            content = " ".join(p.get("text", "") for p in content if isinstance(p, dict)).strip()
        return content

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        if isinstance(frame, BotStoppedSpeakingFrame):
            msgs = self._context.get_messages()
            # 1) Record any new user/assistant turns into the append-only full log
            #    BEFORE trimming, so nothing is ever lost to the trimmer.
            for m in msgs:
                role = self._role(m)
                if role not in ("user", "assistant"):
                    continue
                content = self._text(m)
                if not content:
                    continue
                key = (role, content)
                if key not in self._seen:
                    self._seen.add(key)
                    self._full.append({"role": role, "content": content})
            # 2) Trim the live context to keep LLM latency low.
            if len(msgs) > self._keep + 2:
                system = [m for m in msgs if self._role(m) == "system"]
                rest = [m for m in msgs if self._role(m) != "system"]
                self._context.set_messages(system + rest[-self._keep:])
        await self.push_frame(frame, direction)


# --------------------------------------------------------------------------- #
# EndCallProcessor — decides WHEN to hang up (industry best-practice combo):
#   1. PRIMARY  : the LLM calls the `end_call` tool -> arm() (handles any phrasing)
#   2. BACKUP   : a closing farewell phrase in Priya's reply -> arm
#   3. Once armed AND Priya has finished speaking her goodbye -> end the call
#      (save record + hang up the Vobiz line via the CancelFrame task.cancel emits)
# It also tracks the last user-speech time so an idle-timeout guard can fire.
# Placed after transport.output() so it never blocks outgoing audio.
# --------------------------------------------------------------------------- #
GOODBYE_MARKERS = (
    "din shubh", "shubh ho", "shubh din",
    "alvida", "khuda hafiz", "good bye", "goodbye", "bye bye",
)


class EndCallProcessor(FrameProcessor):
    def __init__(self, grace_secs: float = 1.0):
        super().__init__()
        self._buf = ""
        self._armed = False
        self._grace = grace_secs
        self.on_complete = None       # async callable, wired after _end_call is defined
        self.last_user_ts = time.monotonic()
        self.bot_speaking = False
        self.user_turns = 0           # count of real caller turns (for re-engagement reset)

    def arm(self):
        """Request end-of-call; fires once Priya finishes her current line."""
        self._armed = True

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        if isinstance(frame, UserStartedSpeakingFrame):
            self.last_user_ts = time.monotonic()
            self.user_turns += 1
        elif isinstance(frame, BotStartedSpeakingFrame):
            self.bot_speaking = True
        elif isinstance(frame, LLMTextFrame):
            self._buf += (frame.text or "")
        elif isinstance(frame, LLMFullResponseEndFrame):
            text = self._buf.lower()
            self._buf = ""
            if any(m in text for m in GOODBYE_MARKERS):
                self._armed = True
                logger.info("👋 Closing farewell detected — will hang up after Priya finishes")
        elif isinstance(frame, BotStoppedSpeakingFrame):
            self.bot_speaking = False
            self.last_user_ts = time.monotonic()  # reset idle timer after bot's turn
            if self._armed:
                self._armed = False
                self.create_task(self._finish())
        await self.push_frame(frame, direction)

    async def _finish(self):
        await asyncio.sleep(self._grace)  # let the last audio flush to the caller
        if self.on_complete:
            await self.on_complete()


# --------------------------------------------------------------------------- #
# VoicemailDetector — Answering-Machine / carrier-announcement detection tuned
# for INDIAN outbound calls. Personal voicemail is rare here; what you actually
# hit is carrier IVR ("switched off", "not reachable", "out of coverage",
# "number does not exist") or an automated greeting. We inspect only the FIRST
# couple of caller "utterances" (which, on a machine, are the greeting/IVR) and
# flag it if a strong machine marker appears OR the opening is a long monologue
# (humans open with a short "hello", machines play a long message). On detection
# the call is ended (reason "voicemail") so the number can be retried later —
# instead of Priya talking to a machine and burning minutes.
# Placed right after STT so it reads raw transcripts before aggregation.
# --------------------------------------------------------------------------- #
VOICEMAIL_MARKERS = (
    # English / Indian carrier + voicemail
    "leave a message", "leave your message", "after the beep", "after the tone",
    "record your message", "please leave", "voicemail", "voice mail",
    "not available to take", "unable to take your call", "the person you are calling",
    "currently switched off", "switched off", "not reachable", "out of coverage",
    "coverage area", "call could not be completed", "number you have dialed",
    "number you are trying to call", "does not exist", "temporarily out of service",
    "please try again later", "call barred", "not in service",
    # Hindi / Devanagari carrier + voicemail
    "स्विच ऑफ", "कवरेज", "उपलब्ध नहीं", "नहीं पहुँच", "संदेश छोड़", "जिस नंबर",
    "बाद में प्रयास", "सेवा क्षेत्र", "व्यस्त है", "संपर्क नहीं हो",
)


class VoicemailDetector(FrameProcessor):
    def __init__(self, max_utterances: int = 2, min_monologue_words: int = 28):
        super().__init__()
        self._seen = 0
        self._done = False
        self._max = max_utterances
        self._min_words = min_monologue_words
        self.on_detected = None  # async callable

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        if not self._done and isinstance(frame, TranscriptionFrame):
            text = (frame.text or "").strip()
            if text:
                self._seen += 1
                low = text.lower()
                strong_marker = any(m in low for m in VOICEMAIL_MARKERS)
                long_monologue = len(text.split()) >= self._min_words
                if strong_marker or long_monologue:
                    self._done = True
                    logger.info(f"📼 Voicemail/machine detected ({'marker' if strong_marker else 'monologue'}): {text[:70]!r}")
                    if self.on_detected:
                        self.create_task(self._fire())
                elif self._seen >= self._max:
                    # Two real, short human utterances -> it's a live conversation.
                    self._done = True
        await self.push_frame(frame, direction)

    async def _fire(self):
        if self.on_detected:
            await self.on_detected()


async def run_bot(transport: BaseTransport, runner_args: RunnerArguments, telephony: bool = False, call_id: str | None = None, inbound: bool = False, demo: bool = False, demo_caller: str = ""):
    logger.info(f"Starting Priya pipeline (telephony={telephony}, inbound={inbound}, demo={demo})")

    # Resolve the human-transfer number (dashboard Call Routing → forwardingNumber,
    # else TRANSFER_AGENT_NUMBER env), normalized to E.164 so bare 10-digit
    # numbers still dial. This decides whether Priya can ACTUALLY forward a call —
    # so we tell her the truth in the prompt and never promise a transfer we
    # can't perform.
    transfer_on = True
    try:
        from config_store import load_config, forwarding_number
        transfer_on = (load_config().get("callRouting") or {}).get("transferOnUnknown", True)
        agent_number = forwarding_number()
    except Exception:
        agent_number = (os.getenv("TRANSFER_AGENT_NUMBER") or "").replace(" ", "").strip()
    transfer_available = bool(telephony and call_id and agent_number and transfer_on)

    # Rebuild the prompt + greeting from the latest AI Setup config every call,
    # so dashboard edits take effect without restarting the bot.
    system_prompt = build_system_prompt(transfer_available=transfer_available)
    greeting_instruction = build_greeting()
    # Visibility: log prompt size + KB status every call so we can confirm
    # (in the journal) whether the knowledge base is actually loaded.
    logger.info(
        f"📏 System prompt: ~{len(system_prompt)//4} tokens "
        f"(KB_ENABLED={os.getenv('KB_ENABLED', 'true')}, chars={len(system_prompt)})"
    )

    # PIPELINE_MODE=s2s -> route audio through ONE Gemini Live realtime model
    # (STT+LLM+TTS combined; lower latency + cost). Default "cascaded" keeps the
    # proven Sarvam-STT + OpenRouter-LLM + Cartesia-TTS stack as fallback.
    s2s = (os.getenv("PIPELINE_MODE") or "cascaded").lower() == "s2s"

    # --- STT: switchable via STT_PROVIDER env (deepgram | sarvam) -----------
    stt_provider = (os.getenv("STT_PROVIDER") or "deepgram").lower()
    if stt_provider == "sarvam":
        # Sarvam STT over WebSocket streaming. Model is switchable via
        # SARVAM_STT_MODEL:
        #   saarika:v2.5 -> dedicated real-time ASR, "Fast mode" ~150ms TTFT (DEFAULT)
        #   saaras:v3    -> speech-translation family (heavier, higher latency)
        # saarika gives the same Sarvam Hindi/Hinglish quality but much lower
        # latency than saaras:v3, and avoids the occasional multi-second spikes.
        sarvam_stt_model = os.getenv("SARVAM_STT_MODEL") or "saarika:v2.5"
        stt_kwargs = dict(
            api_key=os.getenv("SARVAM_API_KEY"),
            settings=SarvamSTTService.Settings(model=sarvam_stt_model, language="hi-IN"),
        )
        # Only the saaras family accepts a `mode` (transcribe/codemix/...).
        # saarika is pure ASR and rejects `mode`.
        if sarvam_stt_model.startswith("saaras"):
            stt_kwargs["mode"] = "codemix"
        stt = SarvamSTTService(**stt_kwargs)
        logger.info(f"STT: Sarvam {sarvam_stt_model} (hi-IN, streaming)")
    else:
        # Deepgram nova-3: true real-time streaming with interim results +
        # low endpointing -> transcript finalizes fast after you stop talking.
        # language="multi" handles Hindi+English code-switching.
        stt = DeepgramSTTService(
            api_key=os.getenv("DEEPGRAM_API_KEY"),
            settings=DeepgramSTTService.Settings(
                model="nova-3-general",
                language="multi",
                smart_format=True,
                interim_results=True,
                endpointing=300,       # ms of silence to finalize -> snappy
                utterance_end_ms=1000,
            ),
        )
        logger.info("STT: Deepgram nova-3 (multi, endpointing=300ms)")

    # --- TTS: switchable via TTS_PROVIDER env (elevenlabs | sarvam | cartesia)
    tts_provider = (os.getenv("TTS_PROVIDER") or "sarvam").lower()
    if tts_provider == "elevenlabs":
        # ElevenLabs — most natural/expressive. "Monika Sogam" = Hindi female voice.
        # eleven_turbo_v2_5: low latency + multilingual (Hindi).
        tts = ElevenLabsTTSService(
            api_key=os.getenv("ELEVENLABS_API_KEY"),
            settings=ElevenLabsTTSService.Settings(
                voice=os.getenv("ELEVENLABS_VOICE_ID") or "1qEiC6qsybMkmnNdVMbK",
                model=os.getenv("ELEVENLABS_MODEL") or "eleven_turbo_v2_5",
                language="hi",
            ),
        )
        logger.info("TTS: ElevenLabs (Monika Sogam, Hindi)")
    elif tts_provider == "cartesia":
        tts = CartesiaTTSService(
            api_key=os.getenv("CARTESIA_API_KEY"),
            settings=CartesiaTTSService.Settings(
                voice=os.getenv("CARTESIA_VOICE_ID") or "95d51f79-c397-46f9-b49a-23763d3eaa2d",
                model="sonic-3.5",
                language="hi",
            ),
        )
        logger.info("TTS: Cartesia")
    else:
        # Sarvam Bulbul — native Hindi female voice, India-hosted.
        # v3 = ₹30/10K chars (expressive). v2 = ₹15/10K chars (half cost, still good).
        # v2 female voices: anushka, manisha, vidya, arya. v3: ritu, priya, neha, etc.
        sarvam_model = os.getenv("SARVAM_TTS_MODEL") or "bulbul:v3"
        default_voice = "anushka" if sarvam_model == "bulbul:v2" else "ritu"
        tts = SarvamTTSService(
            api_key=os.getenv("SARVAM_API_KEY"),
            settings=SarvamTTSService.Settings(
                model=sarvam_model,
                voice=os.getenv("SARVAM_VOICE") or default_voice,
                language="hi-IN",
            ),
        )
        logger.info(f"TTS: Sarvam {sarvam_model} ({os.getenv('SARVAM_VOICE') or default_voice})")

    # --- LLM: Groq, fastest model for short conversational replies ----------
    # --- LLM: switchable via LLM_PROVIDER env (openrouter | sarvam) ---------
    # NOTE: Sarvam LLM models (sarvam-30b/105b) don't return usable streaming
    # content via the OpenAI interface, so OpenRouter is the reliable default.
    llm_provider = (os.getenv("LLM_PROVIDER") or "openrouter").lower()
    if llm_provider == "sarvam":
        llm = SarvamLLMService(
            api_key=os.getenv("SARVAM_API_KEY"),
            settings=SarvamLLMService.Settings(
                model="sarvam-30b",
                system_instruction=system_prompt,
                temperature=0.4,
                max_tokens=120,
            ),
        )
        logger.info("LLM: Sarvam-M (sarvam-30b, India-hosted)")
    elif llm_provider == "groq":
        # Groq = ultra-low-latency inference (TTFB ~0.4-0.8s vs OpenRouter ~2-3s
        # from India). Best for live phone calls where reply delay is critical.
        llm = GroqLLMService(
            api_key=os.getenv("GROQ_API_KEY"),
            settings=GroqLLMService.Settings(
                model=os.getenv("GROQ_MODEL") or "llama-3.3-70b-versatile",
                system_instruction=system_prompt,
                temperature=0.4,
                max_tokens=70,
            ),
        )
        logger.info(f"LLM: Groq ({os.getenv('GROQ_MODEL') or 'llama-3.3-70b-versatile'})")
    elif llm_provider == "openai":
        # Direct OpenAI — same gpt-4o-mini as OpenRouter but WITHOUT the
        # OpenRouter proxy hop, so TTFB is noticeably lower (~0.8-1.2s vs ~1.8s
        # from India). Identical model => identical Hinglish quality.
        llm = OpenAILLMService(
            api_key=os.getenv("OPENAI_API_KEY"),
            settings=OpenAILLMService.Settings(
                model=os.getenv("OPENAI_MODEL") or "gpt-4o-mini",
                system_instruction=system_prompt,
                temperature=0.4,
                max_tokens=70,
            ),
        )
        logger.info(f"LLM: OpenAI direct ({os.getenv('OPENAI_MODEL') or 'gpt-4o-mini'})")
    elif llm_provider == "azure":
        # Azure AI Foundry (OpenAI-compatible /openai/v1 endpoint), key auth.
        # gpt-5-mini is a REASONING model: without reasoning_effort=minimal it
        # spends all tokens on hidden reasoning and returns EMPTY content. We
        # also send max_completion_tokens (not max_tokens) and omit temperature
        # (reasoning models only allow the default), else the API errors.
        azure_base = (os.getenv("AZURE_OPENAI_ENDPOINT")
                      or "https://agentaixc-resource.services.ai.azure.com/openai/v1")
        azure_deploy = os.getenv("AZURE_OPENAI_DEPLOYMENT") or "gpt-5-mini"
        llm = OpenAILLMService(
            api_key=os.getenv("AZURE_OPENAI_API_KEY"),
            base_url=azure_base,
            settings=OpenAILLMService.Settings(
                model=azure_deploy,
                system_instruction=system_prompt,
                max_completion_tokens=150,
                extra={"reasoning_effort": os.getenv("AZURE_REASONING_EFFORT") or "minimal"},
            ),
        )
        logger.info(f"LLM: Azure OpenAI ({azure_deploy} @ {azure_base}, reasoning=minimal)")
    else:
        # OpenRouter gpt-4o-mini: reliable, good Hinglish (~1s from India).
        llm = OpenRouterLLMService(
            api_key=os.getenv("OPENROUTER_API_KEY"),
            settings=OpenRouterLLMService.Settings(
                model=os.getenv("OPENROUTER_MODEL") or "openai/gpt-4o-mini",
                system_instruction=system_prompt,
                temperature=0.4,
                max_tokens=70,
            ),
        )
        logger.info("LLM: OpenRouter")

    # --- Speech-to-Speech override: ONE Gemini Live native-audio model does
    # STT+LLM+TTS. Only active when PIPELINE_MODE=s2s. The cascaded services
    # created above are simply not wired into the pipeline in this mode.
    if s2s:
        gemini_model = os.getenv("GEMINI_LIVE_MODEL") or "models/gemini-2.5-flash-native-audio-latest"
        gemini_voice = os.getenv("GEMINI_VOICE") or "Aoede"   # warm female voice
        llm = GeminiLiveLLMService(
            api_key=os.getenv("GOOGLE_API_KEY"),
            # Greeting is driven manually via an LLMRunFrame on connect (inbound),
            # so we don't auto-fire on context init.
            inference_on_context_initialization=False,
            settings=GeminiLiveLLMService.Settings(
                model=gemini_model,
                voice=gemini_voice,
                system_instruction=system_prompt,
                temperature=0.4,
                # Disable "thinking" — a receptionist doesn't need reasoning
                # tokens (they add cost + latency). Matches Pipecat's example.
                thinking=GeminiThinkingConfig(thinking_budget=0),
                # Compress the growing context so repeated tokens aren't
                # re-billed every turn.
                context_window_compression={"enabled": True},
            ),
        )
        logger.info(f"S2S: Gemini Live ({gemini_model}, voice={gemini_voice})")

    # --- End-of-call + call-forwarding tools (industry best-practice combo) --
    # Create the end-call processor now so the end_call tool handler can arm it.
    endcall = EndCallProcessor()
    tool_list = []

    # end_call: PRIMARY hang-up trigger. The LLM calls this when the conversation
    # is genuinely complete. More robust than keyword-matching (handles any
    # phrasing). Priya says a short goodbye, then the line hangs up.
    if telephony:
        async def _handle_end_call(params):
            logger.info("🛑 end_call invoked — goodbye then hang up")
            if s2s:
                # No separate TTS in s2s — the model speaks its own closing line.
                # Schedule a graceful hang-up after it finishes.
                async def _delayed_end():
                    await asyncio.sleep(4.0)
                    await _end_call("conversation complete")
                asyncio.create_task(_delayed_end())
                await params.result_callback({"status": "ending", "note": "Ek chhoti si goodbye bolo, phir chup ho jao."})
            else:
                await task.queue_frames([TTSSpeakFrame("Theek hai, dhanyavaad! Aapka din shubh ho.")])
                endcall.arm()
                await params.result_callback({"status": "ending", "note": "Do not say anything else."})

        tool_list.append(FunctionSchema(
            name="end_call",
            description=(
                "Call politely khatam karo. Tab use karo jab baat poori ho jaaye — caller ka "
                "kaam ho gaya (appointment book / info mil gayi) aur use aur kuch nahi chahiye, "
                "ya caller 'bye' / 'thank you' / 'bas itna hi' bole. Is tool ke baad kuch mat bolo."
            ),
            properties={"reason": {"type": "string", "description": "Why the call is ending"}},
            required=[],
            handler=_handle_end_call,
        ))

    # transfer_to_human: forward to a live agent (config resolved above).
    if transfer_available:
        async def _handle_transfer(params):
            logger.info("🙋 transfer_to_human invoked — forwarding caller to human agent")
            _ended["transferring"] = True   # so the WS teardown is logged as a transfer, not a drop
            # Priya tells the caller (in her Cartesia voice) before the handoff.
            await task.queue_frames([
                TTSSpeakFrame("Theek hai, main aapko humare executive se connect kar rahi hoon, ek minute.")
            ])

            async def _do_transfer():
                # Let Priya's full line play before Vobiz moves the caller's leg
                # (moving it early cuts her off mid-sentence).
                await asyncio.sleep(6.0)
                ok = await _transfer_to_agent(call_id)
                if not ok:
                    logger.warning("Transfer API did not confirm — caller may not reach the agent")

            asyncio.create_task(_do_transfer())
            await params.result_callback({"status": "transferring", "note": "Do not say anything else."})

        tool_list.append(FunctionSchema(
            name="transfer_to_human",
            description=(
                "Call ko ek live human executive/sales agent ko forward (transfer) karo. "
                "Use karo jab caller kisi insaan/agent/manager se baat karne ko kahe, ya koi "
                "cheez maange jo tumhare scope se bahar ho. Transfer ke baad kuch aur mat bolo."
            ),
            properties={"reason": {"type": "string", "description": "Short reason for the transfer"}},
            required=[],
            handler=_handle_transfer,
        ))
        logger.info(f"📞➡️  Call forwarding enabled → human agent {agent_number}")

    context = LLMContext(tools=ToolsSchema(standard_tools=tool_list)) if tool_list else LLMContext()
    # In Pipecat 1.x the transport-side vad_analyzer is a no-op over a WebSocket
    # (telephony) transport — VAD/turn-detection must be wired on the user
    # aggregator. We do it here so it works for BOTH inbound (SmallWebRTC) and
    # outbound (Vobiz WebSocket) paths.
    if s2s:
        # Local Silero VAD drives turn-taking (server-side VAD is unreliable over
        # 8kHz telephony — Gemini emits no turn frames). realtime_service_mode
        # keeps context-writing correct for a speech-to-speech service.
        user_aggregator, assistant_aggregator = LLMContextAggregatorPair(
            context,
            realtime_service_mode=True,
            user_params=LLMUserAggregatorParams(
                vad_analyzer=SileroVADAnalyzer(
                    params=VADParams(confidence=0.6, start_secs=0.2, stop_secs=0.3, min_volume=0.6)
                )
            ),
        )
    else:
        # VAD-ONLY turn-taking (smart-turn removed) for lowest latency. The caller's
        # turn ends after `stop_secs` of silence — no semantic model, no per-turn
        # CPU inference, and no up-to-1.5s "is the caller done?" wait. Trade-off:
        # a long mid-sentence pause can end the turn early. Tunable via VAD_STOP_SECS
        # (lower = snappier, higher = more tolerant of pauses).
        try:
            vad_stop = float(os.getenv("VAD_STOP_SECS", "0.5"))
        except ValueError:
            vad_stop = 0.5
        agg_vad = SileroVADAnalyzer(
            params=VADParams(confidence=0.6, start_secs=0.2, stop_secs=vad_stop, min_volume=0.6)
        )
        # No user_turn_strategies -> Pipecat falls back to VAD-based turn stopping
        # (turn ends purely on VAD silence, driven by stop_secs above).
        user_aggregator, assistant_aggregator = LLMContextAggregatorPair(
            context,
            user_params=LLMUserAggregatorParams(vad_analyzer=agg_vad),
        )

    filler = FillerProcessor(FILLER_PHRASES, threshold_secs=0.5)
    full_log = []  # append-only, untrimmed transcript for accurate call-end extraction
    trimmer = ContextTrimmer(context, full_log, keep_last=12)
    audiobuffer = AudioBufferProcessor(num_channels=1)  # records merged call audio
    # Answering-machine detection only for outbound telephony (not web/inbound,
    # where a human's long opening could false-trigger).
    voicemail = VoicemailDetector() if telephony else None

    if s2s:
        # Speech-to-speech: Gemini Live does STT+LLM+TTS in one service. No
        # separate stt / tts / filler / voicemail stages needed.
        stages = [
            transport.input(),
            user_aggregator,
            llm,                     # Gemini Live: audio in -> audio out
            transport.output(),
            audiobuffer,             # still record merged call audio
            assistant_aggregator,
            trimmer,
            endcall,
        ]
    else:
        stages = [
            transport.input(),           # mic / WebRTC in
            stt,                         # speech -> text
        ]
        if voicemail:
            stages.append(voicemail)     # detect voicemail / carrier machine early
        stages += [
            user_aggregator,             # build user message
            llm,                         # think
            filler,                      # inject filler if the LLM is slow
            tts,                         # text -> speech
            transport.output(),          # audio out
            audiobuffer,                 # capture full call audio for recording
            assistant_aggregator,        # build assistant message
            trimmer,                     # keep context small -> faster LLM
            endcall,                     # detect end-of-call -> hang up
        ]
    pipeline = Pipeline(stages)
    # Telephony (Vobiz μ-law) runs at 8kHz in/out; web (SmallWebRTC) uses defaults.
    task_params = dict(enable_metrics=True, enable_usage_metrics=True)
    if telephony:
        task_params.update(audio_in_sample_rate=8000, audio_out_sample_rate=8000)

    task = PipelineTask(
        pipeline,
        params=PipelineParams(**task_params),
        # Interruptions/barge-in are enabled by default and driven by the
        # Silero VAD wired on the user aggregator above.
    )

    # --- Call state: connect ------------------------------------------------
    call_meta = {"started_at": None, "audio": None, "sr": 16000}

    @audiobuffer.event_handler("on_audio_data")
    async def on_audio_data(buffer, audio, sample_rate, num_channels):
        call_meta["audio"] = audio
        call_meta["sr"] = sample_rate

    @transport.event_handler("on_client_connected")
    async def on_client_connected(transport, client):
        call_meta["started_at"] = datetime.now()
        await audiobuffer.start_recording()
        if s2s:
            if inbound:
                # Kick off Priya's greeting: add a nudge + run the model once
                # (same pattern as Pipecat's Gemini Live example).
                logger.info("📞 Inbound s2s call — triggering Priya greeting")
                context.add_message({"role": "developer", "content": greeting_instruction})
                await task.queue_frames([LLMRunFrame()])
            else:
                logger.info("📞 Outbound s2s call — waiting for caller (local VAD drives turns)")
        elif inbound:
            # Inbound: the caller dialed US, so Priya greets FIRST (like a
            # receptionist picking up). Spoken instantly via TTSSpeakFrame (no
            # LLM round-trip), and mirrored into context so the LLM knows it has
            # already introduced itself.
            greeting_text = build_greeting_text()
            logger.info(f"📞 Inbound call — Priya greets first: {greeting_text!r}")
            context.add_message({"role": "assistant", "content": greeting_text})
            await task.queue_frames([TTSSpeakFrame(greeting_text)])
        else:
            # Outbound: WE called them. Caller-first — we do NOT speak or trigger
            # the LLM on connect. We only prime the context with a nudge so that
            # WHEN the caller says something (e.g. "hello?"), Priya's FIRST reply
            # introduces herself (naam + company) and then helps. The pipeline
            # naturally waits for the caller's first utterance before generating.
            logger.info("📞 Outbound call — waiting for caller to speak first")
            context.add_message({"role": "system", "content": greeting_instruction})

        # Warm the LLM's HTTP/TLS connection in the background so the FIRST real
        # reply doesn't pay the ~2-4s cold-connection cost. The caller speaks a
        # few seconds in, so this 1-token throwaway request completes in time.
        async def _warm_llm():
            try:
                api = getattr(llm, "_client", None)
                if api is None:
                    return
                model = getattr(getattr(llm, "_settings", None), "model", None) \
                    or os.getenv("OPENAI_MODEL") or "gpt-4o-mini"
                await api.chat.completions.create(
                    model=model,
                    messages=[{"role": "user", "content": "hi"}],
                    max_tokens=16,
                )
                logger.info("🔥 LLM connection warmed")
            except Exception as e:
                logger.debug(f"LLM warmup skipped: {e}")

        asyncio.create_task(_warm_llm())

        # Safety guards (complement the LLM `end_call` tool): hang up on
        # prolonged dead-air (caller silent / voicemail / walked away) or if the
        # call runs unusually long.
        async def _guard():
            # Demo line: tighter limits (5-min cap, 30s warning, 20s no-speech).
            # Normal calls: standard dead-air / 10-min cap (idle env-tunable).
            if demo:
                IDLE_SECS = float(os.getenv("DEMO_IDLE_SECS", "20"))
                MAX_SECS = float(os.getenv("DEMO_MAX_DURATION", "300"))
                WARN_AT = float(os.getenv("DEMO_WARN_AT", "270"))
            else:
                IDLE_SECS = float(os.getenv("IDLE_SECS", "15"))
                MAX_SECS, WARN_AT = 600.0, 0.0

            # --- User Online Detection / re-engagement -----------------------
            # Industry best-practice (Retell/Vapi "User Online Detection"): don't
            # hang up the instant the caller goes quiet — they may just be
            # thinking. Priya first checks in ("aap line par hain?"). Only after
            # REENGAGE_MAX unanswered check-ins do we actually end the call. The
            # counter resets the moment the caller speaks again.
            try:
                REENGAGE_MAX = int(os.getenv("REENGAGE_MAX", "2"))
            except ValueError:
                REENGAGE_MAX = 2
            REENGAGE_PROMPTS = [
                "Hello, aap line par hain?",
                "Kya aap abhi bhi sun rahe hain?",
            ]

            start = time.monotonic()
            warned = False
            reengage_attempts = 0
            last_seen_turns = endcall.user_turns
            while not _ended["done"]:
                await asyncio.sleep(2 if demo else 3)
                elapsed = time.monotonic() - start

                # Caller spoke again -> they're online, reset the check-in counter.
                if endcall.user_turns != last_seen_turns:
                    last_seen_turns = endcall.user_turns
                    reengage_attempts = 0

                idle = time.monotonic() - endcall.last_user_ts
                # Only consider silence when the bot isn't mid-sentence (its own
                # speech shouldn't be counted as the caller being idle).
                if idle > IDLE_SECS and not endcall.bot_speaking:
                    if reengage_attempts < REENGAGE_MAX:
                        reengage_attempts += 1
                        prompt = REENGAGE_PROMPTS[(reengage_attempts - 1) % len(REENGAGE_PROMPTS)]
                        logger.info(f"🔔 Re-engagement {reengage_attempts}/{REENGAGE_MAX}: {prompt!r}")
                        try:
                            # Speaking resets last_user_ts on BotStoppedSpeaking,
                            # giving the caller a fresh IDLE_SECS window to reply.
                            await task.queue_frames([TTSSpeakFrame(prompt)])
                        except Exception:
                            pass
                    else:
                        logger.info("⏱️ Dead-air after re-engagement — ending call")
                        await _end_call("idle timeout")
                        break

                if WARN_AT and not warned and elapsed > WARN_AT:
                    warned = True
                    try:
                        await task.queue_frames([TTSSpeakFrame("This demo call will automatically end in 30 seconds.")])
                    except Exception:
                        pass
                if elapsed > MAX_SECS:
                    logger.info("⏱️ Max call duration — ending call")
                    await _end_call("max duration")
                    break

        asyncio.create_task(_guard())

    # --- Call state: graceful teardown --------------------------------------
    _ended = {"done": False, "transferring": False}

    async def _end_call(reason: str):
        if _ended["done"]:
            return
        _ended["done"] = True
        logger.info(f"📴 Ending call. Reason: {reason}")
        # Merge the append-only full log with whatever is still in the live
        # context, so the final turn (which may not have hit the trimmer yet) is
        # included. full_log already holds the early turns the trimmer dropped.
        merged = list(full_log)
        seen = {(m["role"], m["content"]) for m in merged}
        for m in context.get_messages():
            role = m.get("role") if isinstance(m, dict) else getattr(m, "role", None)
            if role not in ("user", "assistant"):
                continue
            content = m.get("content") if isinstance(m, dict) else getattr(m, "content", None)
            if isinstance(content, list):
                content = " ".join(p.get("text", "") for p in content if isinstance(p, dict)).strip()
            if content and (role, content) not in seen:
                seen.add((role, content))
                merged.append({"role": role, "content": content})
        _print_transcript_msgs(merged)
        # Flush the audio recorder (fires on_audio_data with the full call audio).
        try:
            await audiobuffer.stop_recording()
        except Exception as e:
            logger.warning(f"audio stop_recording failed: {e}")
        # Persist the call (+ recording + LLM-extracted lead) for the dashboard.
        try:
            started = call_meta["started_at"] or datetime.now()
            msgs = merged
            # Extract clean lead data from the transcript via the LLM (off the loop).
            extracted = {}
            try:
                from call_store import build_transcript
                from extractor import extract_lead
                ttext = "\n".join(f"{m['speaker']}: {m['text']}" for m in build_transcript(msgs))
                extracted = await asyncio.to_thread(extract_lead, ttext)
            except Exception as e:
                logger.warning(f"extraction skipped: {e}")
            record = save_call(
                msgs, started, datetime.now(), reason,
                audio=call_meta["audio"], sample_rate=call_meta["sr"], extracted=extracted,
            )
            logger.info(f"💾 Call saved: {record['id']} ({record['duration_seconds']}s) rec={bool(record['recording'])}")
            # Log demo-line usage (duration + cost estimate) for rate-limit + analytics.
            if demo and demo_caller:
                try:
                    import demo_guard
                    demo_guard.record_completed(demo_caller, record.get("duration_seconds", 0))
                except Exception as e:
                    logger.debug(f"demo_guard record skipped: {e}")
            # Push the lead into the agency's Google Lead Sheet (best-effort).
            try:
                await asyncio.to_thread(_sync_lead_to_sheet, record)
            except Exception as e:
                logger.warning(f"lead sheet sync skipped: {e}")
            # Send WhatsApp confirmation + schedule reminders (best-effort).
            try:
                await asyncio.to_thread(_send_whatsapp_flow, record)
            except Exception as e:
                logger.warning(f"whatsapp flow skipped: {e}")
        except Exception as e:
            logger.warning(f"Could not save call record: {e}")
        await task.cancel()

    @transport.event_handler("on_client_disconnected")
    async def on_client_disconnected(transport, client):
        await _end_call("transferred to human" if _ended.get("transferring") else "client disconnected")

    # End-of-call detector (LLM end_call tool / farewell) -> save + hang up line.
    endcall.on_complete = lambda: _end_call("conversation complete")
    # Voicemail/answering-machine detected -> end + mark for retry.
    if voicemail:
        voicemail.on_detected = lambda: _end_call("voicemail")

    # Daily-specific: fires when a remote participant leaves the room.
    @transport.event_handler("on_participant_left")
    async def on_participant_left(transport, participant, reason):
        await _end_call(f"participant left ({reason})")

    runner = PipelineRunner(handle_sigint=runner_args.handle_sigint)
    await runner.run(task)


async def _transfer_to_agent(call_id: str) -> bool:
    """Forward the live caller to a human agent via the Vobiz Transfer API.

    Tells Vobiz to fetch fresh XML for the caller's (A) leg from PUBLIC_URL/transfer,
    which returns a <Dial> to TRANSFER_AGENT_NUMBER. Returns True on success.
    """
    auth_id = os.getenv("VOBIZ_AUTH_ID")
    auth_token = os.getenv("VOBIZ_AUTH_TOKEN")
    pub = (os.getenv("PUBLIC_URL") or "").strip().rstrip("/")
    if not (call_id and auth_id and auth_token and pub):
        logger.warning("Transfer skipped: missing call_id / Vobiz creds / PUBLIC_URL")
        return False
    if not pub.startswith("http"):
        pub = "https://" + pub
    url = f"https://api.vobiz.ai/api/v1/Account/{auth_id}/Call/{call_id}/"
    headers = {"Content-Type": "application/json", "X-Auth-ID": auth_id, "X-Auth-Token": auth_token}
    data = {"legs": "aleg", "aleg_url": f"{pub}/transfer", "aleg_method": "POST"}
    try:
        import aiohttp
        async with aiohttp.ClientSession() as session:
            async with session.post(url, headers=headers, json=data) as r:
                text = await r.text()
                logger.info(f"📞➡️  Vobiz transfer {r.status}: {text}")
                return r.status in (200, 201, 202)
    except Exception as e:
        logger.error(f"Transfer API call failed: {e}")
        return False


def _sync_lead_to_sheet(record: dict):
    """Compute a lead score + status and upsert the lead into the agency's
    Google Lead Sheet. No-op if Sheets isn't configured or no sheet URL set."""
    try:
        from sheets import upsert_lead, is_configured
        from config_store import load_config
    except Exception:
        return
    if not is_configured():
        return
    url = (load_config().get("crm") or {}).get("leadSheetUrl")
    if not url:
        return

    has_phone = bool(record.get("caller_phone"))
    has_budget = bool(record.get("budget_mid_inr"))
    has_loc = bool(record.get("location"))
    wants_visit = bool(record.get("wants_site_visit"))
    turns = record.get("num_turns", 0)
    # Same scoring signals the dashboard uses.
    score = (25 if has_phone else 0) + (25 if wants_visit else 0) + \
            (20 if has_budget else 0) + (10 if has_loc else 0) + (20 if turns >= 8 else 0)
    score = min(100, score)
    if wants_visit and record.get("appointment_when"):
        status = "Appointment Booked"
    elif has_phone and (has_budget or has_loc):
        status = "Qualified"
    else:
        status = "New Lead"

    # Prefer the resolved date/time; fall back to whatever the caller said.
    appt_parts = [record.get("appointment_date"), record.get("appointment_time")]
    appointment = " ".join(p for p in appt_parts if p) or (record.get("appointment_when") or "")
    bmin, bmax = record.get("budget_min_inr"), record.get("budget_max_inr")
    if bmin and bmax and bmin != bmax:
        budget = f"₹{bmin:,} - ₹{bmax:,}"
    elif record.get("budget_mid_inr"):
        budget = f"₹{int(record['budget_mid_inr']):,}"
    else:
        budget = ""

    lead = {
        "id": record["id"],
        "name": record.get("caller_name") or "",
        "phone": record.get("caller_phone") or "",
        "source": record.get("source") or "Unknown",
        "budget": budget,
        "location": record.get("location") or "",
        "property_type": record.get("property_type") or "",
        "score": score,
        "status": status,
        "appointment": appointment,
        "notes": record.get("summary") or "",
        "created_at": record.get("started_at") or "",
    }
    result = upsert_lead(url, lead)
    if result:
        logger.info(f"📗 Lead {result} in Google Sheet: {lead['name']} ({lead['phone']}) score={score}")


def _send_whatsapp_flow(record: dict):
    """If a site visit was booked, send a WhatsApp confirmation and schedule
    24h/2h reminders. Controlled by AI Setup toggles. Safe no-op on any issue."""
    try:
        from config_store import load_config
        import whatsapp
        import whatsapp_store
        from datetime import datetime, timedelta
    except Exception:
        return
    if not (record.get("wants_site_visit") and record.get("caller_phone")):
        return
    cfg = load_config()
    wa = cfg.get("whatsapp", {})
    agency = cfg["businessProfile"].get("companyName") or "Our team"
    maps_link = wa.get("mapsLink") or ""

    lead = {
        "name": record.get("caller_name"),
        "phone": record.get("caller_phone"),
        "location": record.get("location"),
        "project": record.get("property_type"),
        "date": record.get("appointment_date"),
        "time": record.get("appointment_time"),
    }

    # --- Confirmation ---
    if wa.get("confirmationsEnabled", True):
        tmpl = wa.get("confirmationTemplate")
        lang = wa.get("templateLang") or "en_US"
        if tmpl:
            # Template = delivers to any customer (business-initiated).
            res = whatsapp.send_template(record["caller_phone"], tmpl, lang,
                                         whatsapp.confirmation_params(lead, agency))
            text = "[template] " + tmpl
        else:
            # Fallback: free-form text (only delivers inside 24h window).
            text = whatsapp.compose_confirmation(lead, agency, maps_link)
            res = whatsapp.send(record["caller_phone"], text)
        conf = {"status": res["status"], "ts": datetime.now().isoformat(timespec="seconds"), "text": text}
    else:
        conf = {"status": "disabled", "ts": None, "text": ""}

    # --- Reminders (need a real appointment datetime) ---
    reminders = []
    appt_dt = None
    if record.get("appointment_date"):
        t = (record.get("appointment_time") or "10:00").replace(".", ":")
        for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %I:%M %p", "%Y-%m-%d %I %p"):
            try:
                appt_dt = datetime.strptime(f"{record['appointment_date']} {t}", fmt)
                break
            except ValueError:
                continue
    if wa.get("remindersEnabled", True) and appt_dt:
        now = datetime.now()
        for kind, delta in (("24h", timedelta(hours=24)), ("2h", timedelta(hours=2))):
            due = appt_dt - delta
            # Only schedule reminders that are still in the future.
            status = "scheduled" if due > now else "skipped"
            reminders.append({"type": kind, "due_at": due.isoformat(timespec="seconds"), "status": status, "ts": None})

    whatsapp_store.record(record["id"], {
        "name": record.get("caller_name"), "phone": record.get("caller_phone"),
        "lead": lead,
        "confirmation": conf, "reminders": reminders,
    })
    logger.info(f"📱 WhatsApp: confirmation={conf['status']} reminders={len(reminders)}")


def _print_transcript_msgs(messages: list):
    """Print a transcript from a plain [{role, content}] message list."""
    print("\n" + "=" * 60)
    print("📝 FINAL CALL TRANSCRIPT")
    print("=" * 60)
    printed = False
    for msg in messages:
        role = msg.get("role")
        content = msg.get("content")
        if role not in ("user", "assistant") or not content:
            continue
        speaker = "Priya" if role == "assistant" else "Caller"
        print(f"{speaker}: {content}")
        printed = True
    if not printed:
        print("(no conversation captured)")
    print("=" * 60 + "\n")


def _print_transcript(context: LLMContext):
    """Print the full call transcript, pulled straight from the LLM context."""
    print("\n" + "=" * 60)
    print("📝 FINAL CALL TRANSCRIPT")
    print("=" * 60)
    printed = False
    for msg in context.get_messages():
        role = msg.get("role") if isinstance(msg, dict) else getattr(msg, "role", None)
        content = msg.get("content") if isinstance(msg, dict) else getattr(msg, "content", None)
        if role not in ("user", "assistant") or not content:
            continue
        if isinstance(content, list):  # multimodal content -> keep text parts
            content = " ".join(
                p.get("text", "") for p in content if isinstance(p, dict)
            ).strip()
        speaker = "Priya" if role == "assistant" else "Caller"
        print(f"{speaker}: {content}")
        printed = True
    if not printed:
        print("(no conversation captured)")
    print("=" * 60 + "\n")


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #
async def bot(runner_args: RunnerArguments):
    """Bot entry point used by the Pipecat development runner."""

    # Shared VAD tuned so breathing / background traffic doesn't false-trigger
    # barge-in. `stop_secs` = how long silence must last before a turn ends.
    vad = SileroVADAnalyzer(
        params=VADParams(
            confidence=0.6,   # speech-detection threshold
            start_secs=0.2,   # speech must persist this long to count
            stop_secs=0.6,    # silence before turn ends
            min_volume=0.6,   # ignore quiet background sounds
        )
    )

    transport_params = {
        # SmallWebRTC = zero-config local browser testing (no Daily key needed).
        # This is the default on Windows.
        "webrtc": lambda: TransportParams(
            audio_in_enabled=True,
            audio_out_enabled=True,
            vad_analyzer=vad,
        ),
        # Daily = shareable WebRTC web link (Linux/macOS/WSL/Docker only, since
        # daily-python has no Windows wheels). Imported lazily so this file still
        # runs on Windows without daily-python installed.
        "daily": lambda: _daily_params(vad),
        # --- For real PHONE calls (PSTN) ---------------------------------- #
        # Add a "twilio"/"telnyx" entry here using the matching serializer and
        # a websocket transport, then point your phone-number webhook at it.
        # The rest of the pipeline above stays exactly the same.
    }

    transport = await create_transport(runner_args, transport_params)
    await run_bot(transport, runner_args)


def _daily_params(vad):
    """Lazily build DailyParams (only imports daily-python when actually used)."""
    from pipecat.transports.daily.transport import DailyParams

    return DailyParams(
        audio_in_enabled=True,
        audio_out_enabled=True,
        vad_analyzer=vad,
    )


if __name__ == "__main__":
    from pipecat.runner.run import main

    main()
