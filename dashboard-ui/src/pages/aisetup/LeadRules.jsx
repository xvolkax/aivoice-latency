import React, { useState, useEffect } from "react";
import { Flame, Sun, Snowflake } from "lucide-react";
import { Panel, Loading, ErrorState, toast } from "../../components/ui";
import { Field, Area, SaveBar, SetupIntro } from "../../components/setup";
import { useConfig } from "../../data/useConfig";
import { inr } from "../../data/metrics";

function Toggle({ on, onClick }) {
  return <button className={"toggle" + (on ? " on" : "")} onClick={onClick}><i /></button>;
}

// Budget entered in LAKHS in the UI; stored in rupees.
const toL = (rs) => (rs ? Math.round(rs / 100000) : 0);
const toRs = (l) => Math.round((parseFloat(l) || 0) * 100000);

export default function LeadRules() {
  const { config, state, saving, saveSection, reload } = useConfig();
  const [r, setR] = useState(null);

  useEffect(() => { if (config) setR(config.leadRules); }, [config]);

  if (state === "loading" || !r) return <div className="content" style={{ maxWidth: 820 }}><Loading /></div>;
  if (state === "error") return <div className="content"><ErrorState onRetry={reload} /></div>;

  const set = (k, v) => setR((x) => ({ ...x, [k]: v }));
  const save = async () => toast(await saveSection("leadRules", r) ? "Lead rules saved" : "Save failed");

  return (
    <div className="content" style={{ maxWidth: 820 }}>
      <SetupIntro title="Lead Qualification Rules">
        Decide karein ki kaunsa lead "hot" hai. Budget ke hisaab se AI har caller ko Hot, Warm ya
        Cold mark karega — taaki aapki team pehle best leads par dhyan de.
      </SetupIntro>

      <Panel title="Budget thresholds" sub="Lakh mein budget — stated budget ke hisaab se lead grade hoga">
        <div className="tier-row">
          <div className="tier-ic hot"><Flame size={18} /></div>
          <div style={{ flex: 1 }}><div className="lab">Hot lead</div><div className="hint">Budget is se zyada ho</div></div>
          <div className="tier-in">₹ <input className="fin" type="number" value={toL(r.hotMinInr)} onChange={(e) => set("hotMinInr", toRs(e.target.value))} /> L</div>
        </div>
        <div className="tier-row">
          <div className="tier-ic warm"><Sun size={18} /></div>
          <div style={{ flex: 1 }}><div className="lab">Warm lead</div><div className="hint">Budget is se zyada (par hot se kam)</div></div>
          <div className="tier-in">₹ <input className="fin" type="number" value={toL(r.warmMinInr)} onChange={(e) => set("warmMinInr", toRs(e.target.value))} /> L</div>
        </div>
        <div className="tier-row">
          <div className="tier-ic cold"><Snowflake size={18} /></div>
          <div style={{ flex: 1 }}><div className="lab">Cold lead</div><div className="hint">Is se kam budget</div></div>
          <div className="tier-in muted">Below {inr(r.warmMinInr)}</div>
        </div>
      </Panel>

      <div style={{ height: 16 }} />
      <Panel title="Extra rules">
        <div className="set-row">
          <div><div className="lab">Hot lead ke liye phone number zaroori ho</div>
            <div className="hint">Bina number wale lead ko hot mark na karein</div></div>
          <Toggle on={r.requirePhoneForHot} onClick={() => set("requirePhoneForHot", !r.requirePhoneForHot)} />
        </div>
        <Field label="Notes for your team" hint="Optional — internal reference">
          <Area rows={3} value={r.customNotes} onChange={(v) => set("customNotes", v)}
            placeholder="e.g. Commercial enquiries hamesha priority par lein." />
        </Field>
      </Panel>

      <div style={{ height: 14 }} />
      <div className="examples" style={{ margin: 0 }}>
        <div className="ex-h">Example</div>
        <div className="ex-i">Hot: budget {inr(r.hotMinInr)}+ · Warm: {inr(r.warmMinInr)}–{inr(r.hotMinInr)} · Cold: below {inr(r.warmMinInr)}</div>
      </div>

      <SaveBar onSave={save} saving={saving} />
    </div>
  );
}
