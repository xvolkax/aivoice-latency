import React from "react";
import {
  ResponsiveContainer, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip,
  AreaChart, Area, LineChart, Line, Cell,
} from "recharts";

const AX = { fontSize: 11, fill: "#8b90a3" };
const tip = {
  contentStyle: { borderRadius: 12, border: "1px solid #eceef3", boxShadow: "0 8px 24px rgba(16,24,40,.12)", fontSize: 12 },
};

export function ActivityChart({ data }) {
  return (
    <ResponsiveContainer width="100%" height={230}>
      <BarChart data={data} barGap={6}>
        <CartesianGrid vertical={false} stroke="#f0f1f6" />
        <XAxis dataKey="d" tick={AX} axisLine={false} tickLine={false} />
        <YAxis tick={AX} axisLine={false} tickLine={false} width={28} />
        <Tooltip {...tip} cursor={{ fill: "#f7f8fb" }} />
        <Bar dataKey="calls" name="Calls" fill="#5b5bf0" radius={[6, 6, 0, 0]} maxBarSize={26} />
        <Bar dataKey="leads" name="Leads" fill="#10b981" radius={[6, 6, 0, 0]} maxBarSize={26} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function LeadsArea({ data }) {
  return (
    <ResponsiveContainer width="100%" height={230}>
      <AreaChart data={data}>
        <defs>
          <linearGradient id="ga" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#5b5bf0" stopOpacity={0.35} />
            <stop offset="100%" stopColor="#5b5bf0" stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid vertical={false} stroke="#f0f1f6" />
        <XAxis dataKey="d" tick={AX} axisLine={false} tickLine={false} />
        <YAxis tick={AX} axisLine={false} tickLine={false} width={28} />
        <Tooltip {...tip} />
        <Area type="monotone" dataKey="leads" stroke="#5b5bf0" strokeWidth={2.5} fill="url(#ga)" />
      </AreaChart>
    </ResponsiveContainer>
  );
}

export function ConvLine({ data }) {
  return (
    <ResponsiveContainer width="100%" height={230}>
      <LineChart data={data}>
        <CartesianGrid vertical={false} stroke="#f0f1f6" />
        <XAxis dataKey="d" tick={AX} axisLine={false} tickLine={false} />
        <YAxis tick={AX} axisLine={false} tickLine={false} width={32} unit="%" />
        <Tooltip {...tip} />
        <Line type="monotone" dataKey="v" name="Conversion" stroke="#10b981" strokeWidth={3} dot={{ r: 4, fill: "#10b981" }} />
      </LineChart>
    </ResponsiveContainer>
  );
}

export function HBars({ data, color = "#5b5bf0" }) {
  const max = Math.max(...data.map((d) => d.value));
  return (
    <div>
      {data.map((d, i) => (
        <div key={i} style={{ marginBottom: 14 }}>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12.5, marginBottom: 6 }}>
            <span style={{ fontWeight: 600 }}>{d.name}</span>
            <span style={{ color: "#8b90a3", fontWeight: 600 }}>{d.value}</span>
          </div>
          <div style={{ height: 8, background: "#f0f1f6", borderRadius: 999 }}>
            <div style={{ width: (d.value / max) * 100 + "%", height: "100%", borderRadius: 999, background: color }} />
          </div>
        </div>
      ))}
    </div>
  );
}

export function Funnel({ data }) {
  const max = data[0].value;
  return (
    <div className="funnel">
      {data.map((s, i) => {
        const pct = Math.round((s.value / max) * 100);
        const conv = i > 0 ? Math.round((s.value / data[i - 1].value) * 100) : 100;
        return (
          <div className="fstage" key={i}>
            <div className="fbar" style={{ width: pct + "%", background: s.color }}>{s.value}</div>
            <div className="fmeta">
              <b>{s.stage}</b>
              <div><span>{i > 0 ? conv + "% conversion" : "entry point"}</span></div>
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function Donut({ value, label }) {
  const r = 54, c = 2 * Math.PI * r, off = c - (value / 100) * c;
  return (
    <div style={{ position: "relative", width: 140, height: 140, margin: "0 auto" }}>
      <svg width="140" height="140" style={{ transform: "rotate(-90deg)" }}>
        <circle cx="70" cy="70" r={r} fill="none" stroke="#f0f1f6" strokeWidth="14" />
        <circle cx="70" cy="70" r={r} fill="none" stroke="#10b981" strokeWidth="14"
          strokeDasharray={c} strokeDashoffset={off} strokeLinecap="round" />
      </svg>
      <div style={{ position: "absolute", inset: 0, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center" }}>
        <div style={{ fontSize: 26, fontWeight: 800 }}>{value}%</div>
        <div style={{ fontSize: 11, color: "#8b90a3", fontWeight: 600 }}>{label}</div>
      </div>
    </div>
  );
}
