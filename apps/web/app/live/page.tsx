"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { SideBadge } from "../../components/SideBadge";
import { SymbolSearch } from "../../components/SymbolSearch";
import { useToast } from "../../components/Toast";
import { apiGet, apiPost, type ScanRow } from "../../lib/api";

export default function LivePage() {
  const { push } = useToast();
  const [rows, setRows] = useState<ScanRow[]>([]);
  const [buys, setBuys] = useState<ScanRow[]>([]);
  const [asof, setAsof] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [extra, setExtra] = useState<string[]>([]);
  const [auto, setAuto] = useState(true);

  const scan = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const base =
        "AAPL,MSFT,NVDA,GOOGL,AMZN,META,TSLA,SPY,RELIANCE.NS,TCS.NS,INFY.NS,HDFCBANK.NS,SAP.DE,BP.L,7203.T,0700.HK,BTC-USD";
      const custom = extra.length ? `,${extra.join(",")}` : "";
      const r = await apiGet<{
        top: ScanRow[];
        best_buys: ScanRow[];
        asof: string;
        disclaimer: string;
      }>(`/api/v1/scanner/live?top=20&symbols=${encodeURIComponent(base + custom)}`);
      setRows(r.top || []);
      setBuys(r.best_buys || []);
      setAsof(r.asof);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Scan failed — is API running?");
    } finally {
      setLoading(false);
    }
  }, [extra]);

  useEffect(() => {
    void scan();
  }, [scan]);

  useEffect(() => {
    if (!auto) return;
    const t = setInterval(() => void scan(), 90_000); // every 90s
    return () => clearInterval(t);
  }, [auto, scan]);

  async function trade(symbol: string) {
    try {
      const res = await apiPost<{
        signal: { side: string };
        risk?: { status: string; reason?: string };
        fill?: unknown;
      }>("/api/v1/signals/demo", {
        symbol,
        p_win: 0.66,
        sentiment_score: 0.2,
        apply_risk: true,
      });
      if (res.risk?.status === "approved") push(`Paper filled ${symbol}`, "ok");
      else if (res.risk?.status === "rejected") push(`Rejected: ${res.risk.reason}`, "err");
      else push(`${symbol}: ${res.signal.side}`, "info");
    } catch (e) {
      push(e instanceof Error ? e.message : "Failed", "err");
    }
  }

  return (
    <div>
      <section className="hero">
        <h1>Live opportunity scanner</h1>
        <p>
          Multi-region scan (US, India, Europe, Japan, HK, crypto). Ranks by confluence votes +
          confidence. <strong>Not financial advice</strong> — research signals only, can be wrong.
        </p>
      </section>

      <div className="banner">
        Real-time = refreshed research scan (Yahoo delayed). Not HFT. No profit guarantee. Always
        confirm on TradingView and size with risk limits.
      </div>

      <div className="card" style={{ marginBottom: "1rem" }}>
        <SymbolSearch
          onSelect={(sym) => {
            setExtra((prev) => (prev.includes(sym) ? prev : [...prev, sym]));
            push(`Added ${sym} to next scan`, "ok");
          }}
          placeholder="Add any world stock to the scan universe…"
        />
        <div className="btn-row">
          <button className="btn btn-primary" disabled={loading} onClick={() => void scan()}>
            {loading ? "Scanning…" : "Scan now"}
          </button>
          <button className="btn" onClick={() => setAuto((v) => !v)}>
            Auto-refresh: {auto ? "ON (90s)" : "OFF"}
          </button>
          {extra.length > 0 && (
            <span className="muted tiny">Custom: {extra.join(", ")}</span>
          )}
        </div>
        {asof && (
          <p className="tiny muted" style={{ marginTop: "0.5rem" }}>
            Last scan: {new Date(asof).toLocaleString()}
          </p>
        )}
        {error && <div className="error">{error}</div>}
      </div>

      <div className="grid grid-2">
        <div className="card">
          <h2>Best BUY candidates (gate passed)</h2>
          {!buys.length && (
            <p className="muted">
              No strict BUY gates right now — markets often produce HOLD under ≥3 votes + regime
              rules. That is intentional for loss minimization.
            </p>
          )}
          {!!buys.length && (
            <table className="table">
              <thead>
                <tr>
                  <th>Symbol</th>
                  <th>Score</th>
                  <th>Conf</th>
                  <th>Votes</th>
                  <th>Regime</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {buys.map((r) => (
                  <tr key={r.symbol}>
                    <td>
                      <Link href={`/charts?symbol=${encodeURIComponent(r.symbol)}`}>
                        <strong>{r.symbol}</strong>
                      </Link>
                    </td>
                    <td className="mono">{r.score}</td>
                    <td>{(r.confidence * 100).toFixed(1)}%</td>
                    <td>{r.votes}</td>
                    <td className="muted">{r.regime}</td>
                    <td>
                      <button className="btn btn-primary" style={{ padding: "0.3rem 0.55rem" }} onClick={() => void trade(r.symbol)}>
                        Paper
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <div className="card">
          <h2>Full scan ranking</h2>
          <table className="table">
            <thead>
              <tr>
                <th>Symbol</th>
                <th>Side</th>
                <th>Score</th>
                <th>Price</th>
                <th>Source</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.symbol + (r.error || "")}>
                  <td>
                    <Link href={`/charts?symbol=${encodeURIComponent(r.symbol)}`}>{r.symbol}</Link>
                  </td>
                  <td>
                    <SideBadge side={r.side || "HOLD"} />
                  </td>
                  <td className="mono">{r.score ?? 0}</td>
                  <td className="mono">{r.price?.toFixed?.(2) ?? r.error ?? "—"}</td>
                  <td className="muted tiny">{r.source || ""}</td>
                </tr>
              ))}
              {!rows.length && (
                <tr>
                  <td colSpan={5} className="muted">
                    {loading ? "Scanning markets…" : "No data"}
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
