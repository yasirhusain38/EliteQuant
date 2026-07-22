"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { EquityChart } from "../components/EquityChart";
import { SideBadge } from "../components/SideBadge";
import { StatCard } from "../components/StatCard";
import { useToast } from "../components/Toast";
import { API_BASE, apiGet, apiPost, type Quote, type SignalItem } from "../lib/api";

type Health = {
  status: string;
  paper_trading: boolean;
  live_trading: boolean;
  rl_policy: string;
  defaults_version?: string;
};

type DemoResult = {
  signal: SignalItem & { stop_loss?: number | null; take_profit?: number | null };
  risk?: { status: string; reason?: string; order?: { qty: number } };
  fill?: { id?: string; status?: string; reason?: string; qty?: number; price?: number };
  portfolio?: { equity: number; cash: number; open_positions: number };
  price: number;
  regime: string;
  votes?: number;
  vote_names?: string[];
  confluence?: { detail?: { indicator_votes?: number; indicator_vote_names?: string[] } };
};

type Activity = { id: string; ts: string; kind: string; message: string };

export default function DashboardPage() {
  const { push } = useToast();
  const [health, setHealth] = useState<Health | null>(null);
  const [equity, setEquity] = useState<{ date: string; equity: number }[]>([]);
  const [perfMode, setPerfMode] = useState("demo_sim");
  const [port, setPort] = useState<{
    equity: number;
    cash: number;
    open_positions: number;
    drawdown_pct: number;
  } | null>(null);
  const [quotes, setQuotes] = useState<Quote[]>([]);
  const [signals, setSignals] = useState<SignalItem[]>([]);
  const [activity, setActivity] = useState<Activity[]>([]);
  const [halt, setHalt] = useState<{ halted: boolean } | null>(null);
  const [demo, setDemo] = useState<DemoResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const refresh = useCallback(async () => {
    try {
      setError(null);
      const [h, curve, p, wl, sigs, k, act] = await Promise.all([
        apiGet<Health>("/health"),
        apiGet<{ points: { date: string; equity: number }[]; mode: string }>(
          "/api/v1/performance/equity-curve?days=120",
        ),
        apiGet<{
          portfolio: {
            equity: number;
            cash: number;
            open_positions: number;
            drawdown_pct: number;
          };
        }>("/api/v1/portfolio"),
        apiGet<{ items: Quote[] }>("/api/v1/watchlist"),
        apiGet<{ items: SignalItem[] }>("/api/v1/signals?limit=8"),
        apiGet<{ halted: boolean }>("/api/v1/risk/halt"),
        apiGet<{ items: Activity[] }>("/api/v1/activity?limit=12"),
      ]);
      setHealth(h);
      setEquity(curve.points);
      setPerfMode(curve.mode);
      setPort(p.portfolio);
      setQuotes(wl.items.slice(0, 6));
      setSignals(sigs.items);
      setHalt(k);
      setActivity(act.items);
    } catch (e) {
      setError(
        e instanceof Error
          ? `${e.message}. Start API at ${API_BASE}`
          : "Failed to load dashboard",
      );
    }
  }, []);

  useEffect(() => {
    void refresh();
    const t = setInterval(() => void refresh(), 12000);
    return () => clearInterval(t);
  }, [refresh]);

  async function runDemo(symbol = "AAPL") {
    setLoading(true);
    try {
      const res = await apiPost<DemoResult>("/api/v1/signals/demo", {
        symbol,
        p_win: 0.66,
        sentiment_score: 0.25,
        apply_risk: true,
      });
      setDemo(res);
      if (res.risk?.status === "approved" && res.fill && !res.fill.status) {
        push(`Paper fill ${symbol} qty ${res.risk.order?.qty?.toFixed?.(3) ?? ""}`, "ok");
      } else if (res.risk?.status === "rejected") {
        push(`Risk rejected: ${res.risk.reason}`, "err");
      } else if (res.signal.side === "HOLD") {
        push(`${symbol}: HOLD (strict confluence gate)`, "info");
      }
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Demo failed");
      push("Signal failed", "err");
    } finally {
      setLoading(false);
    }
  }

  const votes =
    demo?.votes ?? demo?.confluence?.detail?.indicator_votes ?? null;
  const voteNames =
    demo?.vote_names ?? demo?.confluence?.detail?.indicator_vote_names ?? [];

  return (
    <div>
      <section className="hero">
        <h1>Trading desk</h1>
        <p>
          Autopilot scans the world list, blends top intraday strategies, learns with online RL on a{" "}
          <strong>$1,000 paper</strong> book, and avoids repeating mistake patterns. Live remains off.
        </p>
      </section>

      <div className="banner">
        Equity chart uses paper session history after fills; otherwise a labeled simulation. Not
        financial advice. Not a real brokerage.
      </div>

      {error && (
        <div className="error" style={{ marginBottom: "1rem" }}>
          {error}
        </div>
      )}

      <div className="grid grid-4" style={{ marginBottom: "1rem" }}>
        <StatCard
          label="Paper equity"
          value={
            port
              ? `$${port.equity.toLocaleString(undefined, { maximumFractionDigits: 0 })}`
              : "—"
          }
          hint={perfMode === "paper_session" ? "Session live" : "Awaiting fills"}
        />
        <StatCard
          label="Cash"
          value={
            port ? `$${port.cash.toLocaleString(undefined, { maximumFractionDigits: 0 })}` : "—"
          }
        />
        <StatCard label="Positions" value={port ? String(port.open_positions) : "—"} />
        <StatCard
          label="Kill switch"
          value={halt?.halted ? "HALTED" : "ACTIVE"}
          tone={halt?.halted ? "down" : "up"}
          hint={health ? `RL=${health.rl_policy}` : undefined}
        />
      </div>

      <div className="grid grid-2">
        <div className="card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <h2>Equity ({perfMode})</h2>
            <Link href="/portfolio" className="muted" style={{ fontSize: "0.82rem" }}>
              Portfolio →
            </Link>
          </div>
          <EquityChart data={equity} />
        </div>

        <div className="card">
          <h2>Generate + paper trade</h2>
          <p className="muted" style={{ marginTop: 0, fontSize: "0.88rem" }}>
            Approved BUY/SELL signals auto-fill the paper book (5 bps fee).
          </p>
          <div className="btn-row">
            {["AAPL", "MSFT", "NVDA", "RELIANCE.NS"].map((s) => (
              <button
                key={s}
                className="btn btn-primary"
                disabled={loading}
                onClick={() => void runDemo(s)}
              >
                {loading ? "…" : s}
              </button>
            ))}
            <button className="btn" onClick={() => void refresh()}>
              Refresh
            </button>
          </div>
          {demo && (
            <div style={{ marginTop: "1rem" }}>
              <div style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
                <SideBadge side={demo.signal.side} />
                <strong>{demo.signal.symbol}</strong>
                <span className="muted">@ {demo.price.toFixed(2)}</span>
              </div>
              <table className="table" style={{ marginTop: "0.5rem" }}>
                <tbody>
                  <tr>
                    <td className="muted">Confidence</td>
                    <td>{(demo.signal.confidence * 100).toFixed(1)}%</td>
                  </tr>
                  <tr>
                    <td className="muted">Regime</td>
                    <td>{demo.regime}</td>
                  </tr>
                  <tr>
                    <td className="muted">Votes</td>
                    <td className="mono">
                      {votes ?? "—"} {voteNames.join(", ")}
                    </td>
                  </tr>
                  <tr>
                    <td className="muted">Risk / Fill</td>
                    <td>
                      {demo.risk?.status === "approved"
                        ? `Approved · filled qty ${demo.risk.order?.qty}`
                        : demo.risk?.status === "rejected"
                          ? `Rejected · ${demo.risk.reason}`
                          : demo.signal.side === "HOLD"
                            ? "No order (HOLD)"
                            : "—"}
                    </td>
                  </tr>
                  {demo.portfolio && (
                    <tr>
                      <td className="muted">Equity after</td>
                      <td className="mono">${demo.portfolio.equity.toFixed(2)}</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      <div className="grid grid-3" style={{ marginTop: "1rem" }}>
        <div className="card">
          <div style={{ display: "flex", justifyContent: "space-between" }}>
            <h2>Watchlist</h2>
            <Link href="/watchlist" className="muted" style={{ fontSize: "0.82rem" }}>
              Manage →
            </Link>
          </div>
          <table className="table">
            <thead>
              <tr>
                <th>Symbol</th>
                <th>Price</th>
                <th>Chg%</th>
              </tr>
            </thead>
            <tbody>
              {quotes.map((q) => (
                <tr key={q.symbol}>
                  <td>
                    <Link href={`/charts?symbol=${encodeURIComponent(q.symbol)}`}>{q.symbol}</Link>
                  </td>
                  <td className="mono">{q.price?.toFixed?.(2) ?? "—"}</td>
                  <td
                    className={
                      ((q.change_pct ?? 0) >= 0 ? "text-up" : "text-down") + " mono"
                    }
                  >
                    {q.change_pct != null ? `${q.change_pct.toFixed(2)}%` : "—"}
                  </td>
                </tr>
              ))}
              {!quotes.length && (
                <tr>
                  <td colSpan={3} className="muted">
                    No quotes
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        <div className="card">
          <div style={{ display: "flex", justifyContent: "space-between" }}>
            <h2>Signals</h2>
            <Link href="/signals" className="muted" style={{ fontSize: "0.82rem" }}>
              History →
            </Link>
          </div>
          <table className="table">
            <thead>
              <tr>
                <th>Sym</th>
                <th>Side</th>
                <th>Conf</th>
              </tr>
            </thead>
            <tbody>
              {signals.map((s) => (
                <tr key={s.id}>
                  <td>{s.symbol}</td>
                  <td>
                    <SideBadge side={s.side} />
                  </td>
                  <td>{(s.confidence * 100).toFixed(0)}%</td>
                </tr>
              ))}
              {!signals.length && (
                <tr>
                  <td colSpan={3} className="muted">
                    Generate a signal
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        <div className="card">
          <h2>Activity</h2>
          {!activity.length && <p className="muted">No activity yet</p>}
          {activity.map((a) => (
            <div key={a.id} className="activity-item">
              <span className="activity-kind">{a.kind}</span>
              <div>
                <div>{a.message}</div>
                <div className="tiny muted">{new Date(a.ts).toLocaleString()}</div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
