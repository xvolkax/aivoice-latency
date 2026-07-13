import React from "react";
import { Users, MapPin, Phone, IndianRupee, Sparkles, Clock, ArrowRight, Flame } from "lucide-react";
import { Panel, Avatar, Badge, Loading, ErrorState, Empty, fmtTime } from "../components/ui";
import { Funnel } from "../components/charts";
import { useCalls } from "../data/useCalls";
import {
  summarize, funnel, insights, leadsFromCalls, appointmentsFromCalls,
  yesterdaySummary, inr, MIN_CALLS_FOR_INSIGHTS,
} from "../data/metrics";

const greeting = () => {
  const h = new Date().getHours();
  return h < 12 ? "Good Morning" : h < 17 ? "Good Afternoon" : "Good Evening";
};

export default function Overview({ goToLeads }) {
  const { calls, state, reload } = useCalls();
  if (state === "loading") return <div className="content"><Loading rows={6} /></div>;
  if (state === "error") return <div className="content"><Panel><ErrorState onRetry={reload} /></Panel></div>;

  const s = summarize(calls);
  const ys = yesterdaySummary(calls);
  const fn = funnel(calls);
  const ins = insights(calls);
  const hot = leadsFromCalls(calls).filter((l) => l.tier === "hot");
  const appts = appointmentsFromCalls(calls);

  const KPIS = [
    { label: "Qualified Leads", value: s.qualifiedLeads, icon: Users, tone: ["#eef0fe", "#5b5bf0"] },
    { label: "Site Visits Booked", value: s.visitsBooked, icon: MapPin, tone: ["#ecfdf5", "#10b981"] },
    { label: "Calls Handled", value: s.callsHandled, icon: Phone, tone: ["#eff6ff", "#3b82f6"] },
    { label: "Revenue Opportunity", value: inr(s.revenueOpportunity), icon: IndianRupee, tone: ["#fff8ec", "#f59e0b"],
      sub: s.revenueFromCount ? `${s.revenueFromCount} leads ke budget se` : "Budget abhi capture nahi hua" },
  ];

  return (
    <div className="content">
      {/* Daily AI Summary — real */}
      <div className="daily">
        <div>
          <h2>{greeting()} 👋</h2>
          {ys ? (
            <>
              <div className="dsub">Kal aapke AI ne kya kiya:</div>
              <div className="demand">
                {ys.demand ? <>🔥 Top demand: <b>{ys.demand}</b></> : "🔍 Abhi demand pattern banne mein time lagega"}
                {ys.revenue > 0 && <> · 💰 <b>{inr(ys.revenue)}</b> opportunity</>}
              </div>
            </>
          ) : (
            <div className="dsub" style={{ marginTop: 6 }}>Kal koi call record nahi hui. Jaise hi calls aayengi, yahan summary dikhegi.</div>
          )}
          {hot.length > 0 && (
            <button className="action" onClick={goToLeads}>
              <Flame size={15} /> {hot.length} Hot Lead{hot.length > 1 ? "s" : ""} need follow-up <ArrowRight size={15} />
            </button>
          )}
        </div>
        {ys && (
          <div className="stats">
            <div className="dstat"><div className="n">{ys.calls}</div><div className="l">Calls</div></div>
            <div className="dstat"><div className="n">{ys.qualified}</div><div className="l">Qualified</div></div>
            <div className="dstat"><div className="n">{ys.visits}</div><div className="l">Visits</div></div>
          </div>
        )}
      </div>

      {/* KPIs — real counts */}
      <div className="kpi-grid">
        {KPIS.map((k, i) => (
          <div className="kpi" key={i}>
            <div className="ic" style={{ background: k.tone[0], color: k.tone[1] }}><k.icon size={19} /></div>
            <div className="lbl">{k.label}</div>
            <div className="val">{k.value}</div>
            {k.sub && <div className="t2" style={{ marginTop: 8 }}>{k.sub}</div>}
          </div>
        ))}
      </div>

      <div className="grid g-2">
        <Panel title="Lead Funnel" sub="Real calls se computed">
          {calls.length ? <Funnel data={fn} /> : <Empty title="Abhi koi call nahi" msg="Funnel pehli call ke baad dikhega." />}
        </Panel>
        <Panel title="AI Insights" sub="Patterns from your calls" action={<Sparkles size={16} color="#5b5bf0" />}>
          {ins.length ? ins.map((x, i) => (
            <div className="insight" key={i}>
              <div className="ii"><Sparkles size={16} /></div>
              <div><div className="it">{x.it}</div><div className="id">{x.id}</div></div>
            </div>
          )) : (
            <Empty title="Insights abhi nahi" msg={`Insights ${MIN_CALLS_FOR_INSIGHTS}+ calls ke baad aayenge (abhi ${calls.length}).`} />
          )}
        </Panel>
      </div>

      <div className="grid g-2">
        <Panel title="Hot Leads — follow up" action={<button className="link" onClick={goToLeads}>View all</button>}>
          {hot.length ? hot.slice(0, 5).map((l, i) => (
            <div className="row-item" key={l.id}>
              <Avatar name={l.name} i={i} />
              <div><div className="t1">{l.name}</div><div className="t2">{l.type} · {l.location} · {l.budget}</div></div>
              <div className="right"><Badge tone="hot">HOT · {l.score}</Badge></div>
            </div>
          )) : <Empty title="Koi hot lead nahi" msg="Qualified hot leads yahan dikhenge." />}
        </Panel>
        <Panel title="Site Visit Requests" action={<Clock size={16} color="#8b90a3" />}>
          {appts.length ? appts.slice(0, 5).map((a, i) => (
            <div className="row-item" key={a.id}>
              <div className="av-sm" style={{ background: "#5b5bf0" }}><MapPin size={16} /></div>
              <div><div className="t1">{a.name}</div><div className="t2">{a.type} · {a.area}</div></div>
              <div className="right"><div className="t2">{fmtTime(a.when)}</div></div>
            </div>
          )) : <Empty title="Koi site visit nahi" msg="Jab caller visit maangega, yahan dikhega." />}
        </Panel>
      </div>
    </div>
  );
}
