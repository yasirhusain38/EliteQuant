"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { SideBadge } from "../../components/SideBadge";
import { useToast } from "../../components/Toast";
import { apiGet, apiPost, type ScanRow } from "../../lib/api";

type AutoLatest = {
  symbol: string;
  side: string;
  confidence: number;
  price?: number;
  buy_votes?: number;
  sell_votes?: number;
  markers_count?: number;
  updated_at?: string;
  model_version?: string;
};

type TrainStatus = {
  running?: boolean;
  enabled?: boolean;
  last_train_at?: string | null;
  samples?: number;
  accuracy?: number | null;
  model_version?: string | null;
  symbols_trained?: string[];
  cycle?: number;
  last_error?: string | null;
};

export default function SignalsPage() {
  const { push } = useToast();
  const [items, setItems] = useState<AutoLatest[]>([]);
  const [scan, setScan] = useState<ScanRow[]>([]);
  const [train, setTrain] = useState<TrainStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const refresh = useCallback(async () => {
    setError(null);
    try {
      const [latest, st, live] = await Promise.all([
        apiGet<{ items: AutoLatest[] }>("/api/v1/auto-train/latest").catch(() => ({ items: [] })),
        apiGet<TrainStatus>("/api/v1/auto-train/status").catch(() => null),
        apiGet<{ top: ScanRow[] }>("/api/v1/scanner/live?top=20").catch(() => ({ top: [] })),
      ]);
      setItems(latest.items || []);
      setTrain(st);
      setScan(live.top || []);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load auto signals");
    }
  }, []);

  useEffect(() => {
    void refresh();
    const t = setInterval(() => void refresh(), 60_000);
    return () => clearInterval(t);
  }, [refresh]);

  async function retrain() {
    setLoading(true);
    try {
      await apiPost("/api/v1/auto-train/run", {});
      push("Auto-train cycle started", "ok");
      await refresh();
    } catch (e) {
      push(e instanceof Error ? e.message : "Train failed", "err");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div>
      <section className="hero">
        <h1>Auto signals</h1>
        <p>
          No manual generate. The system continuously trains on a multi-region universe and posts
          BUY/SELL decisions. Open a symbol to see arrows on the chart. Paper trading can fill
          automatically.
        </p>
      </section>

      <div className="banner">
        Auto-training + paper path only. Accuracy is a research metric, not profit. Not financial
        advice.
      </div>

      <div className="card" style={{ marginBottom: "1rem" }}>
        <div className="btn-row" style={{ marginTop: 0 }}>
          <button className="btn btn-primary" disabled={loading} onClick={() => void retrain()}>
            {loading ? "Training…" : "Train now"}
          </button>
          <button className="btn" onClick={() => void refresh()}>
            Refresh signals
          </button>
          <Link className="btn" href="/live">
            Live scanner
          </Link>
          <Link className="btn" href="/portfolio">
            Paper portfolio
          </Link>
        </div>
        {train && (
          <table className="table" style={{ marginTop: "0.75rem" }}>
            <tbody>
              <tr>
                <td className="muted">Auto-train</td>
                <td>
                  {train.enabled ? "enabled" : "disabled"} · {train.running ? "loop on" : "loop off"}
                </td>
              </tr>
              <tr>
                <td className="muted">Last train</td>
                <td className="mono">
                  {train.last_train_at ? new Date(train.last_train_at).toLocaleString() : "—"}
                </td>
              </tr>
              <tr>
                <td className="muted">Samples / accuracy</td>
                <td className="mono">
                  {train.samples ?? 0}
                  {train.accuracy != null ? ` · ${(train.accuracy * 100).toFixed(1)}%` : ""}
                </td>
              </tr>
              <tr>
                <td className="muted">Model</td>
                <td className="mono">{train.model_version || "—"}</td>
              </tr>
              <tr>
                <td className="muted">Universe trained</td>
                <td className="tiny muted">{(train.symbols_trained || []).join(", ") || "—"}</td>
              </tr>
            </tbody>
          </table>
        )}
        {train?.last_error && <div className="error">{train.last_error}</div>}
        {error && <div className="error">{error}</div>}
      </div>

      <div className="grid grid-2">
        <div className="card">
          <h2>Trained latest (auto)</h2>
          {!items.length && (
            <p className="muted">Waiting for first train cycle — click “Train now” or wait ~minutes.</p>
          )}
          {!!items.length && (
            <table className="table">
              <thead>
                <tr>
                  <th>Symbol</th>
                  <th>Side</th>
                  <th>Conf</th>
                  <th>Price</th>
                  <th>Chart</th>
                </tr>
              </thead>
              <tbody>
                {items.map((s) => (
                  <tr key={s.symbol}>
                    <td>
                      <strong>{s.symbol}</strong>
                    </td>
                    <td>
                      <SideBadge side={s.side || "HOLD"} />
                    </td>
                    <td>{((s.confidence || 0) * 100).toFixed(0)}%</td>
                    <td className="mono">{s.price?.toFixed?.(2) ?? "—"}</td>
                    <td>
                      <Link href={`/charts?symbol=${encodeURIComponent(s.symbol)}`}>Open</Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <div className="card">
          <h2>Live scan ranking</h2>
          <table className="table">
            <thead>
              <tr>
                <th>Symbol</th>
                <th>Side</th>
                <th>Score</th>
                <th>Chart</th>
              </tr>
            </thead>
            <tbody>
              {scan.map((r) => (
                <tr key={r.symbol}>
                  <td>{r.symbol}</td>
                  <td>
                    <SideBadge side={r.side || "HOLD"} />
                  </td>
                  <td className="mono">{r.score}</td>
                  <td>
                    <Link href={`/charts?symbol=${encodeURIComponent(r.symbol)}`}>Open</Link>
                  </td>
                </tr>
              ))}
              {!scan.length && (
                <tr>
                  <td colSpan={4} className="muted">
                    No scan yet
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
