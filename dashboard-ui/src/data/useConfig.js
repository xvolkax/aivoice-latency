import { useEffect, useState, useCallback } from "react";

// Loads + saves the agency-editable AI configuration (AI Setup screens).
// Saving sends only the changed section as a patch; backend deep-merges it.
export function useConfig() {
  const [config, setConfig] = useState(null);
  const [state, setState] = useState("loading"); // loading | ok | error
  const [saving, setSaving] = useState(false);

  const reload = useCallback(() => {
    setState("loading");
    fetch("/api/config")
      .then((r) => r.json())
      .then((d) => { setConfig(d); setState("ok"); })
      .catch(() => setState("error"));
  }, []);

  useEffect(() => { reload(); }, [reload]);

  // Save one section (e.g. "businessProfile") with its new value.
  const saveSection = useCallback(async (section, value) => {
    setSaving(true);
    try {
      const r = await fetch("/api/config", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ [section]: value }),
      });
      const full = await r.json();
      setConfig(full);
      return true;
    } catch {
      return false;
    } finally {
      setSaving(false);
    }
  }, []);

  return { config, state, saving, reload, saveSection };
}
