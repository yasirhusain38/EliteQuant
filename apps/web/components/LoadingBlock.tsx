export function LoadingBlock({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="loading-block">
      <div className="spinner" />
      <span className="muted">{label}</span>
    </div>
  );
}
