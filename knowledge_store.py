"""
knowledge_store.py — "Business Knowledge" uploads for the AI.

Agencies upload property inventory, pricing sheets, project info, FAQs or
brochures (PDF / CSV / XLSX / TXT) or paste text. We extract plain text from
each, store it, and expose a combined knowledge string that persona.py feeds
into the AI's context during calls.

Files live in knowledge/, metadata in knowledge_index.json.
"""

import json
import os
import re
import time
import uuid

_DIR = os.path.join(os.path.dirname(__file__), "knowledge")
_INDEX = os.path.join(_DIR, "_index.json")
_MAX_CHARS_PER_DOC = 8000   # keep prompt size sane
_MAX_TOTAL_CHARS = 20000    # combined cap fed to the AI

# Vocabularies used ONLY to DETECT mentions in uploaded text (not invented data).
_AREA_HINTS = [
    "Gandhi Maidan", "Kankarbagh", "Patliputra", "Boring Road", "Danapur",
    "Bailey Road", "Khagaul", "Rajendra Nagar", "Patna City", "Kidwaipuri",
    "Exhibition Road", "Ashiana Nagar", "Rajiv Nagar", "Anisabad",
]
_TYPE_HINTS = [
    ("1BHK", ["1bhk", "1 bhk", "one bhk"]),
    ("2BHK", ["2bhk", "2 bhk", "two bhk"]),
    ("3BHK", ["3bhk", "3 bhk", "three bhk"]),
    ("4BHK", ["4bhk", "4 bhk", "four bhk"]),
    ("Residential Plot", ["plot", "zameen", "jameen", "katha", "kattha"]),
    ("Commercial", ["commercial", "shop", "office", "showroom", "dukaan"]),
    ("Villa", ["villa", "duplex", "bungalow"]),
    ("Flat", ["flat", "apartment"]),
]


def _money_values(text: str) -> list:
    """Find rupee amounts (lakh/crore/plain) and return them in rupees."""
    vals, t = [], text.lower().replace(",", "")
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(crore|cr|lakh|lac|l\b)", t):
        n, u = float(m.group(1)), m.group(2)
        vals.append(n * 10000000 if u in ("crore", "cr") else n * 100000)
    for m in re.finditer(r"(?:₹|rs\.?)\s*(\d{6,})", t):
        vals.append(float(m.group(1)))
    return vals


def analyze_text(name: str, text: str) -> dict:
    """Extract REAL entities from a document's text: property rows, FAQs,
    service areas, property types, price range. Powers the 'What the AI Knows'
    and 'Knowledge Imported' summaries. Heuristic but derived from actual content."""
    ext = os.path.splitext(name)[1].lower()
    low = text.lower()

    areas = list(_AREA_HINTS)
    try:
        from config_store import load_config
        for a in load_config()["businessProfile"].get("areasServed", []):
            if a not in areas:
                areas.append(a)
    except Exception:
        pass

    locations = sorted({a for a in areas if a.lower() in low})
    found_types = sorted({label for label, kws in _TYPE_HINTS if any(k in low for k in kws)})
    faqs = sum(1 for line in text.splitlines() if line.strip().endswith("?"))

    # Property listings ≈ data rows in tabular files (minus a header row).
    properties = 0
    if ext in (".xlsx", ".xlsm", ".csv"):
        rows = [l for l in text.splitlines() if l.strip() and not l.startswith("# Sheet:")]
        properties = max(0, len(rows) - 1)

    money = _money_values(text)
    return {
        "properties": properties,
        "faqs": faqs,
        "locations": locations,
        "types": found_types,
        "priceMin": int(min(money)) if money else None,
        "priceMax": int(max(money)) if money else None,
    }


def _ensure():
    os.makedirs(_DIR, exist_ok=True)


def _load_index() -> list:
    if not os.path.exists(_INDEX):
        return []
    try:
        with open(_INDEX, encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return []


def _save_index(items: list):
    _ensure()
    with open(_INDEX, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)


# --------------------------------------------------------------------------- #
# Text extraction per file type (best-effort, fails gracefully)
# --------------------------------------------------------------------------- #
def _extract_text(name: str, data: bytes) -> str:
    ext = os.path.splitext(name)[1].lower()
    try:
        if ext == ".pdf":
            from io import BytesIO
            from pypdf import PdfReader
            reader = PdfReader(BytesIO(data))
            return "\n".join((p.extract_text() or "") for p in reader.pages).strip()
        if ext in (".xlsx", ".xlsm"):
            from io import BytesIO
            from openpyxl import load_workbook
            wb = load_workbook(BytesIO(data), read_only=True, data_only=True)
            rows = []
            for ws in wb.worksheets:
                rows.append(f"# Sheet: {ws.title}")
                for row in ws.iter_rows(values_only=True):
                    cells = [str(c) for c in row if c is not None]
                    if cells:
                        rows.append(" | ".join(cells))
            return "\n".join(rows).strip()
        # csv / txt / md / anything else -> decode as text
        return data.decode("utf-8", errors="ignore").strip()
    except Exception as e:
        return f"(Could not read file content: {e})"


def add_document(name: str, data: bytes, kind: str = "file") -> dict:
    """Store an uploaded file (or pasted text). Returns its metadata record
    including a parsed entity summary (properties/FAQs/locations/types/price)."""
    _ensure()
    text = _extract_text(name, data) if kind == "file" else data.decode("utf-8", errors="ignore")
    text = (text or "").strip()
    doc_id = uuid.uuid4().hex[:10]
    txt_path = os.path.join(_DIR, f"{doc_id}.txt")
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write(text[:_MAX_CHARS_PER_DOC])

    summary = analyze_text(name, text) if text else {}
    rec = {
        "id": doc_id,
        "name": name,
        "kind": kind,
        "chars": len(text),
        "status": "ready" if text and not text.startswith("(Could not read") else "error",
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "summary": summary,
    }
    items = _load_index()
    items.insert(0, rec)
    _save_index(items)
    return rec


def list_documents() -> list:
    return _load_index()


def delete_document(doc_id: str) -> bool:
    items = _load_index()
    keep = [d for d in items if d["id"] != doc_id]
    if len(keep) == len(items):
        return False
    _save_index(keep)
    try:
        os.remove(os.path.join(_DIR, f"{doc_id}.txt"))
    except OSError:
        pass
    return True


def combined_knowledge() -> str:
    """All ready documents concatenated (capped) for the AI prompt."""
    items = _load_index()
    chunks, total = [], 0
    for d in items:
        if d.get("status") != "ready":
            continue
        try:
            with open(os.path.join(_DIR, f"{d['id']}.txt"), encoding="utf-8") as f:
                body = f.read().strip()
        except OSError:
            continue
        if not body:
            continue
        block = f"## {d['name']}\n{body}"
        if total + len(block) > _MAX_TOTAL_CHARS:
            block = block[: max(0, _MAX_TOTAL_CHARS - total)]
        chunks.append(block)
        total += len(block)
        if total >= _MAX_TOTAL_CHARS:
            break
    return "\n\n".join(chunks).strip()


def knowledge_summary() -> dict:
    """Aggregate 'What the AI Knows' across all uploaded documents. Numbers are
    summed/unioned from each doc's real parsed summary (no invented data)."""
    items = _load_index()
    ready = [d for d in items if d.get("status") == "ready"]
    props = sum((d.get("summary") or {}).get("properties", 0) for d in ready)
    faqs = sum((d.get("summary") or {}).get("faqs", 0) for d in ready)
    locs = sorted({l for d in ready for l in (d.get("summary") or {}).get("locations", [])})
    types = sorted({t for d in ready for t in (d.get("summary") or {}).get("types", [])})
    mins = [(d.get("summary") or {}).get("priceMin") for d in ready if (d.get("summary") or {}).get("priceMin")]
    maxs = [(d.get("summary") or {}).get("priceMax") for d in ready if (d.get("summary") or {}).get("priceMax")]
    return {
        "sources": len(items),
        "ready": len(ready),
        "lastUpdated": items[0]["updated_at"] if items else None,
        "properties": props,
        "faqs": faqs,
        "locations": locs,
        "types": types,
        "priceMin": min(mins) if mins else None,
        "priceMax": max(maxs) if maxs else None,
    }
