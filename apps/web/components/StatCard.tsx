export function StatCard({
  label,
  value,
  hint,
  tone,
}: {
  label: string;
  value: string;
  hint?: string;
  tone?: "up" | "down" | "neutral";
}) {
  return (
    <div className="card stat-card">
      <div className="metric-label">{label}</div>
      <div className={`metric-value ${tone === "up" ? "text-up" : tone === "down" ? "text-down" : ""}`}>
        {value}
      </div>
      {hint && <div className="metric-hint">{hint}</div>}
    </div>
  );
}
