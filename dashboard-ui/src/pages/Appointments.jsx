import React, { useState } from "react";
import { Check, CalendarClock, CheckCircle2, MapPin, MessageCircle } from "lucide-react";
import { Panel, Badge, Loading, ErrorState, Empty, fmtTime, toast } from "../components/ui";
import { useCalls } from "../data/useCalls";
import { appointmentsFromCalls } from "../data/metrics";

const DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

export default function Appointments() {
  const { calls, state, reload } = useCalls();
  const [done, setDone] = useState({});

  if (state === "loading") return <div className="content"><Loading rows={6} /></div>;
  if (state === "error") return <div className="content"><Panel><ErrorState onRetry={reload} /></Panel></div>;

  const appts = appointmentsFromCalls(calls);

  // Calendar: mark the day each site-visit request came in (current month, real dates).
  const now = new Date();
  const year = now.getFullYear(), month = now.getMonth();
  const first = new Date(year, month, 1).getDay();
  const daysIn = new Date(year, month + 1, 0).getDate();
  const today = now.getDate();
  const monthName = now.toLocaleString("en-IN", { month: "long", year: "numeric" });
  const byDay = {};
  appts.forEach((a) => {
    const d = new Date(a.when);
    if (d.getFullYear() === year && d.getMonth() === month) {
      (byDay[d.getDate()] = byDay[d.getDate()] || []).push(a);
    }
  });
  const cells = [];
  for (let i = 0; i < first; i++) cells.push(null);
  for (let d = 1; d <= daysIn; d++) cells.push(d);

  return (
    <div className="content">
      <div className="grid g-2">
        <Panel title={monthName} sub="Site visit dates (jis din visit booked hai)">
          <div className="cal">
            {DAYS.map((d) => <div key={d} className="dh">{d}</div>)}
            {cells.map((d, i) => (
              <div key={i} className={"cell" + (d === null ? " out" : "") + (d === today ? " today" : "")}>
                {d && <div className="dn">{d}</div>}
                {d && (byDay[d] || []).map((a, j) => <div key={j} className="ev visit">{a.name}{a.time ? ` ${a.time}` : ""}</div>)}
              </div>
            ))}
          </div>
        </Panel>

        <Panel title="Site Visit Requests" sub="Inhe schedule karein">
          {appts.length ? appts.map((a, i) => {
            const isDone = done[a.id];
            const dateLabel = a.when ? new Date(a.when).toLocaleDateString("en-IN", { weekday: "short", day: "2-digit", month: "short" }) : "Date pending";
            return (
              <div className="row-item" key={a.id} style={isDone ? { opacity: 0.55 } : {}}>
                <div className="av-sm" style={{ background: "#5b5bf0" }}><MapPin size={16} /></div>
                <div style={{ flex: 1 }}>
                  <div className="t1" style={isDone ? { textDecoration: "line-through" } : {}}>{a.name}</div>
                  <div className="t2">{a.area} · {dateLabel}{a.time ? ` · ${a.time}` : ""}{!a.resolved ? " (confirm)" : ""}</div>
                  <div style={{ display: "flex", gap: 6, marginTop: 5, flexWrap: "wrap" }}>
                    {(a.waConfirm === "sent" || a.waConfirm === "logged")
                      ? <Badge tone="ok"><MessageCircle size={11} /> WhatsApp Sent</Badge>
                      : a.waConfirm === "disabled"
                      ? <Badge tone="gray"><MessageCircle size={11} /> WhatsApp Off</Badge>
                      : <Badge tone="gray"><MessageCircle size={11} /> No WhatsApp</Badge>}
                    {a.waReminders > 0 && <Badge tone="brand">{a.waReminders} Reminder{a.waReminders > 1 ? "s" : ""} Scheduled</Badge>}
                  </div>
                </div>
                {isDone ? <Badge tone="ok"><CheckCircle2 size={13} /> Done</Badge> : (
                  <div style={{ display: "flex", gap: 7 }}>
                    <button className="act-btn" onClick={() => toast(`Reschedule: ${a.name}`)}><CalendarClock size={13} />Reschedule</button>
                    <button className="act-btn primary" onClick={() => { setDone((x) => ({ ...x, [a.id]: true })); toast(`${a.name} marked completed`); }}><Check size={13} />Done</button>
                  </div>
                )}
              </div>
            );
          }) : <Empty title="Koi site visit request nahi" msg="Jab caller visit maangega, woh yahan aayega." />}
        </Panel>
      </div>
    </div>
  );
}
