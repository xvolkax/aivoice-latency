import React, { useState } from "react";
import { Avatar, Badge, Panel, Loading, ErrorState, Empty, fmtDur, fmtTime } from "../components/ui";
import CallDrawer from "../components/CallDrawer";
import { useCalls } from "../data/useCalls";

export default function Calls() {
  const { calls, state, reload } = useCalls();
  const [active, setActive] = useState(null);

  const sorted = [...calls].sort((a, b) => (b.started_at || "").localeCompare(a.started_at || ""));

  return (
    <div className="content">
      <Panel title="All Calls" sub="Priya ne jo calls handle ki" pad={false}
        action={<button className="link" onClick={reload}>Refresh</button>}>
        {state === "loading" && <Loading rows={6} />}
        {state === "error" && <ErrorState onRetry={reload} />}
        {state === "ok" && (sorted.length ? (
          <div className="scrollx">
            <table className="tbl">
              <thead><tr>
                <th>Caller</th><th>Duration</th><th>Intent</th><th>Lead Score</th><th>Status</th><th>Date</th>
              </tr></thead>
              <tbody>
                {sorted.map((c, i) => (
                  <tr key={c.id || i} onClick={() => setActive(c)}>
                    <td>
                      <div className="cellname">
                        <Avatar name={c.caller_name || "?"} i={i} size={34} />
                        <div>
                          <div className="t1">{c.caller_name || "Unknown"}</div>
                          <div className="t2">{c.caller_phone || "No number"}</div>
                        </div>
                      </div>
                    </td>
                    <td>{fmtDur(c.duration_seconds)}</td>
                    <td><Badge tone="brand">{c.intent}</Badge></td>
                    <td><b style={{ color: c.tier === "hot" ? "#ef4444" : c.tier === "warm" ? "#f59e0b" : "#3b82f6" }}>{c.score}</b></td>
                    <td><Badge tone={c.tier === "hot" ? "ok" : c.tier === "warm" ? "warm" : "gray"}>{c.qualified ? "Qualified" : "Info"}</Badge></td>
                    <td style={{ color: "#8b90a3" }}>{fmtTime(c.started_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty title="Abhi koi call nahi aayi" msg="Jab Priya pe call aayegi, woh yahan transcript aur lead score ke saath dikhegi." />
        ))}
      </Panel>
      {active && <CallDrawer call={active} onClose={() => setActive(null)} />}
    </div>
  );
}
