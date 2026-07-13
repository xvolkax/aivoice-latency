import React, { useState } from "react";
import { X, Plus, Check } from "lucide-react";

// ---- Labelled field wrapper ----
export function Field({ label, hint, children }) {
  return (
    <div className="fld">
      <label className="fld-l">{label}</label>
      {hint && <div className="fld-h">{hint}</div>}
      {children}
    </div>
  );
}

// ---- Text input ----
export function Text({ value, onChange, placeholder, type = "text" }) {
  return (
    <input className="fin" type={type} value={value || ""} placeholder={placeholder}
      onChange={(e) => onChange(e.target.value)} />
  );
}

// ---- Multi-line ----
export function Area({ value, onChange, placeholder, rows = 4 }) {
  return (
    <textarea className="fin" rows={rows} value={value || ""} placeholder={placeholder}
      onChange={(e) => onChange(e.target.value)} style={{ resize: "vertical", lineHeight: 1.5 }} />
  );
}

// ---- Tag / chip list (areas served, property types, etc.) ----
export function Tags({ value = [], onChange, placeholder = "Type and press Enter" }) {
  const [draft, setDraft] = useState("");
  const add = () => {
    const v = draft.trim();
    if (v && !value.includes(v)) onChange([...value, v]);
    setDraft("");
  };
  return (
    <div className="tags">
      {value.map((t, i) => (
        <span className="tag" key={i}>
          {t}
          <button onClick={() => onChange(value.filter((_, j) => j !== i))}><X size={12} /></button>
        </span>
      ))}
      <div className="tag-in">
        <input value={draft} placeholder={placeholder}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); add(); } }} />
        {draft.trim() && <button className="tag-add" onClick={add}><Plus size={13} /></button>}
      </div>
    </div>
  );
}

// ---- Selectable option cards (persona tone) ----
export function ChoiceCards({ options, value, onChange }) {
  return (
    <div className="choices">
      {options.map((o) => (
        <button key={o.id} className={"choice" + (value === o.id ? " on" : "")}
          onClick={() => onChange(o.id)}>
          <div className="choice-top">
            <span className="choice-t">{o.title}</span>
            {value === o.id && <Check size={15} className="choice-ck" />}
          </div>
          <div className="choice-d">{o.desc}</div>
        </button>
      ))}
    </div>
  );
}

// ---- Save button row ----
export function SaveBar({ onSave, saving, label = "Save changes" }) {
  return (
    <div className="savebar">
      <button className="btn" onClick={onSave} disabled={saving}>
        {saving ? "Saving…" : label}
      </button>
    </div>
  );
}

// ---- Page intro header (title + helper text) ----
export function SetupIntro({ title, children }) {
  return (
    <div className="setup-intro">
      <h2>{title}</h2>
      <p>{children}</p>
    </div>
  );
}

// ---- Connection status pill ----
export function StatusPill({ connected }) {
  return (
    <span className={"conn " + (connected ? "on" : "")}>
      <i /> {connected ? "Connected" : "Not connected"}
    </span>
  );
}

// ---- "Recommended" / "Coming Soon" small badge ----
export function TagBadge({ kind = "rec", children }) {
  return <span className={"tagbadge " + kind}>{children}</span>;
}

// ---- Setup Progress (self-contained; guides the fastest path to go-live) ----
import { useEffect as _ue, useState as _us } from "react";
import { Check as _Check, Circle as _Circle, Rocket } from "lucide-react";

export function SetupProgress() {
  const [cfg, setCfg] = _us(null);
  _ue(() => { fetch("/api/config").then((r) => r.json()).then(setCfg).catch(() => {}); }, []);
  if (!cfg) return null;

  const bp = cfg.businessProfile || {};
  const crm = cfg.crm || {};
  const nav = (p) => window.dispatchEvent(new CustomEvent("kiro-nav", { detail: p }));
  const steps = [
    { label: "Business Profile", done: !!(bp.companyName && (bp.areasServed?.length || bp.propertyTypes?.length)), go: "ai-business" },
    { label: "AI Persona", done: !!cfg.persona?.tone, go: "ai-persona" },
    { label: "Knowledge Sheet connected", done: !!crm.knowledgeSheetUrl, go: "ai-crm" },
    { label: "Lead Sheet connected", done: !!crm.leadSheetUrl, go: "ai-crm" },
    { label: "Call Routing", done: !!cfg.callRouting?.forwardingNumber, go: "ai-routing" },
  ];
  const done = steps.filter((s) => s.done).length;
  const pct = Math.round((done / steps.length) * 100);

  return (
    <div className="setup-prog">
      <div className="sp-head">
        <div className="sp-title"><Rocket size={16} /> Setup Progress</div>
        <div className="sp-pct">{pct}% complete</div>
      </div>
      <div className="sp-bar"><i style={{ width: pct + "%" }} /></div>
      <div className="sp-steps">
        {steps.map((s) => (
          <button key={s.label} className={"sp-step" + (s.done ? " done" : "")} onClick={() => nav(s.go)}>
            {s.done ? <_Check size={15} /> : <_Circle size={15} />}{s.label}
          </button>
        ))}
      </div>
      {pct === 100 && <div className="sp-live"><Rocket size={14} /> Sab ready! Aap live ja sakte hain.</div>}
    </div>
  );
}
