import React, { useState, useEffect } from "react";
import { Sparkles } from "lucide-react";
import { Panel, Loading, ErrorState, toast } from "../../components/ui";
import { Field, Area, ChoiceCards, SaveBar, SetupIntro } from "../../components/setup";
import { useConfig } from "../../data/useConfig";

const TONES = [
  { id: "professional", title: "Professional", desc: "Formal, precise aur businesslike. Polite par seedhi baat." },
  { id: "friendly", title: "Friendly", desc: "Warm aur patient, jaise ek achhi receptionist. (Recommended)" },
  { id: "luxury", title: "Luxury", desc: "Premium aur refined, jaise high-end property concierge." },
  { id: "custom", title: "Custom", desc: "Aap apni instructions se tone control karein." },
];

// Short preview line per tone so owners feel the difference instantly.
const PREVIEW = {
  professional: "Namaste. Main Priya, Shree Balaji Properties se. Aapko kis property mein interest hai?",
  friendly: "Namaste ji! Main Priya hoon Shree Balaji Properties se. Bataiye, kaise madad karoon?",
  luxury: "Namaste, aapka swagat hai. Main Priya, Shree Balaji Properties se — bataiye main aapki kaise sahायता karoon?",
  custom: "Aapki custom instructions ke hisaab se AI baat karega.",
};

export default function AIPersona() {
  const { config, state, saving, saveSection, reload } = useConfig();
  const [p, setP] = useState(null);

  useEffect(() => { if (config) setP(config.persona); }, [config]);

  if (state === "loading" || !p) return <div className="content" style={{ maxWidth: 820 }}><Loading /></div>;
  if (state === "error") return <div className="content"><ErrorState onRetry={reload} /></div>;

  const set = (k, v) => setP((x) => ({ ...x, [k]: v }));
  const save = async () => toast(await saveSection("persona", p) ? "AI persona saved" : "Save failed");

  return (
    <div className="content" style={{ maxWidth: 820 }}>
      <SetupIntro title="AI Persona">
        Decide karein ki AI kaise baat kare. Tone chunें, aur chahein to apni instructions add karein —
        jaise "Hindi mein baat karo" ya "pricing se pehle lead qualify karo".
      </SetupIntro>

      <Panel title="Speaking style">
        <ChoiceCards options={TONES} value={p.tone} onChange={(v) => set("tone", v)} />
      </Panel>

      <div style={{ height: 16 }} />
      <Panel title="Custom instructions" sub="AI in baaton ko sab kuch ke upar follow karega">
        <Area rows={5} value={p.customInstructions} onChange={(v) => set("customInstructions", v)}
          placeholder={"• Hindi mein baat karo\n• Jawab chhote rakho\n• Pricing qualify karne ke baad hi batao\n• Hamesha site visit ke liye encourage karo"} />
        <Field label="Agent name" hint="AI khud ko is naam se introduce karega">
          <input className="fin" value={p.agentName || ""} onChange={(e) => set("agentName", e.target.value)} placeholder="Priya" />
        </Field>
      </Panel>

      <div style={{ height: 16 }} />
      <div className="preview-box">
        <div className="preview-h"><Sparkles size={15} /> Live preview</div>
        <div className="preview-msg">{PREVIEW[p.tone] || PREVIEW.friendly}</div>
        {p.customInstructions?.trim() && (
          <div className="preview-note">+ Aapki custom instructions apply hongi.</div>
        )}
      </div>

      <SaveBar onSave={save} saving={saving} />
    </div>
  );
}
