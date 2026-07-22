"use client";

import { useEffect, useState } from "react";
import { apiDelete, apiGet, apiPost } from "../../lib/api";

type Limits = Record<string, number | boolean | string>;
type Halt = { halted: boolean; reason?: string | null; halted_at?: string | null };
type Orders = {
  items: Array<{
    id: string;
    symbol: string;
    side: string;
    qty: number;
    stop_loss?: number | null;
    take_profit?: number | null;
    risk_notes?: string[];
    checksum?: string;
  }>;
  rejects: Array<{ reason: string; symbol: string; at: string }>;
};

export default function RiskPage() {
  const [limits, setLimits] = useState<Limits | null>(null);
  const [halt, setHalt] = useState<Halt | null>(null);
  const [orders, setOrders] = useState<Orders | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    try {
      setError(null);
      const [l, h, o] = await Promise.all([
        apiGet<Limits>("/api/v1/risk/limits"),
        apiGet<Halt>("/api/v1/risk/halt"),
        apiGet<Orders>("/api/v1/orders"),
      ]);
      setLimits(l);
      setHalt(h);
      setOrders(o);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed");
    }
  }

  useEffect(() => {
    void load();
  }, []);

  async function toggle() {
    if (halt?.halted) await apiDelete("/api/v1/risk/halt");
    else await apiPost("/api/v1/risk/halt", { reason: "risk_console" });
    await load();
  }

  return (
    <div>
      <section className="hero">
        <h1>Risk console</h1>
        <p>
          Hard portfolio limits and kill switch. Execution accepts only sealed{" "}
          <code className="mono">RiskCheckedOrder</code> payloads. Max risk/trade 1–2% of equity
          with ATR stops.
        </p>
      </section>

      {error && <div className="error">{error}</div>}

      <div className="grid grid-2">
        <div className="card">
          <h2>Kill switch</h2>
          <p>
            Status:{" "}
            <span className={`badge ${halt?.halted ? "badge-halt" : "badge-ok"}`}>
              {halt?.halted ? "HALTED" : "ACTIVE"}
            </span>
          </p>
          {halt?.reason && <p className="muted">Reason: {halt.reason}</p>}
          <div className="btn-row">
            <button className="btn btn-danger" onClick={() => void toggle()}>
              {halt?.halted ? "Clear halt" : "Engage halt"}
            </button>
            <button className="btn" onClick={() => void load()}>
              Refresh
            </button>
          </div>
          <p className="tiny muted">
            Auto-flatten on halt is OFF by default (safer ops). New orders are blocked when halted.
          </p>
        </div>

        <div className="card">
          <h2>Limits</h2>
          {limits && (
            <table className="table">
              <tbody>
                {Object.entries(limits).map(([k, v]) => (
                  <tr key={k}>
                    <td className="muted mono">{k}</td>
                    <td>{String(v)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>

      <div className="grid grid-2" style={{ marginTop: "1rem" }}>
        <div className="card">
          <h2>Risk-checked orders</h2>
          {!orders?.items?.length && <p className="muted">No approved orders yet.</p>}
          {!!orders?.items?.length && (
            <table className="table">
              <thead>
                <tr>
                  <th>Symbol</th>
                  <th>Side</th>
                  <th>Qty</th>
                  <th>SL / TP</th>
                </tr>
              </thead>
              <tbody>
                {orders.items.map((o) => (
                  <tr key={o.id}>
                    <td>{o.symbol}</td>
                    <td>{o.side}</td>
                    <td className="mono">{o.qty}</td>
                    <td className="mono">
                      {o.stop_loss?.toFixed?.(2) ?? "—"} / {o.take_profit?.toFixed?.(2) ?? "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
        <div className="card">
          <h2>Rejects</h2>
          {!orders?.rejects?.length && <p className="muted">No rejects logged.</p>}
          {!!orders?.rejects?.length && (
            <table className="table">
              <thead>
                <tr>
                  <th>Symbol</th>
                  <th>Reason</th>
                  <th>At</th>
                </tr>
              </thead>
              <tbody>
                {orders.rejects.map((r, i) => (
                  <tr key={`${r.at}-${i}`}>
                    <td>{r.symbol}</td>
                    <td className="mono">{r.reason}</td>
                    <td className="muted">{new Date(r.at).toLocaleString()}</td>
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
