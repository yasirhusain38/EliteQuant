export function SideBadge({ side }: { side: string }) {
  const cls =
    side === "BUY" ? "badge-buy" : side === "SELL" ? "badge-sell" : "badge-hold";
  return <span className={`badge ${cls}`}>{side}</span>;
}
