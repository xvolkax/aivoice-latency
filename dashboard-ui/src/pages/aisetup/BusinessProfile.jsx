import React, { useState, useEffect } from "react";
import { Panel, Loading, ErrorState, toast } from "../../components/ui";
import { Field, Text, Area, Tags, SaveBar, SetupIntro } from "../../components/setup";
import { useConfig } from "../../data/useConfig";

export default function BusinessProfile() {
  const { config, state, saving, saveSection, reload } = useConfig();
  const [p, setP] = useState(null);

  useEffect(() => { if (config) setP(config.businessProfile); }, [config]);

  if (state === "loading" || !p) return <div className="content" style={{ maxWidth: 820 }}><Loading /></div>;
  if (state === "error") return <div className="content"><ErrorState onRetry={reload} /></div>;

  const set = (k, v) => setP((x) => ({ ...x, [k]: v }));
  const save = async () => toast(await saveSection("businessProfile", p) ? "Business profile saved" : "Save failed");

  return (
    <div className="content" style={{ maxWidth: 820 }}>
      <SetupIntro title="Business Profile">
        Apni company ki basic jaankari yahan bharein. AI har call mein isi info ka use karega —
        jaise aap kaun ho, kahan deal karte ho, aur kaunsi property bechte ho.
      </SetupIntro>

      <Panel title="Company details">
        <Field label="Company name" hint="AI call mein yahi naam batayega">
          <Text value={p.companyName} onChange={(v) => set("companyName", v)} placeholder="Shree Balaji Properties" />
        </Field>
        <Field label="Business description" hint="Aap kya karte ho, ek-do line mein">
          <Area value={p.description} onChange={(v) => set("description", v)}
            placeholder="Hum Patna mein residential plots aur flats bechte hain..." />
        </Field>
        <Field label="City" hint="Aapka main sheher">
          <Text value={p.city} onChange={(v) => set("city", v)} placeholder="Patna" />
        </Field>
      </Panel>

      <div style={{ height: 16 }} />
      <Panel title="Coverage">
        <Field label="Areas served" hint="Jin areas mein aap deal karte ho — type karke Enter dabayein">
          <Tags value={p.areasServed} onChange={(v) => set("areasServed", v)} placeholder="Danapur" />
        </Field>
        <Field label="Property types" hint="Jo aap offer karte ho">
          <Tags value={p.propertyTypes} onChange={(v) => set("propertyTypes", v)} placeholder="2BHK Flat" />
        </Field>
      </Panel>

      <div style={{ height: 16 }} />
      <Panel title="Contact & hours">
        <Field label="Office phone" hint="Optional — internal reference ke liye">
          <Text value={p.contactPhone} onChange={(v) => set("contactPhone", v)} placeholder="0612-XXXXXXX" />
        </Field>
        <Field label="Office email" hint="Optional">
          <Text value={p.contactEmail} onChange={(v) => set("contactEmail", v)} placeholder="info@company.com" />
        </Field>
        <Field label="Business hours" hint="AI in hours ke hisaab se baat karega">
          <Text value={p.businessHours} onChange={(v) => set("businessHours", v)}
            placeholder="subah 10 baje se shaam 7 baje tak, Mon-Sat" />
        </Field>
      </Panel>

      <SaveBar onSave={save} saving={saving} />
    </div>
  );
}
