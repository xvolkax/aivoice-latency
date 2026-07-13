import React, { useState } from "react";
import { Phone, CalendarPlus, CheckCircle2 } from "lucide-react";
import { Avatar, Badge, Panel, Loading, ErrorState, Empty, fmtTime, toast } from "../components/ui";
import { useCalls } from "../data/useCalls";
import { leadsFromCalls } from "../data/metrics";

const TIERS = [
  { id: "all", label: "All" },
  { id: "hot", label: "Hot", color: "#ef4444" },
  { id: "warm", label: "Warm", color: "#f59e0b" },
  { id: "cold", label: "Cold", color: "#3b82f6" },
];

export default function Leads() {
  const { calls, state, reload } = useCalls();
  const [filter, setFilter] = useState("all");
  const [closed, setClosed] = useState({});

  const leads = leadsFromCalls(calls);
  const rows = leads.filter((l) => filter === "all" || l.tier === filter);

  if (state === "loading") return <div className="content"><Loading rows={6} /></div>;
  if (state === "error") return <div className="content"><Panel><ErrorState onRetry={reload} /></Panel></div>;

  return (
    <div className="content">
      <div style={{ display: "flex", gap: 8, marginBottom: 16 }}>
        {TIERS.map((t) => (
          <button key={t.id} className="chip" onClick={() => setFilter(t.id)}
            style={filter === t.id ? { borderColor: t.color || "#5b5bf0", color: t.color || "#5b5bf0" } : {}}>
            {t.color && <span className="dot" style={{ background: t.color }} />}{t.label}
          </button>
        ))}
      </div>

      <Panel pad={false}>
        {leads.length ? (
          <div className="scrollx">
            <table className="tbl">
              <thead><tr>
                <th>Name</th><th>Budget</th><th>Location</th><th>Property Type</th><th>WhatsApp</th><th>Status</th><th>Actions</th>
              </tr></thead>
              <tbody>
                {rows.map((l, i) => (
                  <tr key={l.id} style={closed[l.id] ? { opacity: 0.5 } : {}}>
                    <td>
                      <div className="cellname">
                        <Avatar name={l.name} i={i} size={34} />
                        <div><div className="t1">{l.name}</div><div className="t2">{l.phone}</div></div>
                      </div>
                    </td>
                    <td>{l.budget}</td>
                    <td>{l.location}</td>
                    <td>{l.type}</td>
                    <td>{(l.waConfirm === "sent" || l.waConfirm === "logged")
                      ? <span className="t2" style={{ color: "#10b981", fontWeight: 600 }}>{l.waConfirmAt ? fmtTime(l.waConfirmAt) : "Sent"}</span>
                      : <span className="t2">—</span>}</td>
                    <td><Badge tone={l.tier}>{l.tier.toUpperCase()}</Badge></td>
                    <td>
                      {closed[l.id] ? (
                        <Badge tone="ok"><CheckCircle2 size={13} /> Closed</Badge>
                      ) : (
                        <div style={{ display: "flex", gap: 7 }}>
                          <button className="act-btn primary" onClick={() => toast(`Calling ${l.name}…`)}><Phone size={13} />Call</button>
                          <button className="act-btn" onClick={() => toast(`Site visit scheduled for ${l.name}`)}><CalendarPlus size={13} />Visit</button>
                          <button className="act-btn" onClick={() => { setClosed((c) => ({ ...c, [l.id]: true })); toast(`${l.name} marked closed`); }}>Close</button>
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty title="Abhi koi lead nahi" msg="Jab koi caller number aur interest share karega, woh qualified lead ban ke yahan aayega." />
        )}
      </Panel>
    </div>
  );
}
