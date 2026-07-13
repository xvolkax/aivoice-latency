"""
bench_latency.py — measure LLM time-to-first-token (TTFT) WITHOUT placing phone calls.

Compares candidate OpenRouter models on a realistic receptionist prompt so you can
pick the fastest one at zero telephony cost. Run on the DROPLET for production-
accurate (India → OpenRouter) numbers:  python bench_latency.py

Only tiny text completions are used, so OpenRouter cost is negligible (fractions of a paisa).
"""
import os, time, statistics
from dotenv import load_dotenv
load_dotenv(override=True)
from openai import OpenAI

MODELS = [
    "openai/gpt-4o-mini",
    "openai/gpt-4.1-mini",
    "openai/gpt-4.1-nano",
]
SYSTEM = ("You are Priya, a Hinglish phone receptionist for a real-estate firm in Patna. "
          "Reply in ONE short Hinglish sentence.")
USER = "Boring Road mein 3BHK flat chahiye tha, price kya hai?"
RUNS = 3

client = OpenAI(api_key=os.getenv("OPENROUTER_API_KEY"),
                base_url="https://openrouter.ai/api/v1")

print(f"\nLLM TTFT benchmark ({RUNS} runs each) — lower = snappier\n" + "-" * 52)
for model in MODELS:
    ttfts, ok = [], True
    for _ in range(RUNS):
        try:
            t0 = time.perf_counter()
            stream = client.chat.completions.create(
                model=model,
                messages=[{"role": "system", "content": SYSTEM},
                          {"role": "user", "content": USER}],
                temperature=0.4, max_tokens=40, stream=True,
            )
            for chunk in stream:
                if chunk.choices and chunk.choices[0].delta.content:
                    ttfts.append(time.perf_counter() - t0)
                    break
            stream.close()
        except Exception as e:
            print(f"{model:26s}  ERROR: {e}"); ok = False; break
        time.sleep(0.4)
    if ok and ttfts:
        print(f"{model:26s}  TTFT avg {statistics.mean(ttfts)*1000:6.0f} ms  "
              f"(min {min(ttfts)*1000:.0f} / max {max(ttfts)*1000:.0f})")
print("-" * 52)
