import React from "react";
import { Phone, Users, MapPin, IndianRupee, MessageCircle, BellRing } from "lucide-react";
import { Panel, Loading, ErrorState, Empty } from "../components/ui";
import { ActivityChart, LeadsArea, HBars } from "../components/charts";
import { useCalls } from "../data/useCalls";
import { summarize, dailySeries, topLocations, topTypes, bySource, whatsappStats, inr } from "../data/metrics";

export default function Analytics() {
  const { calls, state, reload } = useCalls();
  if (state === "loading") return <div className="content"><Loading rows={6} /></div>;
  if (state === "error") return <div className="content"><Panel><ErrorState onRetry={reload} /></Panel></div>;

  const s = summarize(calls);
  const daily = dailySeries(calls);
  const locs = topLocations(calls);
  const types = topTypes(calls);
  const sources = bySource(calls);
  const wa = whatsappStats(calls);

  const KPIS = [
    { label: "Calls Handled", value: s.callsHandled, icon: Phone, bg: "#eef0fe", fg: "#5b5bf0" },
    { label: "Qualified Leads", value: s.qualifiedLeads, icon: Users, bg: "#f3f0ff", fg: "#7c6cf6" },
    { label: "Site Visits Booked", value: s.visitsBooked, icon: MapPin, bg: "#eff6ff", fg: "#3b82f6" },
    { label: "Revenue Opportunity", value: inr(s.revenueOpportunity), icon: IndianRupee, bg: "#fff8ec", fg: "#f59e0b" },
    { label: "WhatsApp Confirmations", value: wa.confirmations, icon: MessageCircle, bg: "#ecfdf5", fg: "#10b981" },
    { label: "Reminders Sent", value: wa.reminders, icon: BellRing, bg: "#fef2f2", fg: "#ef4444" },
  ];

  return (
    <div className="content">
      <div className="kpi-grid">
        {KPIS.map((k, i) => (
          <div className="kpi" key={i}>
            <div className="ic" style={{ background: k.bg, color: k.fg }}><k.icon size={19} /></div>
            <div className="lbl">{k.label}</div>
            <div className="val">{k.value}</div>
          </div>
        ))}
      </div>

      <div className="grid g-2b">
        <Panel title="Calls per Day" sub="Last 7 days">
          {calls.length ? <ActivityChart data={daily} /> : <Empty title="Abhi data nahi" msg="Calls aane par chart bharega." />}
        </Panel>
        <Panel title="Qualified Leads per Day">
          {calls.length ? <LeadsArea data={daily} /> : <Empty title="Abhi data nahi" msg="Qualified leads yahan track honge." />}
        </Panel>
      </div>

      <div className="grid g-2b">
        <Panel title="Most Requested Locations" sub="Callers ne jo areas maange">
          {locs.length ? <HBars data={locs} color="#5b5bf0" /> : <Empty title="Abhi koi location data nahi" msg="Transcripts se areas yahan aayenge." />}
        </Panel>
        <Panel title="Most Requested Property Types">
          {types.length ? <HBars data={types} color="#10b981" /> : <Empty title="Abhi koi type data nahi" msg="2BHK/plot demand yahan dikhega." />}
        </Panel>
      </div>

      <div className="grid">
        <Panel title="Lead Sources" sub="Har lead kahan se aaya (Facebook, Google, Website, WhatsApp, Referral...)">
          {sources.length ? <HBars data={sources} color="#f59e0b" /> : <Empty title="Abhi koi source data nahi" msg="Har lead ka source yahan track hoga." />}
        </Panel>
      </div>
    </div>
  );
}
