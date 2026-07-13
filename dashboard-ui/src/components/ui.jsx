import React from "react";
import { Inbox, AlertTriangle, RefreshCw } from "lucide-react";
import { avatarColor } from "../data/mock";

export const initials = (n = "") =>
  n.split(" ").map((w) => w[0]).slice(0, 2).join("").toUpperCase() || "?";

export const fmtDur = (s = 0) => `${Math.floor(s / 60)}m ${s % 60}s`;

export const fmtTime = (iso) => {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
};

export function Avatar({ name, i = 0, size = 38 }) {
  return (
    <div className="av-sm" style={{ background: avatarColor(i), width: size, height: size, fontSize: size * 0.34 }}>
      {initials(name)}
    </div>
  );
}

export function Panel({ title, sub, action, children, pad = true }) {
  return (
    <div className="panel">
      {(title || action) && (
        <div className="ph">
          <div>
            {title && <h3>{title}</h3>}
            {sub && <div className="sub">{sub}</div>}
          </div>
          {action}
        </div>
      )}
      <div className={pad ? "pb" : ""}>{children}</div>
    </div>
  );
}

export function Badge({ tone = "gray", children }) {
  return <span className={`badge b-${tone}`}>{children}</span>;
}

export const tierTone = (t) => (t === "hot" ? "hot" : t === "warm" ? "warm" : "cold");
export const tierColor = (t) => (t === "hot" ? "#ef4444" : t === "warm" ? "#f59e0b" : "#3b82f6");

export function ScoreBar({ score }) {
  const c = score >= 75 ? "#ef4444" : score >= 55 ? "#f59e0b" : "#3b82f6";
  return (
    <div>
      <b style={{ color: c, fontSize: 13 }}>{score}</b>
      <div className="scorebar"><i style={{ width: score + "%", background: c }} /></div>
    </div>
  );
}

export function Loading({ rows = 5 }) {
  return (
    <div style={{ padding: 20 }}>
      <div className="skel" style={{ height: 16, width: "40%", marginBottom: 18 }} />
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} style={{ display: "flex", gap: 12, marginBottom: 14 }}>
          <div className="skel" style={{ width: 38, height: 38, borderRadius: 10 }} />
          <div style={{ flex: 1 }}>
            <div className="skel" style={{ height: 12, width: "55%", marginBottom: 8 }} />
            <div className="skel" style={{ height: 10, width: "30%" }} />
          </div>
        </div>
      ))}
    </div>
  );
}

export function Empty({ title = "Kuch nahi mila", msg = "Jab data aayega, yahan dikhega." }) {
  return (
    <div className="empty">
      <div className="ei"><Inbox size={24} color="#8b90a3" /></div>
      <h4>{title}</h4>
      <div>{msg}</div>
    </div>
  );
}

export function ErrorState({ onRetry }) {
  return (
    <div className="error">
      <div className="ei"><AlertTriangle size={24} color="#ef4444" /></div>
      <h4>Data load nahi ho paya</h4>
      <div style={{ marginBottom: 16 }}>Backend se connect nahi ho saka.</div>
      {onRetry && (
        <button className="btn" onClick={onRetry}>
          <RefreshCw size={14} style={{ marginRight: 6, verticalAlign: "-2px" }} />Retry
        </button>
      )}
    </div>
  );
}

import { useEffect as _useEffect, useState as _useState } from "react";
import { CheckCircle2 } from "lucide-react";

export function toast(msg) {
  window.dispatchEvent(new CustomEvent("app-toast", { detail: msg }));
}

export function Toaster() {
  const [items, setItems] = _useState([]);
  _useEffect(() => {
    const on = (e) => {
      const id = Math.random().toString(36).slice(2);
      setItems((x) => [...x, { id, msg: e.detail }]);
      setTimeout(() => setItems((x) => x.filter((i) => i.id !== id)), 2600);
    };
    window.addEventListener("app-toast", on);
    return () => window.removeEventListener("app-toast", on);
  }, []);
  return (
    <div className="toaster">
      {items.map((i) => (
        <div className="toast" key={i.id}>
          <CheckCircle2 size={16} color="#10b981" />
          <span>{i.msg}</span>
        </div>
      ))}
    </div>
  );
}
