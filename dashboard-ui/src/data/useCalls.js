import { useEffect, useState, useCallback } from "react";
import { enrichCall } from "./metrics";

// Single source of truth for the whole dashboard: real calls from the backend.
// No demo/fake fallback — if there are no calls, pages show honest empty states.
export function useCalls() {
  const [calls, setCalls] = useState([]);
  const [state, setState] = useState("loading"); // loading | ok | error

  const reload = useCallback(() => {
    setState("loading");
    fetch("/api/calls")
      .then((r) => r.json())
      .then((d) => {
        setCalls((d.calls || []).map(enrichCall));
        setState("ok");
      })
      .catch(() => setState("error"));
  }, []);

  useEffect(() => { reload(); }, [reload]);

  return { calls, state, reload };
}
