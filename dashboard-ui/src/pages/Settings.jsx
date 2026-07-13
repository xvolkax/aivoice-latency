import React, { useState, useEffect } from "react";
import { Plus, Trash2, MessageCircle, BellRing } from "lucide-react";
import { Panel, Avatar, toast } from "../components/ui";
import { useConfig } from "../data/useConfig";

function Toggle({ on, onClick }) {
  return <button className={"toggle" + (on ? " on" : "")} onClick={onClick}><i /></button>;
}

export default function Settings() {
  const { config, saving, saveSection } = useConfig();
  const [wa, setWa] = useState(null);
  const [waStatus, setWaStatus] = useState(null);
  const [voice, setVoice] = useState("Arushi");
  const [open, setOpen] = useState("10:00");
  const [close, setClose] = useState("19:00");
  const [sheet, setSheet] = useState("");
  const [notif, setNotif] = useState({ hot: true, visit: true, daily: false });
  const [team, setTeam] = useState([
    { name: "Rahul Verma", role: "Sales Manager", phone: "98xxxxxx01" },
    { name: "Pooja Singh", role: "Tele-caller", phone: "98xxxxxx02" },
  ]);

  const addMember = () => {
    setTeam((t) => [...t, { name: "New Member", role: "Agent", phone: "—" }]);
    toast("Team member added");
  };

  useEffect(() => { if (config?.whatsapp) setWa(config.whatsapp); }, [config]);
  useEffect(() => { fetch("/api/whatsapp/status").then((r) => r.json()).then(setWaStatus).catch(() => {}); }, []);

  const setWaField = (k, v) => {
    const next = { ...wa, [k]: v };
    setWa(next);
    saveSection("whatsapp", next).then((ok) => toast(ok ? "WhatsApp settings saved" : "Save failed"));
  };

  return (
    <div className="content" style={{ maxWidth: 760 }}>
      {wa && (
        <>
          <Panel title="WhatsApp Confirmations" sub="Site visit book hone par customer ko apne aap WhatsApp jaaye"
            action={waStatus && <span className={"conn " + (waStatus.configured ? "on" : "")}><i />{waStatus.configured ? "Connected" : "Not connected"}</span>}>
            <div className="set-row">
              <div><div className="lab"><MessageCircle size={15} style={{ verticalAlign: "-2px", marginRight: 6, color: "#10b981" }} />Send WhatsApp confirmation after booking</div>
                <div className="hint">Customer ko naam, project, date, time, location ke saath message</div></div>
              <Toggle on={wa.confirmationsEnabled} onClick={() => setWaField("confirmationsEnabled", !wa.confirmationsEnabled)} />
            </div>
            <div className="set-row">
              <div><div className="lab"><BellRing size={15} style={{ verticalAlign: "-2px", marginRight: 6, color: "#f59e0b" }} />Send reminders</div>
                <div className="hint">Visit se 24 ghante aur 2 ghante pehle reminder</div></div>
              <Toggle on={wa.remindersEnabled} onClick={() => setWaField("remindersEnabled", !wa.remindersEnabled)} />
            </div>
            <div className="set-row">
              <div style={{ flex: 1 }}><div className="lab">Provider</div>
                <div className="hint">AiSensy (recommended — apna number, permanent key, easy setup) ya Meta Cloud API</div></div>
              <select className="inp" value={wa.provider || "aisensy"} onChange={(e) => setWaField("provider", e.target.value)}>
                <option value="aisensy">AiSensy</option>
                <option value="meta">Meta Cloud API</option>
              </select>
            </div>
            {(wa.provider || "aisensy") === "aisensy" && (
              <div className="set-row">
                <div style={{ flex: 1 }}><div className="lab">AiSensy API key</div>
                  <div className="hint">AiSensy project → Manage → API key copy karke yahan paste karein (permanent)</div></div>
                <input className="inp" type="password" placeholder="AiSensy API key" value={wa.aisensyApiKey || ""}
                  onChange={(e) => setWa({ ...wa, aisensyApiKey: e.target.value })}
                  onBlur={(e) => setWaField("aisensyApiKey", e.target.value)} />
              </div>
            )}
            <div className="set-row">
              <div style={{ flex: 1 }}><div className="lab">Office Google Maps link</div>
                <div className="hint">Message mein location link add hoga (optional)</div></div>
              <input className="inp" placeholder="https://maps.google.com/..." value={wa.mapsLink || ""}
                onChange={(e) => setWa({ ...wa, mapsLink: e.target.value })}
                onBlur={(e) => setWaField("mapsLink", e.target.value)} />
            </div>
            <div className="set-row">
              <div style={{ flex: 1 }}><div className="lab">Confirmation {(wa.provider || "aisensy") === "aisensy" ? "campaign" : "template"} name</div>
                <div className="hint">{(wa.provider || "aisensy") === "aisensy" ? "AiSensy campaign ka naam" : "Meta approved template ka naam"} (jaise site_visit_confirmation)</div></div>
              <input className="inp" placeholder="site_visit_confirmation" value={wa.confirmationTemplate || ""}
                onChange={(e) => setWa({ ...wa, confirmationTemplate: e.target.value })}
                onBlur={(e) => setWaField("confirmationTemplate", e.target.value)} />
            </div>
            <div className="set-row">
              <div style={{ flex: 1 }}><div className="lab">Reminder {(wa.provider || "aisensy") === "aisensy" ? "campaign" : "template"} name</div>
                <div className="hint">Reminders ke liye {(wa.provider || "aisensy") === "aisensy" ? "AiSensy campaign" : "approved template"} (optional)</div></div>
              <input className="inp" placeholder="site_visit_reminder" value={wa.reminderTemplate || ""}
                onChange={(e) => setWa({ ...wa, reminderTemplate: e.target.value })}
                onBlur={(e) => setWaField("reminderTemplate", e.target.value)} />
            </div>
            <div className="set-row">
              <div style={{ flex: 1 }}><div className="lab">Template language</div>
                <div className="hint">Jaise en_US ya en</div></div>
              <input className="inp" placeholder="en_US" value={wa.templateLang || ""}
                onChange={(e) => setWa({ ...wa, templateLang: e.target.value })}
                onBlur={(e) => setWaField("templateLang", e.target.value)} />
            </div>
            {waStatus && !waStatus.configured && (
              <div className="hint" style={{ marginTop: 12 }}>
                WhatsApp abhi connect nahi hai — messages compose hote hain par bhejne ke liye
                {(wa.provider || "aisensy") === "aisensy"
                  ? " AiSensy API key daalein (apne project se)."
                  : " server par Meta Cloud API token set karein."} Tab tak status "ready (not sent)" rahega.
              </div>
            )}
          </Panel>
          <div style={{ height: 16 }} />
        </>
      )}

      <Panel title="AI Voice" sub="Priya kaunsi awaaz mein baat kare">
        <div className="set-row">
          <div><div className="lab">Voice</div><div className="hint">Caller is voice mein Priya ko sunenge</div></div>
          <select className="inp" value={voice} onChange={(e) => { setVoice(e.target.value); toast("Voice updated"); }}>
            {["Arushi", "Ritu", "Priya", "Manisha", "Anushka"].map((v) => <option key={v}>{v}</option>)}
          </select>
        </div>
      </Panel>

      <div style={{ height: 16 }} />
      <Panel title="Business Hours" sub="In hours mein hi AI calls handle karega">
        <div className="set-row">
          <div className="lab">Open</div>
          <input className="inp" type="time" value={open} onChange={(e) => setOpen(e.target.value)} />
        </div>
        <div className="set-row">
          <div className="lab">Close</div>
          <input className="inp" type="time" value={close} onChange={(e) => setClose(e.target.value)} />
        </div>
        <div style={{ paddingTop: 14 }}><button className="btn" onClick={() => toast("Business hours saved")}>Save</button></div>
      </Panel>

      <div style={{ height: 16 }} />
      <Panel title="Spreadsheet Connection" sub="Leads automatically Google Sheet mein bhejein">
        <div className="set-row">
          <div style={{ flex: 1 }}><div className="lab">Google Sheet URL</div><div className="hint">Har naya lead is sheet mein add hoga</div></div>
          <input className="inp" placeholder="https://docs.google.com/..." value={sheet} onChange={(e) => setSheet(e.target.value)} />
        </div>
        <div style={{ paddingTop: 14 }}><button className="btn" onClick={() => toast(sheet ? "Sheet connected" : "Sheet URL daalein")}>Connect</button></div>
      </Panel>

      <div style={{ height: 16 }} />
      <Panel title="Team Members" sub="Aapki team" action={<button className="act-btn primary" onClick={addMember}><Plus size={13} />Add</button>}>
        {team.map((m, i) => (
          <div className="row-item" key={i}>
            <Avatar name={m.name} i={i} />
            <div><div className="t1">{m.name}</div><div className="t2">{m.role} · {m.phone}</div></div>
            <div className="right">
              <button className="act-btn" onClick={() => { setTeam((t) => t.filter((_, j) => j !== i)); toast("Member removed"); }}>
                <Trash2 size={13} />
              </button>
            </div>
          </div>
        ))}
      </Panel>

      <div style={{ height: 16 }} />
      <Panel title="Notifications" sub="Aapko kab alert milega">
        {[
          ["hot", "New hot lead aaye"],
          ["visit", "Site visit book ho"],
          ["daily", "Roz subah daily summary"],
        ].map(([k, label]) => (
          <div className="set-row" key={k}>
            <div className="lab">{label}</div>
            <Toggle on={notif[k]} onClick={() => setNotif((n) => ({ ...n, [k]: !n[k] }))} />
          </div>
        ))}
      </Panel>
    </div>
  );
}
