import React, { useState, useEffect } from "react";
import { Sheet, Boxes, Database, Lightbulb, Users, BookOpen, Lock, Copy, CheckCircle2, AlertCircle } from "lucide-react";
import { Panel, Loading, ErrorState, toast } from "../../components/ui";
import { Field, Text, SaveBar, SetupIntro, StatusPill, TagBadge, SetupProgress } from "../../components/setup";
import { useConfig } from "../../data/useConfig";

// Suggested columns/tabs shown as guidance (not enforced) — keeps setup simple.
const LEAD_COLS = ["Lead ID", "Name", "Phone", "Source", "Budget", "Location", "Property Type", "Lead Score", "Status", "Appointment", "Notes", "Created At"];
const KNOW_TABS = [
  { tab: "Properties", cols: ["Project Name", "Location", "Property Type", "Price", "Availability", "Description"] },
  { tab: "FAQs", cols: ["Question", "Answer"] },
  { tab: "Company Info", cols: ["Field", "Value"] },
];

export default function CRM() {
  const { config, state, saving, saveSection, reload } = useConfig();
  const [c, setC] = useState(null);
  const [gstatus, setGstatus] = useState(null);   // {configured, serviceAccountEmail}
  const [test, setTest] = useState({});            // {lead|knowledge: {ok,msg}}

  useEffect(() => { if (config) setC(config.crm); }, [config]);
  useEffect(() => { fetch("/api/sheets/status").then((r) => r.json()).then(setGstatus).catch(() => {}); }, []);

  if (state === "loading" || !c) return <div className="content" style={{ maxWidth: 820 }}><Loading /></div>;
  if (state === "error") return <div className="content"><ErrorState onRetry={reload} /></div>;

  const set = (k, v) => setC((x) => ({ ...x, [k]: v }));
  const save = async () => toast(await saveSection("crm", c) ? "Data sources saved" : "Save failed");

  const runTest = async (key, url) => {
    setTest((t) => ({ ...t, [key]: { loading: true } }));
    try {
      const r = await fetch("/api/sheets/test", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url }),
      });
      const d = await r.json();
      setTest((t) => ({ ...t, [key]: { ok: d.ok, msg: d.ok ? `Connected — ${d.title} (${(d.tabs || []).join(", ")})` : d.error } }));
    } catch { setTest((t) => ({ ...t, [key]: { ok: false, msg: "Test failed" } })); }
  };

  const copyEmail = () => {
    navigator.clipboard?.writeText(gstatus?.serviceAccountEmail || "");
    toast("Email copied");
  };

  const TestRow = ({ k }) => test[k] && (
    test[k].loading
      ? <div className="test-res">Testing…</div>
      : <div className={"test-res " + (test[k].ok ? "ok" : "err")}>
          {test[k].ok ? <CheckCircle2 size={14} /> : <AlertCircle size={14} />}{test[k].msg}
        </div>
  );

  return (
    <div className="content" style={{ maxWidth: 820 }}>
      <SetupIntro title="Connect Your Business Data">
        Apne business ka data jodein taaki AI sahi jaankari de aur leads automatically save ho.
        Zyादातar agencies sirf Google Sheets se hi live ho jaati hain.
      </SetupIntro>

      <SetupProgress />

      {/* Google connection status — who to share the sheets with */}
      {gstatus && (gstatus.configured ? (
        <div className="help-banner" style={{ background: "linear-gradient(135deg,#ecfdf5,#f0fdf9)", borderColor: "#bbf7e0" }}>
          <CheckCircle2 size={18} style={{ color: "#10b981" }} />
          <div style={{ flex: 1 }}>
            <b>Google se juda hua hai.</b> Apni dono sheets ko is email ke saath <b>Editor</b> banakar share karein:
            <div className="sa-email">
              <code>{gstatus.serviceAccountEmail}</code>
              <button className="act-btn" onClick={copyEmail}><Copy size={13} />Copy</button>
            </div>
          </div>
        </div>
      ) : (
        <div className="help-banner">
          <AlertCircle size={18} />
          <div><b>Google connection pending.</b> Sheets read/write enable karne ke liye server par ek Google
            service account set karna hoga (ek-baar ka kaam). Tab tak sheet links save kar sakte hain.</div>
        </div>
      ))}

      {/* onboarding help */}
      <div className="help-banner">
        <Lightbulb size={18} />
        <div><b>Sabse aasaan tarika:</b> Sirf do Google Sheets jodein — ek leads ke liye, ek business knowledge ke liye. Bas itna kaafi hai live jaane ke liye.</div>
      </div>

      {/* ---------- GOOGLE SHEETS (PRIMARY) ---------- */}
      <Panel title={<span style={{ display: "inline-flex", alignItems: "center", gap: 9 }}>Google Sheets <TagBadge kind="rec">Recommended</TagBadge></span>}
        sub="Do sheets — AI ek mein leads likhti hai, doosri se knowledge padhti hai">

        {/* Lead Sheet */}
        <div className="sheet-card">
          <div className="sheet-h">
            <div className="sheet-ic" style={{ background: "#eef0fe", color: "#5b5bf0" }}><Users size={18} /></div>
            <div style={{ flex: 1 }}>
              <div className="t1">Lead Sheet</div>
              <div className="t2">AI har naya lead yahan likhti aur update karti hai</div>
            </div>
            <StatusPill connected={!!c.leadSheetUrl} />
          </div>
          <Field label="Lead Sheet link" hint="Sheet ko 'Anyone with the link → Editor' rakhein">
            <Text value={c.leadSheetUrl} onChange={(v) => set("leadSheetUrl", v)} placeholder="https://docs.google.com/spreadsheets/..." />
          </Field>
          <div className="sheet-actions">
            <button className="act-btn" disabled={!c.leadSheetUrl} onClick={() => runTest("lead", c.leadSheetUrl)}>Test connection</button>
            <TestRow k="lead" />
          </div>
          <div className="schema">
            <div className="schema-h">Suggested columns</div>
            <div className="schema-cols">{LEAD_COLS.map((col) => <span key={col}>{col}</span>)}</div>
          </div>
        </div>

        {/* Knowledge Sheet */}
        <div className="sheet-card">
          <div className="sheet-h">
            <div className="sheet-ic" style={{ background: "#ecfdf5", color: "#10b981" }}><BookOpen size={18} /></div>
            <div style={{ flex: 1 }}>
              <div className="t1">Knowledge Sheet</div>
              <div className="t2">AI yahan se properties, FAQs aur company info padhti hai</div>
            </div>
            <StatusPill connected={!!c.knowledgeSheetUrl} />
          </div>
          <Field label="Knowledge Sheet link" hint="Ek hi sheet mein alag-alag tabs banayein (niche dekhein)">
            <Text value={c.knowledgeSheetUrl} onChange={(v) => set("knowledgeSheetUrl", v)} placeholder="https://docs.google.com/spreadsheets/..." />
          </Field>
          <div className="sheet-actions">
            <button className="act-btn" disabled={!c.knowledgeSheetUrl} onClick={() => runTest("knowledge", c.knowledgeSheetUrl)}>Test connection</button>
            <TestRow k="knowledge" />
          </div>
          <div className="schema">
            <div className="schema-h">Suggested tabs</div>
            {KNOW_TABS.map((t) => (
              <div className="schema-tab" key={t.tab}>
                <span className="schema-tabname">{t.tab}</span>
                <div className="schema-cols">{t.cols.map((col) => <span key={col}>{col}</span>)}</div>
              </div>
            ))}
          </div>
        </div>

        <SaveBar onSave={save} saving={saving} label="Save sheets" />
      </Panel>

      {/* ---------- ADVANCED INTEGRATIONS (COMING SOON) ---------- */}
      <div style={{ height: 16 }} />
      <Panel title="Advanced Integrations" sub="Bade CRMs ke liye — abhi onboarding ke liye zaroori nahi">
        {[
          { name: "HubSpot", icon: Boxes, color: "#ff7a59", bg: "#fff1ec" },
          { name: "Zoho CRM", icon: Database, color: "#226db4", bg: "#eef3ff" },
        ].map((it) => (
          <div className="row-item adv-row" key={it.name}>
            <div className="doc-ic" style={{ background: it.bg, color: it.color }}><it.icon size={17} /></div>
            <div style={{ flex: 1 }}>
              <div className="t1">{it.name}</div>
              <div className="t2">Direct CRM sync</div>
            </div>
            <span className="tagbadge soon"><Lock size={11} style={{ verticalAlign: "-1px", marginRight: 4 }} />Coming Soon</span>
          </div>
        ))}
      </Panel>
    </div>
  );
}
