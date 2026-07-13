"""
bench_latency2.py — pinpoint WHERE the LLM latency comes from.

Measures streaming TTFT for gpt-4.1-nano across 4 scenarios so we can separate
the two suspects:
  1. Big system prompt (full persona ~3.3k tokens) vs a short prompt.
  2. OpenRouter (proxy hop) vs direct OpenAI (no proxy).

Run locally (relative comparisons are valid) or on the droplet for India-accurate
absolute numbers. Uses tiny completions -> negligible cost.
"""
import os, time, statistics
from dotenv import load_dotenv
load_dotenv(override=True)
from openai import OpenAI
from persona import build_system_prompt

FULL = build_system_prompt(False)
SHORT = ("You are Priya, a Hinglish phone receptionist for a real-estate firm in "
         "Patna. Reply in ONE short Hinglish sentence.")

# A realistic mid-call history so the input size matches a live turn.
HISTORY = [
    {"role": "assistant", "content": "Namaste! Main Priya bol rahi hoon, Shree Balaji Properties se. Kaise madad karoon?"},
    {"role": "user", "content": "Haan mujhe 3BHK chahiye"},
    {"role": "assistant", "content": "Ji, kaunsa area pasand karenge aap?"},
    {"role": "user", "content": "Boring Road mein 3BHK flat chahiye tha, price kya hai?"},
]
RUNS = 4

or_client = OpenAI(api_key=os.getenv("OPENROUTER_API_KEY"), base_url="https://openrouter.ai/api/v1")
oa_key = os.getenv("OPENAI_API_KEY")
oa_client = OpenAI(api_key=oa_key) if oa_key else None

print(f"\nFULL prompt chars={len(FULL)} (~{len(FULL)//4} tok)   SHORT chars={len(SHORT)}\n" + "-" * 60)


def bench(client, model, system):
    ttfts = []
    for _ in range(RUNS):
        try:
            t0 = time.perf_counter()
            stream = client.chat.completions.create(
                model=model,
                messages=[{"role": "system", "content": system}, *HISTORY],
                temperature=0.4, max_tokens=40, stream=True,
            )
            for chunk in stream:
                if chunk.choices and chunk.choices[0].delta.content:
                    ttfts.append(time.perf_counter() - t0)
                    break
            stream.close()
        except Exception as e:
            return f"ERROR: {e}"
        time.sleep(0.4)
    return f"avg {statistics.mean(ttfts)*1000:6.0f} ms  (min {min(ttfts)*1000:.0f} / max {max(ttfts)*1000:.0f})"


print(f"OpenRouter  nano + FULL prompt  : {bench(or_client, 'openai/gpt-4.1-nano', FULL)}")
print(f"OpenRouter  nano + SHORT prompt : {bench(or_client, 'openai/gpt-4.1-nano', SHORT)}")
if oa_client:
    print(f"OpenAI dir. nano + FULL prompt  : {bench(oa_client, 'gpt-4.1-nano', FULL)}")
    print(f"OpenAI dir. nano + SHORT prompt : {bench(oa_client, 'gpt-4.1-nano', SHORT)}")
else:
    print("OpenAI direct: skipped (no OPENAI_API_KEY)")
print("-" * 60)
