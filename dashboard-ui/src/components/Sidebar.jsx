import React from "react";
import { LayoutDashboard, PhoneCall, Users, CalendarDays, BarChart3, Settings,
  Building2, Bot, BookOpen, PhoneForwarded, Filter, Database, FlaskConical, Sparkles, Megaphone } from "lucide-react";

const NAV = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "calls", label: "Calls", icon: PhoneCall },
  { id: "campaign", label: "Campaign", icon: Megaphone },
  { id: "leads", label: "Leads", icon: Users },
  { id: "appointments", label: "Appointments", icon: CalendarDays },
  { id: "analytics", label: "Analytics", icon: BarChart3 },
];

const AI_SETUP = [
  { id: "ai-business", label: "Business Profile", icon: Building2 },
  { id: "ai-persona", label: "AI Persona", icon: Bot },
  { id: "ai-knowledge", label: "Business Knowledge", icon: BookOpen },
  { id: "ai-routing", label: "Call Routing", icon: PhoneForwarded },
  { id: "ai-leadrules", label: "Lead Rules", icon: Filter },
  { id: "ai-crm", label: "CRM & Data", icon: Database },
  { id: "ai-playground", label: "AI Playground", icon: FlaskConical },
];

export default function Sidebar({ page, setPage, show }) {
  return (
    <aside className={"sidebar" + (show ? " show" : "")}>
      <div className="brand">
        <div className="logo">P</div>
        <div className="name">Priya AI<small>Voice Intelligence</small></div>
      </div>

      <nav className="nav">
        <div className="sec">Workspace</div>
        {NAV.map((n) => (
          <button key={n.id} className={page === n.id ? "active" : ""} onClick={() => setPage(n.id)}>
            <n.icon size={18} />{n.label}
          </button>
        ))}

        <div className="sec"><Sparkles size={11} style={{ verticalAlign: "-1px", marginRight: 5 }} />AI Setup</div>
        {AI_SETUP.map((n) => (
          <button key={n.id} className={page === n.id ? "active" : ""} onClick={() => setPage(n.id)}>
            <n.icon size={18} />{n.label}
          </button>
        ))}

        <div className="sec">Configure</div>
        <button className={page === "settings" ? "active" : ""} onClick={() => setPage("settings")}>
          <Settings size={18} />Settings
        </button>
      </nav>

      <div className="side-foot">
        <div className="side-user">
          <div className="av">SB</div>
          <div>
            <div className="nm">Shree Balaji</div>
            <div className="rl">Agency Owner</div>
          </div>
        </div>
      </div>
    </aside>
  );
}
