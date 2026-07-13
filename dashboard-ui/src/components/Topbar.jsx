import React from "react";
import { Search, Calendar, Menu, Download } from "lucide-react";

const TITLES = {
  overview: ["Overview", "Aapke business ka live snapshot"],
  calls: ["Calls", "AI receptionist ki saari calls"],
  leads: ["Leads", "Qualified leads, CRM view"],
  appointments: ["Appointments", "Site visits & follow-ups"],
  analytics: ["Analytics", "Performance & trends"],
  settings: ["Settings", "Apne AI agent ko configure karein"],
  "ai-business": ["Business Profile", "AI ko apne business ki jaankari dein"],
  "ai-persona": ["AI Persona", "AI kaise baat kare, decide karein"],
  "ai-knowledge": ["Business Knowledge", "AI ke liye company knowledge"],
  "ai-routing": ["Call Routing", "Calls kahan jaayein, set karein"],
  "ai-leadrules": ["Lead Rules", "Lead quality ke rules"],
  "ai-crm": ["CRM & Data Sources", "Apne tools jodein"],
  "ai-playground": ["AI Playground", "Live jaane se pehle AI test karein"],
};

export default function Topbar({ page, onMenu }) {
  const [title, sub] = TITLES[page] || ["", ""];
  return (
    <div className="topbar">
      <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
        <button className="menu-btn" onClick={onMenu}><Menu size={20} /></button>
        <div className="pt">{title}<small>{sub}</small></div>
      </div>
      <div className="tools">
        <div className="search">
          <Search size={15} />
          <input placeholder="Search leads, calls..." />
        </div>
        <button className="chip"><Calendar size={15} />This Week</button>
        <button className="chip"><Download size={15} />Export</button>
      </div>
    </div>
  );
}
