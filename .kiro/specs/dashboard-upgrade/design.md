# Dashboard Upgrade — Design

## Goal
Upgrade the existing React dashboard (`dashboard-ui/`) so every page answers:
**"What did my AI do for my business today?"** — WhatsApp-simple, for small real-estate
agencies. Build on the current implementation; do not rebuild the design system.

## Principles
- Keep the existing design language (dark sidebar, light content, Inter, Recharts, card system).
- Remove anything a small agency owner wouldn't use weekly.
- Revenue & action visibility over raw metrics.

## Current base (reused as-is)
- `components/`: Sidebar, Topbar, CallDrawer, ui (Panel/Badge/Avatar/states), charts
- `pages/`: Overview, Calls, Leads, Appointments, Analytics
- `data/mock.js`, backend `dashboard.py` (`/api/calls`), `call_store.py`

---

## 1. Overview — simplify + Daily AI Summary
**Keep:** Lead Funnel, AI Insights, High-Intent Leads, Upcoming Appointments.
**Improve:** Reduce KPI row from 5 → **4** (Qualified Leads, Site Visits Booked, Revenue
Opportunity, Calls Handled). Drop "Conversion Rate" KPI (move to Analytics).
**Add:** `DailySummary` hero card at top of page.

`DailySummary` (new component):
- Greeting: "Good Morning, Shree Balaji 👋" (time-aware).
- Yesterday line: Calls Handled · Qualified Leads · Site Visits Booked.
- Top Demand: "2BHK in Danapur".
- **Actions Required**: "3 Hot Leads Need Follow-Up" → button scrolls/links to Leads (hot filter).
- Style: full-width gradient panel (brand → soft), white text on left, stat pills on right.
- Data: derived from KPIS + LEADS mock (count hot leads) for MVP.

## 2. Calls — premium Call Detail drawer (hero page)
**Keep:** table (Caller, Duration, Intent, Lead Score, Status, Date) + real `/api/calls`.
**Improve `CallDrawer`** — add structured sections in this order:
1. Header (name, phone, time) + status pills (tier+score, intent, duration) — *exists*
2. **Recording player** (waveform + play) — *exists*
3. **AI Summary** — *exists*
4. **Lead Quality + Score Explanation** (NEW): tier badge + 2–3 bullet reasons
   (e.g. "Shared phone number", "Asked for site visit", "Clear budget").
5. **Extracted Customer Info** (NEW richer): Name, Phone, Budget, Preferred Location,
   Property Type, Appointment Status.
6. **Call Outcome** (NEW): e.g. "Site visit booked" / "Follow-up needed" / "Info only".
7. **Sentiment** (NEW): Positive / Neutral / Negative pill + 1-line note.
8. **Objections Mentioned** (NEW): chips e.g. "Price concern", "Location far".
9. **Follow-up Recommendation** (NEW box, exists partially) — clear next action + CTA.
10. Full Transcript — *exists*.

Implementation: derive new fields (budget, location, type, sentiment, objections, outcome,
score-reasons) via a small `enrichCall()` helper (heuristics from transcript + mock) so the
drawer looks complete on both real and demo calls. No backend change required for MVP.

## 3. Leads — simplify to a clean actionable list
**Remove:** 3-column Kanban board complexity.
**Replace with:** filter chips (All / Hot / Warm / Cold) + a clean **table**:
Name · Budget · Location · Property Type · Status(Hot/Warm/Cold) · **Actions**.
Actions per row: **Call**, **Schedule Visit**, **Mark Closed** (buttons; MVP = local state toggle + toast).
Keep Avatar + score color. No drag-drop, no multi-view.

## 4. Appointments — keep calendar, add 2 actions
**Keep:** month calendar + "Next Up" list.
**Add:** clicking an appointment opens a tiny popover/row action with **Reschedule** and
**Mark Completed** (MVP = local state: completed appts get a check + muted style). Nothing else.

## 5. Analytics — revenue-focused only
**Remove:** AI Success donut, AI performance/technical metrics.
**Keep:** Calls per Day, Qualified Leads per Day, Site Visits (add), Revenue Opportunity trend.
4 KPI strip on top (Calls, Qualified Leads, Site Visits, Revenue Opportunity) + 2–3 charts.

## 6. Settings — new lightweight page
New `pages/Settings.jsx` + sidebar nav item (replace the "AI Insights" extra item).
Sections (simple forms, MVP = local state, "Save" shows toast):
- **AI Voice Selection** (dropdown: Arushi / Ritu / Priya / Manisha…)
- **Business Hours** (open/close time + working days)
- **Spreadsheet Connection** (Google Sheet URL field + Connect button)
- **Team Members** (list + add member name/phone/role)
- **Notification Settings** (toggles: new hot lead, site visit booked, daily summary)
Do NOT add: API keys, webhooks, audit logs, RBAC, advanced config.

## Sidebar nav (final)
Overview · Calls · Leads · Appointments · Analytics · **Settings**
(remove the separate "AI Insights" nav button — insights live on Overview.)

## Shared additions
- `components/ui.jsx`: add `Toast` (lightweight, top-right, auto-dismiss) + `useToast`.
- `data/mock.js`: extend leads/calls with budget/location/type/sentiment/objections fields
  and add `enrichCall()` helper.
- Reuse existing Panel/Badge/Avatar/charts everywhere.

## Data requirements
- MVP runs on existing mock data + real `/api/calls`. No DB/schema changes required.
- (Later/real) `call_store.py` can persist enriched fields (sentiment, objections, outcome,
  lead score, budget/location/type) when telephony + LLM-extraction is wired. Out of scope now.

## Build order (page-by-page)
1. Shared: Toast + mock data extensions + `enrichCall()`
2. Overview (DailySummary + 4 KPIs)
3. Calls drawer (premium sections)
4. Leads (simple table + actions)
5. Analytics (revenue-only)
6. Settings (new page) + Sidebar nav
7. Appointments (reschedule / mark completed)
