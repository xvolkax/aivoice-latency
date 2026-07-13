import React from "react";
import { Play, Sparkles, ArrowRight, X, Check, Smile, Meh, Frown, AlertCircle } from "lucide-react";
import { Avatar, Badge, fmtDur, fmtTime, tierTone } from "./ui";

const SENTI = {
  Positive: { icon: Smile, tone: "ok" },
  Neutral: { icon: Meh, tone: "gray" },
  Negative: { icon: Frown, tone: "hot" },
};

export default function CallDrawer({ call, onClose }) {
  if (!call) return null;
  const tier = call.tier || (call.score >= 75 ? "hot" : call.score >= 55 ? "warm" : "cold");
  const Senti = (SENTI[call.sentiment] || SENTI.Neutral).icon;
  // Build summary only from fields we actually extracted (no awkward "—").
  const parts = [];
  if (call.type) parts.push(`a ${call.type}`);
  if (call.location) parts.push(`in ${call.location}`);
  if (call.budgetText) parts.push(`with a budget around ${call.budgetText}`);
  const summary = call.summary || (parts.length
    ? `Customer ${call.caller_name ? call.caller_name + " " : ""}is looking for ${parts.join(" ")}.`
    : `${call.intent} call — no specific property details were captured.`);

  return (
    <div className="overlay" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div className="drawer">
        <div className="dh2">
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <Avatar name={call.caller_name || "?"} i={4} />
            <div>
              <div style={{ fontWeight: 700, fontSize: 15 }}>{call.caller_name || "Unknown caller"}</div>
              <div style={{ color: "#8b90a3", fontSize: 12.5 }}>{call.caller_phone || "No number"} · {fmtTime(call.started_at)}</div>
            </div>
          </div>
          <button className="x" onClick={onClose}><X size={16} /></button>
        </div>

        <div className="db">
          <div style={{ display: "flex", gap: 8, marginBottom: 16, flexWrap: "wrap" }}>
            <Badge tone={tierTone(tier)}>{tier.toUpperCase()} LEAD · {call.score}</Badge>
            <Badge tone="brand">{call.intent}</Badge>
            <Badge tone="gray">{fmtDur(call.duration_seconds)}</Badge>
          </div>

          {/* Recording */}
          {call.recording ? (
            <audio controls src={call.recording} style={{ width: "100%", marginBottom: 16, height: 40 }} />
          ) : (
            <div className="audio">
              <button className="playbtn" disabled style={{ opacity: 0.5 }}><Play size={16} fill="#fff" /></button>
              <div className="wave">{Array.from({ length: 40 }).map((_, i) => <i key={i} style={{ height: 5 }} />)}</div>
              <span style={{ fontSize: 11.5, color: "#8b90a3" }}>Recording not available</span>
            </div>
          )}

          {/* Site visit + WhatsApp status */}
          {(call.wantsVisit || call.appointment_date || call.waConfirm) && (
            <div className="wa-status">
              <div className="wa-row">
                {(call.wantsVisit || call.appointment_date)
                  ? <><Check size={15} color="#10b981" /> Site Visit Booked{call.appointment_date ? ` · ${call.appointment_date}${call.appointment_time ? " " + call.appointment_time : ""}` : ""}</>
                  : <><X size={15} color="#8b90a3" /> Site visit not booked</>}
              </div>
              <div className="wa-row">
                {call.waConfirm === "sent" && <><Check size={15} color="#10b981" /> WhatsApp Confirmation Sent</>}
                {call.waConfirm === "logged" && <><Check size={15} color="#f59e0b" /> Confirmation ready (WhatsApp not connected)</>}
                {call.waConfirm === "failed" && <><X size={15} color="#ef4444" /> WhatsApp send failed</>}
                {call.waConfirm === "disabled" && <><X size={15} color="#8b90a3" /> WhatsApp confirmations off</>}
                {!call.waConfirm && <><X size={15} color="#8b90a3" /> No WhatsApp confirmation</>}
              </div>
              {(call.waReminders || []).length > 0 && (
                <div className="wa-row"><Check size={15} color="#10b981" /> {call.waReminders.length} reminder{call.waReminders.length > 1 ? "s" : ""} scheduled (24h + 2h before)</div>
              )}
            </div>
          )}

          {/* AI Summary */}
          <div className="action-box" style={{ marginBottom: 18 }}>
            <Sparkles size={18} color="#5b5bf0" style={{ flexShrink: 0, marginTop: 2 }} />
            <div>
              <div style={{ fontSize: 12, fontWeight: 700, color: "#5b5bf0", marginBottom: 4 }}>AI SUMMARY</div>
              <div style={{ fontSize: 13, color: "#3d4255", lineHeight: 1.5 }}>{summary}</div>
            </div>
          </div>

          {/* Lead quality + score explanation */}
          <div className="sect">Lead Quality — why this score</div>
          <div className="panel" style={{ marginBottom: 18 }}><div className="pb">
            <div style={{ marginBottom: 10 }}><Badge tone={tierTone(tier)}>{tier.toUpperCase()} · {call.score}/100</Badge></div>
            {(call.reasons || []).map((r, i) => (
              <div key={i} style={{ display: "flex", gap: 8, alignItems: "center", fontSize: 13, color: "#3d4255", marginBottom: 7 }}>
                <Check size={15} color="#10b981" />{r}
              </div>
            ))}
          </div></div>

          {/* Extracted info */}
          <div className="sect">Extracted Customer Information</div>
          <div className="panel" style={{ marginBottom: 18 }}><div className="pb">
            <div className="kv"><span className="k">Name</span><span className="v">{call.caller_name || "—"}</span></div>
            <div className="kv"><span className="k">Phone</span><span className="v">{call.caller_phone ? (
              <>{call.caller_phone}{call.phone_valid === false && (
                <span style={{ color: "#e0a800", fontSize: 11.5, marginLeft: 8, fontWeight: 600 }}>⚠ verify</span>
              )}</>
            ) : "—"}</span></div>
            <div className="kv"><span className="k">Budget</span><span className="v">{call.budgetText || "—"}</span></div>
            <div className="kv"><span className="k">Preferred Location</span><span className="v">{call.location || "—"}</span></div>
            <div className="kv"><span className="k">Property Type</span><span className="v">{call.type || "—"}</span></div>
            <div className="kv"><span className="k">Lead Source</span><span className="v">{call.source || "Unknown"}</span></div>
            <div className="kv"><span className="k">Appointment</span><span className="v">{call.appointment || "Not booked"}</span></div>
          </div></div>

          {/* Outcome + sentiment + objections */}
          <div className="grid g-2b" style={{ marginTop: 0, marginBottom: 18 }}>
            <div className="panel"><div className="pb">
              <div className="t2" style={{ marginBottom: 6 }}>Call Outcome</div>
              <div style={{ fontWeight: 700, fontSize: 14 }}>{call.outcome || "—"}</div>
            </div></div>
            <div className="panel"><div className="pb">
              <div className="t2" style={{ marginBottom: 6 }}>Sentiment</div>
              <span className={"badge b-" + (SENTI[call.sentiment] || SENTI.Neutral).tone}><Senti size={13} /> {call.sentiment || "Neutral"}</span>
            </div></div>
          </div>

          {(call.objections || []).length > 0 && (
            <>
              <div className="sect">Objections Mentioned</div>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 18 }}>
                {call.objections.map((o, i) => (
                  <span key={i} className="badge b-warm"><AlertCircle size={13} /> {o}</span>
                ))}
              </div>
            </>
          )}

          {/* Recommendation */}
          <div className="sect">Next Recommended Action</div>
          <div className="action-box" style={{ background: "linear-gradient(135deg,#ecfdf5,#f0fdf9)", borderColor: "#bbf7e0", marginBottom: 18 }}>
            <ArrowRight size={18} color="#10b981" style={{ flexShrink: 0, marginTop: 2 }} />
            <div style={{ fontSize: 13, color: "#3d4255", lineHeight: 1.5 }}>{call.recommendation}</div>
          </div>

          {/* Transcript */}
          <div className="sect">Full Transcript</div>
          <div className="panel"><div className="pb">
            {(call.transcript || []).length ? call.transcript.map((m, i) => (
              <div className={"msg " + (m.speaker === "Priya" ? "priya" : "caller")} key={i}>
                <span className="who">{m.speaker}</span><span className="tx">{m.text}</span>
              </div>
            )) : <div style={{ color: "#8b90a3", fontSize: 13 }}>Transcript available nahi hai.</div>}
          </div></div>
        </div>
      </div>
    </div>
  );
}
