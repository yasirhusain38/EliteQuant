"use client";

import { useState } from "react";
import { apiPost } from "../../lib/api";

type Report = {
  id: string;
  status: string;
  metrics: Record<string, number>;
  ship_gates: Record<string, boolean>;
  disclaimer: string;
  request: { symbols: string[]; start: string; end: string; strategy: string };
};

export default function BacktestPage() {
  const [symbols, setSymbols] = useState("AAPL,MSFT,NVDA");
  const [start, setStart] = useState("2022-01-01");
  const [end, setEnd] = useState("2025-12-31");
  const [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function run() {
    setLoading(true);
    setError(null);
    try {
      const body = {
        symbols: symbols.split(",").map((s) => s.trim()).filter(Boolean),
        start,
        end,
        strategy: "confluence_meta_v13",
        initial_capital: 100000,
      };
      const res = await apiPost<Report>("/api/v1/backtests", body);
      setReport(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div>
      <section className="hero">
        <h1>Backtest lab</h1>
        <p>
          UI for walk-forward reports. Current backend returns a <strong>mock</strong> structured
          report so the website can ship — real VectorBT/walk-forward engine lands in the data PR.
        </p>
      </section>

      <div className="banner">
        MOCK results only — do not trade on these numbers. Production path: purged walk-forward,
        cost stress, 2008/2020/2022 stress, baselines SPY + EMA cross.
      </div>

      <div className="grid grid-2-eq">
        <div className="card">
          <h2>Configuration</h2>
          <div className="field">
            <label>Symbols (comma-separated)</label>
            <input className="input" value={symbols} onChange={(e) => setSymbols(e.target.value)} />
          </div>
          <div className="field">
            <label>Start</label>
            <input className="input" type="date" value={start} onChange={(e) => setStart(e.target.value)} />
          </div>
          <div className="field">
            <label>End</label>
            <input className="input" type="date" value={end} onChange={(e) => setEnd(e.target.value)} />
          </div>
          <div className="btn-row">
            <button className="btn btn-primary" disabled={loading} onClick={() => void run()}>
              {loading ? "Running…" : "Run backtest"}
            </button>
          </div>
          {error && <div className="error">{error}</div>}
        </div>

        <div className="card">
          <h2>Results</h2>
          {!report && <p className="muted">Run a job to see metrics table + ship gates.</p>}
          {report && (
            <>
              <p className="muted mono">job {report.id.slice(0, 8)} · {report.status}</p>
              <table className="table">
                <tbody>
                  {Object.entries(report.metrics).map(([k, v]) => (
                    <tr key={k}>
                      <td className="muted">{k}</td>
                      <td className="mono">
                        {typeof v === "number" && k.includes("drawdown")
                          ? `${(v * 100).toFixed(2)}%`
                          : typeof v === "number" && (k.includes("return") || k.includes("rate"))
                            ? v < 2
                              ? `${(v * 100).toFixed(2)}%`
                              : v.toFixed(3)
                            : String(v)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <h3 style={{ marginTop: "1rem" }}>Ship gates</h3>
              <div className="gate-grid">
                {Object.entries(report.ship_gates).map(([k, ok]) => (
                  <div key={k} className={`gate ${ok ? "pass" : "fail"}`}>
                    {ok ? "✓" : "✗"} {k}
                  </div>
                ))}
              </div>
              <p className="tiny muted" style={{ marginTop: "0.85rem" }}>
                {report.disclaimer}
              </p>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
