import React, { useState, useEffect, useRef, useCallback } from "react";
import { Upload, FileText, Trash2, Plus, FileSpreadsheet, File, Sparkles, Database,
  CheckCircle2, X, Send, MapPin, Building2, HelpCircle, FlaskConical, Home, Circle, Check, Lightbulb } from "lucide-react";
import { Panel, Empty, toast } from "../../components/ui";
import { Field, Text, Area, SetupIntro } from "../../components/setup";
import { inr } from "../../data/metrics";

const ICON = (name = "") => {
  const e = name.toLowerCase();
  if (e.endsWith(".pdf")) return File;
  if (e.endsWith(".csv") || e.endsWith(".xlsx") || e.endsWith(".xls")) return FileSpreadsheet;
  return FileText;
};
const fmtWhen = (iso) => iso ? new Date(iso).toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "—";
const relWhen = (iso) => {
  if (!iso) return "—";
  const d = new Date(iso), now = new Date();
  const days = Math.floor((now.setHours(0, 0, 0, 0) - new Date(iso).setHours(0, 0, 0, 0)) / 86400000);
  if (days <= 0) return "Today";
  if (days === 1) return "Yesterday";
  if (days < 7) return `${days} days ago`;
  return d.toLocaleDateString("en-IN", { day: "2-digit", month: "short" });
};
// Short, human description of what a doc contributed.
const docDetail = (d) => {
  const s = d.summary || {};
  const bits = [];
  if (s.properties) bits.push(`${s.properties} properties`);
  if (s.faqs) bits.push(`${s.faqs} FAQs`);
  if (s.types?.length) bits.push(`${s.types.length} types`);
  if (s.locations?.length) bits.push(`${s.locations.length} areas`);
  return bits.length ? bits.join(" · ") : `${(d.chars || 0).toLocaleString()} chars`;
};

export default function KnowledgeBase() {
  const [docs, setDocs] = useState([]);
  const [sum, setSum] = useState(null);
  const [busy, setBusy] = useState(false);
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const [imported, setImported] = useState(null);  // import summary modal
  const [testing, setTesting] = useState(false);    // test panel
  const fileRef = useRef();

  const load = useCallback(() => {
    fetch("/api/knowledge").then((r) => r.json()).then((d) => setDocs(d.documents || [])).catch(() => {});
    fetch("/api/knowledge/summary").then((r) => r.json()).then(setSum).catch(() => {});
  }, []);
  useEffect(() => { load(); }, [load]);

  const upload = async (file) => {
    if (!file) return;
    setBusy(true);
    const fd = new FormData(); fd.append("file", file);
    try {
      const r = await fetch("/api/knowledge/upload", { method: "POST", body: fd });
      const rec = await r.json();
      setImported(rec);          // show what was understood, not just "success"
      load();
    } catch { toast("Upload failed"); }
    finally { setBusy(false); }
  };

  const addText = async () => {
    if (!title.trim() || !text.trim()) return toast("Title aur text dono daalein");
    setBusy(true);
    const fd = new FormData(); fd.append("title", title.trim()); fd.append("text", text.trim());
    try {
      const r = await fetch("/api/knowledge/text", { method: "POST", body: fd });
      const rec = await r.json();
      setImported(rec); setTitle(""); setText(""); load();
    } catch { toast("Save failed"); }
    finally { setBusy(false); }
  };

  const del = async (id) => { await fetch(`/api/knowledge/${id}`, { method: "DELETE" }); toast("Removed"); load(); };

  const company = sum?.companyName || "your business";

  return (
    <div className="content" style={{ maxWidth: 880 }}>
      <SetupIntro title="AI Knowledge Center">
        Aapki AI ko business ke baare mein kya pata hai — yahan dekho aur manage karo. Calls mein AI
        isi jaankari se jawab deti hai aur leads qualify karti hai.
      </SetupIntro>

      {/* ---------- KNOWLEDGE STATUS ---------- */}
      <div className="kc-status">
        <div className="kc-stat"><div className="n">{sum?.sourceCount ?? "—"}</div><div className="l">Knowledge sources</div></div>
        <div className="kc-stat"><div className="n">{relWhen(sum?.lastUpdated)}</div><div className="l">Last updated</div></div>
        <div className="kc-stat"><div className="n" style={{ color: "#10b981", display: "flex", alignItems: "center", gap: 6 }}><CheckCircle2 size={18} />Active</div><div className="l">AI status</div></div>
        <div className="kc-status-note">
          <Sparkles size={15} />
          AI in jaankari ka use customer ke sawaalon ke jawab aur lead qualify karne mein karti hai.
          <button className="btn" style={{ marginLeft: "auto", whiteSpace: "nowrap" }} onClick={() => setTesting(true)}>
            <FlaskConical size={14} style={{ verticalAlign: "-2px", marginRight: 6 }} />Test AI Knowledge
          </button>
        </div>
      </div>

      {/* ---------- WHAT THE AI KNOWS ---------- */}
      <Panel title="What your AI knows" sub="Har jaankari ke saath uska source dikhaya gaya hai">
        <div className="kc-knows">
          <div className="kc-k"><Home size={16} /><div><b>{sum?.properties || 0}</b><span>Properties listed</span>
            <em className="kc-src">{sum?.attribution?.properties || "No source yet"}</em></div></div>
          <div className="kc-k"><HelpCircle size={16} /><div><b>{sum?.faqs || 0}</b><span>FAQs answered</span>
            <em className="kc-src">{sum?.attribution?.faqs || "No source yet"}</em></div></div>
          <div className="kc-k"><Building2 size={16} /><div><b>{sum?.types?.length || 0}</b><span>Property types</span>
            <em className="kc-src">{sum?.attribution?.types || "No source yet"}</em></div></div>
          <div className="kc-k"><MapPin size={16} /><div><b>{sum?.locations?.length || 0}</b><span>Service areas</span>
            <em className="kc-src">{sum?.attribution?.locations || "No source yet"}</em></div></div>
        </div>
        {(sum?.priceMin || sum?.priceMax) && (
          <div className="kc-price">Price range AI knows: <b>{inr(sum.priceMin)} – {inr(sum.priceMax)}</b>
            <span className="kc-src" style={{ marginLeft: 8 }}>· {sum?.attribution?.price}</span></div>
        )}
        {sum?.locations?.length > 0 && (
          <div className="kc-chips-row"><span className="kc-lbl">Areas</span>
            <div className="kc-chips">{sum.locations.map((l) => <span key={l} className="kc-chip">{l}</span>)}</div></div>
        )}
        {sum?.types?.length > 0 && (
          <div className="kc-chips-row"><span className="kc-lbl">Types</span>
            <div className="kc-chips">{sum.types.map((t) => <span key={t} className="kc-chip">{t}</span>)}</div></div>
        )}
      </Panel>

      {/* ---------- AI KNOWLEDGE SOURCES ---------- */}
      <div style={{ height: 16 }} />
      <Panel title="AI Knowledge Sources" sub="AI ki jaankari kahan-kahan se aati hai">
        {(sum?.sources || []).map((c) => (
          <div className="row-item" key={c.key}>
            <div className="doc-ic" style={{ background: c.connected ? "#ecfdf5" : "#f1f2f6", color: c.connected ? "#10b981" : "#8b90a3" }}>
              {c.connected ? <CheckCircle2 size={17} /> : <Circle size={17} />}
            </div>
            <div style={{ flex: 1 }}>
              <div className="t1">{c.name}</div>
              {c.provides?.length > 0 ? (
                <div className="kc-provides">Using: {c.provides.map((p) => <span key={p}>{p}</span>)}</div>
              ) : (
                <div className="t2">{c.detail}</div>
              )}
            </div>
            <span className={"conn " + (c.connected ? "on" : "")}><i />{c.connected ? "Connected" : "Not connected"}</span>
          </div>
        ))}
      </Panel>

      {/* ---------- KNOWLEDGE HEALTH ---------- */}
      <div style={{ height: 16 }} />
      <Panel title="Knowledge Health" sub="AI ki jaankari kitni complete hai"
        action={<span className={"health-badge " + (sum?.health?.status || "").toLowerCase()}>{sum?.health?.status || "—"}</span>}>
        <div className="kc-health">
          <div className="kc-health-col">
            <div className="kc-health-h" style={{ color: "#10b981" }}>Aapke paas hai</div>
            {(sum?.health?.have || []).map((h) => (
              <div className="kc-health-i" key={h}><Check size={14} color="#10b981" />{h}</div>
            ))}
            {(sum?.health?.have || []).length === 0 && <div className="t2">Abhi kuch nahi</div>}
          </div>
          <div className="kc-health-col">
            <div className="kc-health-h" style={{ color: "#ef4444" }}>Missing</div>
            {(sum?.health?.missing || []).map((h) => (
              <div className="kc-health-i" key={h}><X size={14} color="#ef4444" />{h}</div>
            ))}
            {(sum?.health?.missing || []).length === 0 && <div className="t2">Sab complete hai 🎉</div>}
          </div>
        </div>
        {sum?.health?.recommendation && (
          <div className="kc-reco"><Lightbulb size={15} />{sum.health.recommendation}</div>
        )}
      </Panel>

      {/* ---------- ADD BUSINESS KNOWLEDGE ---------- */}
      <div style={{ height: 16 }} />
      <UploadCard busy={busy} fileRef={fileRef} upload={upload}
        title={title} setTitle={setTitle} text={text} setText={setText} addText={addText} />

      {/* ---------- YOUR KNOWLEDGE ---------- */}
      <div style={{ height: 16 }} />
      <Panel title="Your knowledge" sub={`${docs.length} item${docs.length === 1 ? "" : "s"} — AI in sabka use karti hai`} pad={false}>
        {docs.length === 0 ? (
          <div className="kc-onboard" style={{ margin: 20 }}>
            <div className="kc-onboard-ic"><Sparkles size={26} /></div>
            <h3>Detailed business knowledge abhi add nahi hui</h3>
            <p>AI ko abhi sirf aapke Business Profile ki basic jaankari pata hai. Niche se aur jaankari
              add karein taaki AI customer ke sawaalon ka behtar jawab de sake:</p>
            <div className="kc-onboard-tags">
              {["Property inventory", "Pricing sheets", "FAQs", "Brochures", "Company information"].map((t) => (
                <span key={t}>{t}</span>
              ))}
            </div>
          </div>
        ) : (
          <div style={{ padding: "6px 20px 14px" }}>
            {docs.map((d) => {
              const Ic = ICON(d.name);
              return (
                <div className="row-item" key={d.id}>
                  <div className="doc-ic"><Ic size={17} /></div>
                  <div style={{ flex: 1 }}>
                    <div className="t1">{d.name}</div>
                    <div className="t2">{docDetail(d)} · {relWhen(d.updated_at)}</div>
                  </div>
                  <div className="right" style={{ display: "flex", alignItems: "center", gap: 10 }}>
                    <span className={"badge " + (d.status === "ready" ? "b-ok" : "b-hot")}>{d.status === "ready" ? "Active" : "Error"}</span>
                    <button className="act-btn" onClick={() => del(d.id)}><Trash2 size={13} /></button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </Panel>

      {imported && <ImportSummary rec={imported} onClose={() => setImported(null)} />}
      {testing && <TestPanel company={company} onClose={() => setTesting(false)} />}
    </div>
  );
}

// ---------- Upload + paste card (renamed "Add Business Knowledge") ----------
function UploadCard({ busy, fileRef, upload, title, setTitle, text, setText, addText }) {
  return (
    <Panel title="Add Business Knowledge" sub="PDF · Excel · CSV · Text — property inventory, price list, FAQs, brochures">
      <div className={"dropzone" + (busy ? " busy" : "")} onClick={() => !busy && fileRef.current?.click()}
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => { e.preventDefault(); upload(e.dataTransfer.files?.[0]); }}>
        <Upload size={26} />
        <div className="dz-t">{busy ? "Reading file…" : "File yahan drag karein ya click karke chunें"}</div>
        <div className="dz-s">Property inventory · Pricing sheets · FAQs · Brochures · Company info</div>
        <input ref={fileRef} type="file" hidden accept=".pdf,.csv,.xlsx,.xls,.txt,.md"
          onChange={(e) => upload(e.target.files?.[0])} />
      </div>
      <div style={{ marginTop: 18, borderTop: "1px solid var(--line)", paddingTop: 16 }}>
        <Field label="Or paste text directly" hint="Koi bhi jaankari seedha likhein">
          <Text value={title} onChange={setTitle} placeholder="Title — e.g. Balaji Greens price list" />
        </Field>
        <Area rows={4} value={text} onChange={setText} placeholder="Yahan jaankari likhein..." />
        <button className="btn" style={{ marginTop: 12 }} onClick={addText} disabled={busy}>
          <Plus size={14} style={{ verticalAlign: "-2px", marginRight: 6 }} />Add knowledge
        </button>
      </div>
    </Panel>
  );
}

// ---------- Import summary modal (confidence, not just "success") ----------
function ImportSummary({ rec, onClose }) {
  const s = rec.summary || {};
  const rows = [
    ["Properties found", s.properties || 0],
    ["FAQs found", s.faqs || 0],
    ["Property types found", s.types?.length || 0],
    ["Service areas found", s.locations?.length || 0],
  ];
  const ok = rec.status === "ready";
  return (
    <div className="overlay" style={{ justifyContent: "center", alignItems: "center" }} onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div className="kc-modal">
        <div className="kc-modal-h">
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <CheckCircle2 size={20} color={ok ? "#10b981" : "#ef4444"} />
            <b>{ok ? "Knowledge imported" : "Could not read file"}</b>
          </div>
          <button className="x" onClick={onClose}><X size={16} /></button>
        </div>
        <div className="kc-modal-b">
          <div style={{ fontSize: 13, color: "#8b90a3", marginBottom: 14 }}>{rec.name}</div>
          {ok ? (
            <>
              {rows.map(([k, v]) => (
                <div className="kv" key={k}><span className="k">{k}</span><span className="v">{v}</span></div>
              ))}
              {(s.priceMin || s.priceMax) && (
                <div className="kv"><span className="k">Price range</span><span className="v">{inrSafe(s.priceMin)} – {inrSafe(s.priceMax)}</span></div>
              )}
              <div className="kc-modal-note"><Sparkles size={14} />Aapki AI ab is jaankari ka use calls mein karegi.</div>
            </>
          ) : (
            <div style={{ fontSize: 13.5, color: "#3d4255" }}>File ka content padha nahi ja saka. Doosri file try karein ya text paste karein.</div>
          )}
          <button className="btn" style={{ marginTop: 16, width: "100%" }} onClick={onClose}>Got it</button>
        </div>
      </div>
    </div>
  );
}
const inrSafe = (v) => (v ? inr(v) : "—");

// ---------- Test AI Knowledge panel (compact chat) ----------
function TestPanel({ company, onClose }) {
  const [msgs, setMsgs] = useState([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const endRef = useRef();
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [msgs, busy]);

  const send = async (t) => {
    const txt = (t ?? input).trim();
    if (!txt || busy) return;
    const history = msgs.map((m) => ({ role: m.role, content: m.text }));
    setMsgs((m) => [...m, { role: "user", text: txt }]); setInput(""); setBusy(true);
    try {
      const r = await fetch("/api/playground", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: txt, history }),
      });
      let sources = [];
      try { sources = JSON.parse(r.headers.get("X-Sources-Used") || "[]"); } catch { /* noop */ }
      setMsgs((m) => [...m, { role: "assistant", text: "", sources }]);
      const reader = r.body.getReader(); const dec = new TextDecoder(); let acc = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        acc += dec.decode(value, { stream: true });
        setMsgs((m) => { const c = [...m]; c[c.length - 1] = { ...c[c.length - 1], text: acc }; return c; });
      }
    } catch { setMsgs((m) => [...m, { role: "assistant", text: "Connection error." }]); }
    finally { setBusy(false); }
  };

  const SUGS = ["Aapke paas Danapur mein 2BHK hai?", "Price kya hai?", "Kaunse projects available hain?"];

  return (
    <div className="overlay" style={{ justifyContent: "center", alignItems: "center" }} onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div className="kc-modal" style={{ width: 560 }}>
        <div className="kc-modal-h">
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <FlaskConical size={18} color="#5b5bf0" /><b>Test AI Knowledge</b>
          </div>
          <button className="x" onClick={onClose}><X size={16} /></button>
        </div>
        <div className="kc-modal-b">
          <div style={{ fontSize: 12.5, color: "#8b90a3", marginBottom: 12 }}>
            Customer ki tarah sawaal poochhein aur dekhein ki AI aapki knowledge se sahi jawab deti hai ya nahi.
          </div>
          <div className="pg-chat" style={{ height: 300 }}>
            {msgs.length === 0 && (
              <div className="pg-empty" style={{ padding: "24px 10px" }}>
                <div style={{ fontSize: 13, color: "#8b90a3", marginBottom: 12 }}>Ek sawaal chunें:</div>
                <div className="pg-sugs">{SUGS.map((s, i) => <button key={i} className="pg-sug" onClick={() => send(s)}>{s}</button>)}</div>
              </div>
            )}
            {msgs.map((m, i) => (
              <div className={"pg-msg " + m.role} key={i}>
                <div>
                  <div className="pg-bubble">{m.text}</div>
                  {m.role === "assistant" && m.sources?.length > 0 && (
                    <div className="pg-sources">Knowledge used: {m.sources.map((s) => <span key={s}>{s}</span>)}</div>
                  )}
                </div>
              </div>
            ))}
            {busy && <div className="pg-msg assistant"><div className="pg-bubble pg-typing">soch rahi hoon…</div></div>}
            <div ref={endRef} />
          </div>
          <div className="pg-input">
            <input value={input} placeholder="Customer ki tarah poochhein..." disabled={busy}
              onChange={(e) => setInput(e.target.value)} onKeyDown={(e) => e.key === "Enter" && send()} />
            <button className="btn" onClick={() => send()} disabled={busy || !input.trim()}><Send size={15} /></button>
          </div>
        </div>
      </div>
    </div>
  );
}
