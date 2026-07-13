import React, { useState, useEffect, useRef } from "react";
import { Play, Pause, Upload, Trash2, RefreshCw, Phone } from "lucide-react";
import { Panel, toast } from "../components/ui";

const STATUS_COLORS = {
  queued: "#8b90a3", calling: "#3b82f6", retry: "#f59e0b",
  done: "#10b981", failed: "#ef4444",
};

function parseLeads(text) {
  // One lead per line: "phone" or "phone, name" or "name, phone".
  const leads = [];
  for (const raw of (text || "").split("\n")) {
    const line = raw.trim();
    if (!line) continue;
    const parts = line.split(/[,\t]/).map((s) => s.trim()).filter(Boolean);
    let phone = "", name = "";
    for (const p of parts) {
      if (/[0-9]{6,}/.test(p.replace(/\D/g, ""))) phone = p;
      else name = name ? name + " " + p : p;
    }
    if (!phone && parts.length) phone = parts[0];
    if (phone) leads.push({ phone, name });
  }
  return leads;
}

export default function Campaign() {
  const [text, setText] = useState("");
  const [data, setData] = useState({ running: false, total: 0, by_status: {}, jobs: [] });
  const [busy, setBusy] = useState(false);
  const timer = useRef(null);

  const load = async () => {
    try {
      const r = await fetch("/api/dialer/status");
      setData(await r.json());
    } catch { /* ignore */ }
  };

  useEffect(() => {
    load();
    timer.current = setInterval(load, 3000);
    return () => clearInterval(timer.current);
  }, []);

  const post = async (url, body) => {
    setBusy(true);
    try {
      const r = await fetch(url, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: body ? JSON.stringify(body) : "{}",
      });
      const d = await r.json();
      setData(d);
      return d;
    } catch { toast("Request failed"); }
    finally { setBusy(false); }
  };

  const addLeads = async () => {
    const leads = parseLeads(text);
    if (!leads.length) return toast("Koi valid number nahi mila");
    const d = await post("/api/dialer/add", { leads });
    if (d) { toast(`${d.added} leads added`); setText(""); }
  };

  const run = async () => { await post("/api/dialer/run"); toast("Dialer started"); };
  const pause = async () => { await post("/api/dialer/pause"); toast("Dialer paused"); };
  const clear = async () => { const d = await post("/api/dialer/clear"); if (d) toast(`${d.removed} cleared`); };

  const s = data.by_status || {};
  const jobs = data.jobs || [];

  return (
    <div className="content" style={{ maxWidth: 900 }}>
      <Panel title="Outbound Campaign" sub="Leads ki list daalein — Priya ek-ek ko call karegi (retry ke saath)"
        action={
          <div style={{ display: "flex", gap: 8 }}>
            {data.running
              ? <button className="act-btn" onClick={pause} disabled={busy}><Pause size={13} />Pause</button>
              : <button className="act-btn primary" onClick={run} disabled={busy}><Play size={13} />Start</button>}
            <button className="act-btn" onClick={load}><RefreshCw size={13} /></button>
          </div>
        }>
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginBottom: 14 }}>
          <span className={"conn " + (data.running ? "on" : "")}><i />{data.running ? "Dialing" : "Paused"}</span>
          <Stat label="Total" val={data.total || 0} />
          <Stat label="Queued" val={(s.queued || 0) + (s.retry || 0)} c="#8b90a3" />
          <Stat label="Calling" val={s.calling || 0} c="#3b82f6" />
          <Stat label="Done" val={s.done || 0} c="#10b981" />
          <Stat label="Failed" val={s.failed || 0} c="#ef4444" />
        </div>

        <div className="lab" style={{ marginBottom: 6 }}>Numbers (ek line me ek — sirf number, ya "number, naam")</div>
        <textarea className="inp" style={{ width: "100%", minHeight: 120, fontFamily: "monospace" }}
          placeholder={"+919876543210, Rahul\n9123456780, Pooja\n+918887776665"}
          value={text} onChange={(e) => setText(e.target.value)} />
        <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
          <button className="btn" onClick={addLeads} disabled={busy}><Upload size={14} />Add to queue</button>
          <button className="act-btn" onClick={clear} disabled={busy}><Trash2 size={13} />Clear finished</button>
        </div>
      </Panel>

      <div style={{ height: 16 }} />
      <Panel title="Queue" sub={`${jobs.length} leads`}>
        {jobs.length === 0 && <div style={{ color: "#8b90a3", fontSize: 13 }}>Abhi queue khaali hai. Upar numbers add karein.</div>}
        {jobs.length > 0 && (
          <table className="tbl" style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
            <thead>
              <tr style={{ textAlign: "left", color: "#8b90a3" }}>
                <th style={{ padding: "6px 8px" }}>Number</th>
                <th style={{ padding: "6px 8px" }}>Name</th>
                <th style={{ padding: "6px 8px" }}>Status</th>
                <th style={{ padding: "6px 8px" }}>Attempts</th>
                <th style={{ padding: "6px 8px" }}>Last outcome</th>
              </tr>
            </thead>
            <tbody>
              {jobs.map((j) => (
                <tr key={j.phone} style={{ borderTop: "1px solid #23252f" }}>
                  <td style={{ padding: "6px 8px" }}><Phone size={12} style={{ verticalAlign: "-1px", marginRight: 5, color: "#8b90a3" }} />{j.phone}</td>
                  <td style={{ padding: "6px 8px" }}>{j.name || "—"}</td>
                  <td style={{ padding: "6px 8px", color: STATUS_COLORS[j.status] || "#8b90a3", fontWeight: 600 }}>{j.status}</td>
                  <td style={{ padding: "6px 8px" }}>{j.attempts}</td>
                  <td style={{ padding: "6px 8px", color: "#8b90a3" }}>{j.last_outcome || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Panel>
    </div>
  );
}

function Stat({ label, val, c }) {
  return (
    <div style={{ background: "#1a1c24", borderRadius: 8, padding: "6px 12px", minWidth: 70 }}>
      <div style={{ fontSize: 18, fontWeight: 700, color: c || "#e6e8ef" }}>{val}</div>
      <div style={{ fontSize: 11, color: "#8b90a3" }}>{label}</div>
    </div>
  );
}
