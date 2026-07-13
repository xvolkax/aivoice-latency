import React, { useState, useEffect } from "react";
import { Plus, Trash2, PhoneForwarded, ArrowRight } from "lucide-react";
import { Panel, Loading, ErrorState, toast } from "../../components/ui";
import { Field, Text, SaveBar, SetupIntro } from "../../components/setup";
import { useConfig } from "../../data/useConfig";

function Toggle({ on, onClick }) {
  return <button className={"toggle" + (on ? " on" : "")} onClick={onClick}><i /></button>;
}

const EXAMPLES = [
  "Lead score 90 se zyada ho → Owner ko forward karo",
  "Customer commercial property maange → Sales Manager ko forward karo",
  "AI jawab na de paaye → Human ko transfer karo",
];

export default function CallRouting() {
  const { config, state, saving, saveSection, reload } = useConfig();
  const [r, setR] = useState(null);

  useEffect(() => { if (config) setR(config.callRouting); }, [config]);

  if (state === "loading" || !r) return <div className="content" style={{ maxWidth: 820 }}><Loading /></div>;
  if (state === "error") return <div className="content"><ErrorState onRetry={reload} /></div>;

  const set = (k, v) => setR((x) => ({ ...x, [k]: v }));
  const setRule = (i, k, v) => setR((x) => ({ ...x, rules: x.rules.map((rl, j) => j === i ? { ...rl, [k]: v } : rl) }));
  const addRule = () => setR((x) => ({ ...x, rules: [...(x.rules || []), { condition: "", action: "" }] }));
  const delRule = (i) => setR((x) => ({ ...x, rules: x.rules.filter((_, j) => j !== i) }));
  const save = async () => toast(await saveSection("callRouting", r) ? "Call routing saved" : "Save failed");

  return (
    <div className="content" style={{ maxWidth: 820 }}>
      <SetupIntro title="Call Routing">
        Decide karein ki calls kahan jaayein. Important leads ya khaas requests aane par AI call ko
        sahi insaan tak forward kar dega.
      </SetupIntro>

      <Panel title="Forwarding numbers">
        <Field label="Main forwarding number" hint="Zaroorat padne par AI yahan call transfer karega">
          <Text value={r.forwardingNumber} onChange={(v) => set("forwardingNumber", v)} placeholder="+91 98xxxxxxx0" />
        </Field>
        <Field label="Backup number" hint="Agar pehla number na uthe">
          <Text value={r.backupNumber} onChange={(v) => set("backupNumber", v)} placeholder="+91 98xxxxxxx1" />
        </Field>
        <div className="set-row">
          <div><div className="lab">AI jawab na de paaye to human ko transfer karo</div>
            <div className="hint">Caller kuch aisa poochhe jo AI ke scope mein nahi</div></div>
          <Toggle on={r.transferOnUnknown} onClick={() => set("transferOnUnknown", !r.transferOnUnknown)} />
        </div>
      </Panel>

      <div style={{ height: 16 }} />
      <Panel title="Routing rules" sub="Jab ye condition ho, tab ye karo"
        action={<button className="act-btn primary" onClick={addRule}><Plus size={13} />Add rule</button>}>
        {(r.rules || []).length === 0 && (
          <div style={{ color: "#8b90a3", fontSize: 13, marginBottom: 14 }}>Abhi koi rule nahi. Niche examples se idea lein.</div>
        )}
        {(r.rules || []).map((rl, i) => (
          <div className="rule-row" key={i}>
            <input className="fin" placeholder="Agar... (e.g. lead score > 90)" value={rl.condition}
              onChange={(e) => setRule(i, "condition", e.target.value)} />
            <ArrowRight size={16} color="#8b90a3" style={{ flexShrink: 0 }} />
            <input className="fin" placeholder="To... (e.g. forward to owner)" value={rl.action}
              onChange={(e) => setRule(i, "action", e.target.value)} />
            <button className="act-btn" onClick={() => delRule(i)}><Trash2 size={13} /></button>
          </div>
        ))}
        <div className="examples">
          <div className="ex-h"><PhoneForwarded size={13} /> Examples</div>
          {EXAMPLES.map((e, i) => <div className="ex-i" key={i}>{e}</div>)}
        </div>
      </Panel>

      <SaveBar onSave={save} saving={saving} />
    </div>
  );
}
