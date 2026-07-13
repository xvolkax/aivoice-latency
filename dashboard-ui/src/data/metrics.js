// ===========================================================================
// metrics.js — ALL dashboard numbers are computed here from REAL call data.
// No invented values. If data is insufficient, callers show an empty state.
// Source of truth: GET /api/calls (saved by call_store.py).
// ===========================================================================

export const MIN_CALLS_FOR_INSIGHTS = 20;

// Reference vocabularies used ONLY to DETECT mentions in transcripts.
// (A keyword dictionary is not invented business data.)
export const AREA_VOCAB = [
  "Gandhi Maidan", "Kankarbagh", "Patliputra", "Boring Road", "Danapur",
  "Bailey Road", "Khagaul", "Rajendra Nagar", "Musallapur", "Patna City",
];
export const TYPE_VOCAB = [
  { label: "2BHK Flat", kw: ["2bhk", "2 bhk", "two bhk", "do bedroom"] },
  { label: "3BHK Flat", kw: ["3bhk", "3 bhk", "three bhk", "teen bedroom"] },
  { label: "Residential Plot", kw: ["plot", "zameen", "jameen", "katha", "kattha"] },
  { label: "Commercial", kw: ["commercial", "shop", "office", "dukaan"] },
  { label: "Flat", kw: ["flat", "apartment"] },
];

// ---- helpers ----
const textOf = (c) => (c.transcript || []).map((m) => m.text).join(" ");
const userText = (c) =>
  (c.transcript || []).filter((m) => m.speaker !== "Priya").map((m) => m.text).join(" ");

export function inr(v) {
  if (!v) return "₹0";
  if (v >= 10000000) return "₹" + (v / 10000000).toFixed(2) + " Cr";
  if (v >= 100000) return "₹" + (v / 100000).toFixed(1) + " L";
  if (v >= 1000) return "₹" + Math.round(v / 1000) + "K";
  return "₹" + v;
}

// Parse a budget statement into rupees. Returns {min,max,mid} or null.
// Handles "40 lakh", "40-55 lakh", "₹40L", "1 crore", "60 lakh tak".
export function parseBudget(text = "") {
  const t = text.toLowerCase().replace(/,/g, "");
  // crore
  let m = t.match(/(\d+(?:\.\d+)?)\s*(?:-|to|se)?\s*(\d+(?:\.\d+)?)?\s*(crore|cr)/);
  if (m) {
    const a = parseFloat(m[1]) * 10000000;
    const b = m[2] ? parseFloat(m[2]) * 10000000 : a;
    return { min: a, max: b, mid: (a + b) / 2 };
  }
  // lakh / L
  m = t.match(/(\d+(?:\.\d+)?)\s*(?:-|to|se)?\s*(\d+(?:\.\d+)?)?\s*(lakh|lac|l\b)/);
  if (m) {
    const a = parseFloat(m[1]) * 100000;
    const b = m[2] ? parseFloat(m[2]) * 100000 : a;
    return { min: a, max: b, mid: (a + b) / 2 };
  }
  return null;
}

function detectLocation(text) {
  const t = text.toLowerCase();
  return AREA_VOCAB.find((a) => t.includes(a.toLowerCase().split(" ")[0])) || null;
}
function detectType(text) {
  const t = text.toLowerCase();
  for (const ty of TYPE_VOCAB) if (ty.kw.some((k) => t.includes(k))) return ty.label;
  return null;
}

// ---- Enrich a real call. Prefers backend LLM-extracted fields; falls back to heuristics ----
export function enrichCall(c) {
  const all = textOf(c);
  const utext = userText(c);
  const turns = c.num_turns || (c.transcript || []).length;
  const hasPhone = !!c.caller_phone;

  // Prefer clean fields extracted by the backend LLM; else detect from transcript.
  const location = c.location || detectLocation(utext);
  const type = c.property_type || detectType(utext);
  const budget = c.budget_mid_inr
    ? { min: c.budget_min_inr, max: c.budget_max_inr, mid: c.budget_mid_inr }
    : parseBudget(utext);
  const wantsVisit = c.wants_site_visit != null
    ? c.wants_site_visit
    : /(visit|appointment|site|dekhna|dekhne|aana|aaunga|aaungi)/i.test(utext);
  const urgent = /(urgent|aaj|abhi|jaldi|turant|today|immediately)/i.test(utext);
  const askedLoan = /(loan|emi|finance|kist)/i.test(utext);

  // Lead score (0-100) from REAL signals — phone +25, visit +25, budget +20,
  // location +10, engaged(>=8 turns) +20.
  let score = 0;
  if (hasPhone) score += 25;
  if (wantsVisit) score += 25;
  if (budget) score += 20;
  if (location) score += 10;
  if (turns >= 8) score += 20;
  score = Math.min(100, score);
  const tier = score >= 70 ? "hot" : score >= 45 ? "warm" : "cold";

  const qualified = hasPhone && (wantsVisit || !!budget || !!location);

  const intent = c.intent || (wantsVisit ? "Site Visit" : askedLoan ? "Loan Enquiry"
    : budget || location || type ? "Property Enquiry" : "General Info");

  const outcome = wantsVisit ? "Site visit requested"
    : qualified ? "Follow-up needed" : "Information only";

  const reasons = [];
  if (hasPhone) reasons.push("Shared contact number");
  if (wantsVisit) reasons.push("Asked for a site visit");
  if (budget) reasons.push("Gave a budget range");
  if (location) reasons.push(`Mentioned ${location}`);
  if (turns >= 8) reasons.push("Long, engaged conversation");
  if (!reasons.length) reasons.push("Limited information shared");

  const objections = [];
  if (/(price|meheng|mehang|rate|expensive)/i.test(utext)) objections.push("Price concern");
  if (askedLoan) objections.push("Needs loan support");

  const recommendation = tier === "hot"
    ? "High intent — schedule a site visit within 24 hours."
    : tier === "warm"
    ? "Send property options and follow up in 2 days."
    : "Low urgency — add to nurture list.";

  return {
    ...c, turns, score, tier, qualified, intent, location, type,
    source: c.source || "Unknown",
    budget, budgetText: budget && budget.mid ? inr(budget.mid) : null,
    wantsVisit, urgent, askedLoan, outcome,
    sentiment: c.sentiment || (tier === "hot" ? "Positive" : "Neutral"),
    objections, reasons, recommendation,
    appointment: [c.appointment_date, c.appointment_time].filter(Boolean).join(" ")
      || c.appointment_when || (wantsVisit ? "Requested" : "Not booked"),
    // WhatsApp confirmation/reminder status (from backend whatsapp_store).
    waConfirm: c.whatsapp?.confirmation?.status || null,
    waConfirmAt: c.whatsapp?.confirmation?.ts || null,
    waReminders: c.whatsapp?.reminders || [],
  };
}

// WhatsApp aggregate metrics for Analytics.
export function whatsappStats(calls) {
  const sent = (s) => s === "sent" || s === "logged";
  let confirmations = 0, reminders = 0, scheduled = 0;
  for (const c of calls) {
    if (sent(c.waConfirm)) confirmations++;
    for (const r of c.waReminders || []) {
      if (sent(r.status)) reminders++;
      else if (r.status === "scheduled") scheduled++;
    }
  }
  return { confirmations, reminders, scheduled };
}

// ============================ AGGREGATE METRICS ============================

export function summarize(calls) {
  const qualified = calls.filter((c) => c.qualified);
  const visits = calls.filter((c) => c.wantsVisit);
  const urgent = calls.filter((c) => c.wantsVisit && c.urgent);
  // Revenue Opportunity = Σ midpoint of each qualified lead's CAPTURED budget.
  // Pipeline/stated-demand figure, not booked revenue. Leads without a captured
  // budget contribute 0 (we never assume a value).
  const revenue = qualified.reduce((s, c) => s + (c.budget ? c.budget.mid : 0), 0);
  const withBudget = qualified.filter((c) => c.budget).length;
  return {
    callsHandled: calls.length,
    qualifiedLeads: qualified.length,
    visitsBooked: visits.length,
    urgentFollowups: urgent.length,
    revenueOpportunity: revenue,
    revenueFromCount: withBudget, // how many leads the revenue is based on
  };
}

export function funnel(calls) {
  const conversations = calls.filter((c) => c.turns >= 2).length;
  const qualified = calls.filter((c) => c.qualified).length;
  const visits = calls.filter((c) => c.wantsVisit).length;
  return [
    { stage: "Calls", value: calls.length, color: "#7c6cf6" },
    { stage: "Conversations", value: conversations, color: "#5b5bf0" },
    { stage: "Qualified Leads", value: qualified, color: "#3b82f6" },
    { stage: "Site Visits", value: visits, color: "#10b981" },
    // "Deals Closed" needs CRM input we don't have yet — omitted, not faked.
  ];
}

function freq(calls, getter) {
  const map = {};
  for (const c of calls) {
    const v = getter(c);
    if (v) map[v] = (map[v] || 0) + 1;
  }
  return Object.entries(map)
    .map(([name, value]) => ({ name, value }))
    .sort((a, b) => b.value - a.value);
}

export const topLocations = (calls) => freq(calls, (c) => c.location);
export const topTypes = (calls) => freq(calls, (c) => c.type);
// Lead source breakdown (every lead has a source; default "Unknown").
export const bySource = (calls) => freq(calls, (c) => c.source || "Unknown");

export function leadQuality(calls) {
  const q = calls.filter((c) => c.qualified);
  return {
    hot: q.filter((c) => c.tier === "hot").length,
    warm: q.filter((c) => c.tier === "warm").length,
    cold: q.filter((c) => c.tier === "cold").length,
  };
}

// Insights only when there's enough signal (>= MIN_CALLS_FOR_INSIGHTS).
export function insights(calls) {
  if (calls.length < MIN_CALLS_FOR_INSIGHTS) return [];
  const out = [];
  const types = topTypes(calls);
  if (types[0]) {
    const pct = Math.round((types[0].value / calls.length) * 100);
    out.push({ it: `${pct}% of callers asked for ${types[0].name}`, id: "Most requested property type" });
  }
  const locs = topLocations(calls);
  if (locs[0]) out.push({ it: `${locs[0].name} sabse zyada demand mein hai`, id: `${locs[0].value} callers` });
  const loan = calls.filter((c) => c.askedLoan).length;
  if (loan) {
    const pct = Math.round((loan / calls.length) * 100);
    out.push({ it: `${pct}% callers ne home loan poocha`, id: "Tag for finance follow-up" });
  }
  const urgent = calls.filter((c) => c.wantsVisit && c.urgent).length;
  if (urgent) out.push({ it: `${urgent} callers ne urgent site visit maanga`, id: "Action needed within 24h" });
  return out;
}

// Last 7 days: calls + qualified leads, from real timestamps.
export function dailySeries(calls) {
  const days = [];
  const now = new Date();
  for (let i = 6; i >= 0; i--) {
    const d = new Date(now);
    d.setDate(now.getDate() - i);
    const key = d.toISOString().slice(0, 10);
    const dayCalls = calls.filter((c) => (c.started_at || "").slice(0, 10) === key);
    days.push({
      d: d.toLocaleDateString("en-IN", { weekday: "short" }),
      calls: dayCalls.length,
      leads: dayCalls.filter((c) => c.qualified).length,
    });
  }
  return days;
}

// Yesterday's summary (real). Returns null if zero calls yesterday.
export function yesterdaySummary(calls) {
  const y = new Date(); y.setDate(y.getDate() - 1);
  const key = y.toISOString().slice(0, 10);
  const dc = calls.filter((c) => (c.started_at || "").slice(0, 10) === key);
  if (!dc.length) return null;
  const s = summarize(dc);
  const types = topTypes(dc), locs = topLocations(dc);
  const demand = types[0] && locs[0] ? `${types[0].name} in ${locs[0].name}`
    : types[0] ? types[0].name : locs[0] ? locs[0].name : null;
  return { calls: s.callsHandled, qualified: s.qualifiedLeads, visits: s.visitsBooked, demand, revenue: s.revenueOpportunity };
}

export function topDemand(calls) {
  const types = topTypes(calls), locs = topLocations(calls);
  if (types[0] && locs[0]) return `${types[0].name} in ${locs[0].name}`;
  if (types[0]) return types[0].name;
  if (locs[0]) return locs[0].name;
  return null;
}

// Leads derived from qualified calls (newest first).
export function leadsFromCalls(calls) {
  return calls.filter((c) => c.qualified)
    .sort((a, b) => (b.started_at || "").localeCompare(a.started_at || ""))
    .map((c) => ({
      id: c.id, name: c.caller_name || "Unknown caller", phone: c.caller_phone || "—",
      budget: c.budgetText || "—", location: c.location || "—", type: c.type || "—",
      tier: c.tier, score: c.score, when: c.started_at,
      source: c.source || "Unknown",
      waConfirm: c.waConfirm, waConfirmAt: c.waConfirmAt,
    }));
}

// Upcoming "appointments" = calls where a site visit was requested.
// Uses the RESOLVED appointment date (falls back to call time if unresolved).
export function appointmentsFromCalls(calls) {
  return calls.filter((c) => c.wantsVisit)
    .sort((a, b) => (b.appointment_date || b.started_at || "").localeCompare(a.appointment_date || a.started_at || ""))
    .map((c) => ({
      id: c.id, name: c.caller_name || "Caller", phone: c.caller_phone,
      area: c.location || "—", type: c.type || "Site visit",
      when: c.appointment_date || c.started_at,
      time: c.appointment_time || null,
      requestedAt: c.started_at,
      resolved: !!c.appointment_date,
      waConfirm: c.waConfirm,
      waReminders: (c.waReminders || []).length,
    }));
}
