"use client";

import { useCallback, useEffect, useState } from "react";
import { EquityChart } from "../../components/EquityChart";
import { StatCard } from "../../components/StatCard";
import { useToast } from "../../components/Toast";
import { apiGet, apiPost } from "../../lib/api";

type Position = {
  symbol: string;
  qty: number;
  avg_price: number;
  mark_price: number;
  notional: number;
  unrealized_pnl: number;
  unrealized_pnl_pct: number;
};

type PortResp = {
  portfolio: {
    equity: number;
    cash: number;
    open_positions: number;
    gross_exposure: number;
    drawdown_pct: number;
  };
  positions: Position[];
  equity_history: { ts: string; equity: number; event: string }[];
};

type OrdersResp = {
  fills: Array<{
    id: string;
    symbol: string;
    side: string;
    qty: number;
    price: number;
    ts: string;
    mode: string;
  }>;
};

export default function PortfolioPage() {
  const { push } = useToast();
  const [data, setData] = useState<PortResp | null>(null);
  const [fills, setFills] = useState<OrdersResp["fills"]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setError(null);
      const [p, o] = await Promise.all([
        apiGet<PortResp>("/api/v1/portfolio"),
        apiGet<OrdersResp>("/api/v1/orders"),
      ]);
      setData(p);
      setFills(o.fills || []);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed");
    }
  }, []);

  useEffect(() => {
    void load();
    const t = setInterval(() => void load(), 10000);
    return () => clearInterval(t);
  }, [load]);

  async function flatten() {
    try {
      await apiPost("/api/v1/positions/flatten", {});
      push("Positions flattened (paper)", "ok");
      await load();
    } catch (e) {
      push(e instanceof Error ? e.message : "Flatten failed", "err");
    }
  }

  async function reset() {
    try {
      await apiPost("/api/v1/autopilot/reset-1000", {});
      push("Portfolio reset to $1,000 paper", "ok");
      await load();
    } catch (e) {
      push(e instanceof Error ? e.message : "Reset failed", "err");
    }
  }

  const hist =
    data?.equity_history?.map((h) => ({
      date: h.ts.slice(0, 19).replace("T", " "),
      equity: h.equity,
    })) || [];

  return (
    <div>
      <section className="hero">
        <h1>Paper portfolio</h1>
        <p>
          Live demo account updated when risk-approved signals auto-fill. Long-only. Fees 5 bps
          simulated. Not a real brokerage account.
        </p>
      </section>

      {error && <div className="error">{error}</div>}

      <div className="grid grid-4" style={{ marginBottom: "1rem" }}>
        <StatCard
          label="Equity"
          value={data ? `$${data.portfolio.equity.toLocaleString(undefined, { maximumFractionDigits: 0 })}` : "—"}
        />
        <StatCard
          label="Cash"
          value={data ? `$${data.portfolio.cash.toLocaleString(undefined, { maximumFractionDigits: 0 })}` : "—"}
        />
        <StatCard label="Open positions" value={data ? String(data.portfolio.open_positions) : "—"} />
        <StatCard
          label="Drawdown"
          value={data ? `${(data.portfolio.drawdown_pct * 100).toFixed(2)}%` : "—"}
          tone="down"
        />
      </div>

      <div className="btn-row" style={{ marginTop: 0, marginBottom: "1rem" }}>
        <button className="btn" onClick={() => void load()}>
          Refresh
        </button>
        <button className="btn btn-danger" onClick={() => void flatten()}>
          Flatten all
        </button>
        <button className="btn btn-ghost" onClick={() => void reset()}>
          Reset $1,000
        </button>
      </div>

      <div className="card" style={{ marginBottom: "1rem" }}>
        <h2>Session equity path</h2>
        <EquityChart data={hist} height={260} />
      </div>

      <div className="grid grid-2">
        <div className="card">
          <h2>Positions</h2>
          {!data?.positions?.length && <p className="muted">No open positions. Generate an approved BUY signal.</p>}
          {!!data?.positions?.length && (
            <table className="table">
              <thead>
                <tr>
                  <th>Symbol</th>
                  <th>Qty</th>
                  <th>Avg</th>
                  <th>Mark</th>
                  <th>uPnL</th>
                </tr>
              </thead>
              <tbody>
                {data.positions.map((p) => (
                  <tr key={p.symbol}>
                    <td>
                      <strong>{p.symbol}</strong>
                    </td>
                    <td className="mono">{p.qty.toFixed(4)}</td>
                    <td className="mono">{p.avg_price.toFixed(2)}</td>
                    <td className="mono">{p.mark_price.toFixed(2)}</td>
                    <td className={p.unrealized_pnl >= 0 ? "text-up mono" : "text-down mono"}>
                      {p.unrealized_pnl.toFixed(2)} ({p.unrealized_pnl_pct.toFixed(2)}%)
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <div className="card">
          <h2>Recent fills</h2>
          {!fills.length && <p className="muted">No paper fills yet.</p>}
          {!!fills.length && (
            <table className="table">
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Side</th>
                  <th>Symbol</th>
                  <th>Qty</th>
                  <th>Px</th>
                </tr>
              </thead>
              <tbody>
                {fills.map((f) => (
                  <tr key={f.id}>
                    <td className="mono muted">{new Date(f.ts).toLocaleString()}</td>
                    <td>{f.side}</td>
                    <td>{f.symbol}</td>
                    <td className="mono">{f.qty.toFixed(4)}</td>
                    <td className="mono">{f.price.toFixed(2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  );
}
