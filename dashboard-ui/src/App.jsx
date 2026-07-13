import React, { useState } from "react";
import Sidebar from "./components/Sidebar";
import Topbar from "./components/Topbar";
import { Toaster } from "./components/ui";
import Overview from "./pages/Overview";
import Calls from "./pages/Calls";
import Leads from "./pages/Leads";
import Appointments from "./pages/Appointments";
import Analytics from "./pages/Analytics";
import Campaign from "./pages/Campaign";
import Settings from "./pages/Settings";
import BusinessProfile from "./pages/aisetup/BusinessProfile";
import AIPersona from "./pages/aisetup/AIPersona";
import KnowledgeBase from "./pages/aisetup/KnowledgeBase";
import CallRouting from "./pages/aisetup/CallRouting";
import LeadRules from "./pages/aisetup/LeadRules";
import CRM from "./pages/aisetup/CRM";
import Playground from "./pages/aisetup/Playground";

export default function App() {
  const [page, setPage] = useState("overview");
  const [showSide, setShowSide] = useState(false);
  const go = (p) => { setPage(p); setShowSide(false); };

  // Let deep components (e.g. Setup Progress) request navigation without prop-drilling.
  React.useEffect(() => {
    const on = (e) => go(e.detail);
    window.addEventListener("kiro-nav", on);
    return () => window.removeEventListener("kiro-nav", on);
  }, []);

  const render = () => {
    switch (page) {
      case "calls": return <Calls />;
      case "leads": return <Leads />;
      case "appointments": return <Appointments />;
      case "analytics": return <Analytics />;
      case "campaign": return <Campaign />;
      case "settings": return <Settings />;
      case "ai-business": return <BusinessProfile />;
      case "ai-persona": return <AIPersona />;
      case "ai-knowledge": return <KnowledgeBase />;
      case "ai-routing": return <CallRouting />;
      case "ai-leadrules": return <LeadRules />;
      case "ai-crm": return <CRM />;
      case "ai-playground": return <Playground />;
      default: return <Overview goToLeads={() => go("leads")} />;
    }
  };

  return (
    <div className="app">
      <Sidebar page={page} setPage={go} show={showSide} />
      <div className="main">
        <Topbar page={page} onMenu={() => setShowSide((s) => !s)} />
        {render()}
      </div>
      <Toaster />
    </div>
  );
}
