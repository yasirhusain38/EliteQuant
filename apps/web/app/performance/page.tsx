"use client";

import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { EquityChart } from "../../components/EquityChart";
import { StatCard } from "../../components/StatCard";
import { apiGet } from "../../lib/api";

export default function PerformancePage() {
  const [equity, setEquity] = useState<{ date: string; equity: number }[]>([]);
  const [monthly, setMonthly] = useState<{ month: string; return_pct: number }[]>([]);
  const [metrics, setMetrics] = useState<Record<string, number> | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      try {
        const [c, m, s] = await Promise.all([
          apiGet<{ points: { date: string; equity: number }[] }>(
            "/api/v1/performance/equity-curve?days=180",
          ),
          apiGet<{ items: { month: string; return_pct: number }[] }>("/api/v1/performance/monthly"),
          apiGet<{ metrics: Record<string, number> }>("/api/v1/performance/summary"),
        ]);
        setEquity(c.points);
        setMonthly(m.items);
        setMetrics(s.metrics);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Failed");
      }
    })();
  }, []);

  return (
    <div>
      <section className="hero">
        <h1>Performance analytics</h1>
        <p>
          Desk metrics for operator visibility. Until paper fills are persisted, series are marked
          as simulation — not a marketed track record.
        </p>
      </section>

      <div className="banner">
        Simulated demo metrics only. Real ship gates: beat SPY & EMA baselines, MaxDD &lt; 25%, PF
        &gt; 1.2, ≥200 OOS trades, cost stress, then 60d paper soak.
      </div>

      {error && <div className="error">{error}</div>}

      <div className="grid grid-4" style={{ marginBottom: "1rem" }}>
        <StatCard label="Sharpe (sim)" value={metrics ? String(metrics.sharpe_sim) : "—"} />
        <StatCard
          label="Profit factor"
          value={metrics ? String(metrics.profit_factor_sim) : "—"}
        />
        <StatCard
          label="Win rate"
          value={metrics ? `${(metrics.win_rate_sim * 100).toFixed(1)}%` : "—"}
        />
        <StatCard label="Trades (sim)" value={metrics ? String(metrics.trades_sim) : "—"} />
      </div>

      <div className="card" style={{ marginBottom: "1rem" }}>
        <h2>Equity curve</h2>
        <EquityChart data={equity} height={320} />
      </div>

      <div className="card">
        <h2>Monthly returns (sim %)</h2>
        <div style={{ width: "100%", height: 280 }}>
          <ResponsiveContainer>
            <BarChart data={monthly}>
              <CartesianGrid stroke="#1e2a40" strokeDasharray="3 3" />
              <XAxis dataKey="month" tick={{ fill: "#8b9bb8", fontSize: 11 }} />
              <YAxis tick={{ fill: "#8b9bb8", fontSize: 11 }} />
              <Tooltip
                contentStyle={{
                  background: "#121a2b",
                  border: "1px solid #1e2a40",
                  borderRadius: 10,
                }}
              />
              <Bar dataKey="return_pct" fill="#3d9cf0" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}
