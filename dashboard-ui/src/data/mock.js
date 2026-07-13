// Only non-business-data UI helpers live here now.
// All metrics/insights/leads/appointments are computed in metrics.js from real calls.

export function avatarColor(i = 0) {
  const c = ["#5b5bf0", "#10b981", "#f59e0b", "#ef4444", "#3b82f6", "#8b5cf6", "#ec4899", "#14b8a6"];
  return c[i % c.length];
}
