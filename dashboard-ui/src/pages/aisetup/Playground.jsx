import React, { useState, useRef, useEffect } from "react";
import { Send, Sparkles, RotateCcw } from "lucide-react";
import { Panel } from "../../components/ui";
import { SetupIntro } from "../../components/setup";

const SUGGESTIONS = [
  "Mujhe Danapur mein 2BHK chahiye",
  "Aapke paas kaunse projects hain?",
  "Site visit book karni hai",
  "Budget 30 lakh hai, kya milega?",
];

export default function Playground() {
  const [msgs, setMsgs] = useState([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const endRef = useRef();

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [msgs, busy]);

  const send = async (textArg) => {
    const text = (textArg ?? input).trim();
    if (!text || busy) return;
    const history = msgs.map((m) => ({ role: m.role, content: m.text }));
    setMsgs((m) => [...m, { role: "user", text }]);
    setInput("");
    setBusy(true);
    try {
      const r = await fetch("/api/playground", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text, history }),
      });
      let sources = [];
      try { sources = JSON.parse(r.headers.get("X-Sources-Used") || "[]"); } catch { /* noop */ }
      // Add an empty assistant message, then fill it as tokens stream in.
      setMsgs((m) => [...m, { role: "assistant", text: "", sources }]);
      const reader = r.body.getReader();
      const dec = new TextDecoder();
      let acc = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        acc += dec.decode(value, { stream: true });
        setMsgs((m) => { const c = [...m]; c[c.length - 1] = { ...c[c.length - 1], text: acc }; return c; });
      }
      if (!acc) setMsgs((m) => { const c = [...m]; c[c.length - 1] = { ...c[c.length - 1], text: "(no response)" }; return c; });
    } catch {
      setMsgs((m) => [...m, { role: "assistant", text: "Connection error — backend chal raha hai kya?" }]);
    } finally { setBusy(false); }
  };

  return (
    <div className="content" style={{ maxWidth: 820 }}>
      <SetupIntro title="AI Playground">
        Live jaane se pehle AI ko yahan test karein. Customer ki tarah sawaal poochhein aur dekhein ki
        AI kaise jawab deta hai. Yahan ki baatein kisi lead report mein save nahi hotीं.
      </SetupIntro>

      <Panel title="Test conversation" sub="Aap = customer · AI = aapki Priya"
        action={msgs.length > 0 && <button className="act-btn" onClick={() => setMsgs([])}><RotateCcw size={13} />Reset</button>}>
        <div className="pg-chat">
          {msgs.length === 0 && (
            <div className="pg-empty">
              <Sparkles size={22} color="#5b5bf0" />
              <div style={{ margin: "10px 0 4px", fontWeight: 600, color: "#0f1222" }}>Apni AI se baat karke dekhein</div>
              <div style={{ fontSize: 13, color: "#8b90a3" }}>Niche ek sawaal chunें ya khud type karein</div>
              <div className="pg-sugs">
                {SUGGESTIONS.map((s, i) => <button key={i} className="pg-sug" onClick={() => send(s)}>{s}</button>)}
              </div>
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
          {busy && <div className="pg-msg assistant"><div className="pg-bubble pg-typing">Priya soch rahi hai…</div></div>}
          <div ref={endRef} />
        </div>

        <div className="pg-input">
          <input value={input} placeholder="Customer ki tarah kuch poochhein..."
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter") send(); }} disabled={busy} />
          <button className="btn" onClick={() => send()} disabled={busy || !input.trim()}>
            <Send size={15} />
          </button>
        </div>
      </Panel>
    </div>
  );
}
