"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { SideBadge } from "../../components/SideBadge";
import { StatCard } from "../../components/StatCard";
import { useToast } from "../../components/Toast";
import { apiGet, apiPost } from "../../lib/api";

type ScanRow = {
  symbol: string;
  region?: string;
  side?: string;
  prob?: number;
  rank?: number;
  price?: number;
  buy_pass?: number;
  sell_pass?: number;
  all_buy?: boolean;
  all_sell?: boolean;
  failed_buy?: string[];
};

type RegionOpt = {
  id: string;
  label: string;
  desc: string;
  count: number;
  sample?: string[];
};

type Status = {
  enabled: boolean;
  running: boolean;
  mode?: string;
  require_all?: boolean;
  interval_sec?: number;
  ui_refresh_hint_ms?: number;
  regions?: string[];
  available_regions?: RegionOpt[];
  capital: number;
  cycle: number;
  universe_size?: number;
  last_cycle_at?: string | null;
  last_error?: string | null;
  message?: string;
  disclaimer?: string;
  last_pick?: {
    symbol: string;
    prob?: number;
    rank?: number;
    region?: string;
    buy_pass?: number;
    total_checks?: number;
    all_buy?: boolean;
    reasons?: string[];
    failed?: string[];
  } | null;
  rl?: {
    episodes: number;
    total_reward: number;
    win_rate_closed: number;
    n_wins: number;
    n_mistakes: number;
    strategy_weights: Record<string, number>;
  };
  open_positions?: Array<{
    symbol: string;
    entry: number;
    qty: number;
    prob: number;
    region?: string;
    checks?: string;
    opened_at: string;
  }>;
  recent_decisions?: Array<{
    id: string;
    ts: string;
    kind: string;
    symbol: string;
    meta: Record<string, unknown>;
  }>;
  last_scan?: ScanRow[];
  portfolio?: {
    equity: number;
    cash: number;
    open_positions: number;
    drawdown_pct: number;
  };
};

export default function AutopilotPage() {
  const { push } = useToast();
  const [st, setSt] = useState<Status | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [tick, setTick] = useState(0);
  const [requireAll, setRequireAll] = useState(true);
  const [selectedRegions, setSelectedRegions] = useState<string[]>([
    "India",
    "US",
    "China",
    "Japan",
    "Crypto",
    "Forex",
  ]);
  const [savingRegions, setSavingRegions] = useState(false);

  const refresh = useCallback(async () => {
    try {
      setError(null);
      const s = await apiGet<Status>("/api/v1/autopilot/status");
      setSt(s);
      if (typeof s.require_all === "boolean") setRequireAll(s.require_all);
      if (s.regions?.length) setSelectedRegions(s.regions);
      setTick((t) => t + 1);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load autopilot — is API running?");
    }
  }, []);

  // Auto-refresh status (2s keeps API healthy under load). Trade loop is separate.
  useEffect(() => {
    void refresh();
    const t = setInterval(() => void refresh(), 2000);
    return () => clearInterval(t);
  }, [refresh]);

  async function runCycle() {
    setBusy(true);
    try {
      await apiPost("/api/v1/autopilot/run", {});
      push("Cycle complete", "ok");
      await refresh();
    } catch (e) {
      push(e instanceof Error ? e.message : "Cycle failed", "err");
    } finally {
      setBusy(false);
    }
  }

  async function toggle() {
    if (!st) return;
    await apiPost("/api/v1/autopilot/enable", { enabled: !st.enabled });
    push(st.enabled ? "Paused" : "Enabled", "info");
    await refresh();
  }

  async function toggleStrict() {
    const next = !requireAll;
    await apiPost("/api/v1/autopilot/config", { require_all: next, interval_sec: 5 });
    setRequireAll(next);
    push(next ? "Strict: ALL indicators must agree" : "Relaxed majority mode", "info");
    await refresh();
  }

  async function reset1k() {
    await apiPost("/api/v1/autopilot/reset-1000", {});
    push("Paper capital = $1,000", "ok");
    await refresh();
  }

  function toggleRegion(id: string) {
    setSelectedRegions((prev) => {
      if (prev.includes(id)) {
        if (prev.length === 1) {
          push("Keep at least one region", "err");
          return prev;
        }
        return prev.filter((r) => r !== id);
      }
      return [...prev, id];
    });
  }

  async function applyRegions() {
    if (!selectedRegions.length) {
      push("Select at least one region", "err");
      return;
    }
    setSavingRegions(true);
    try {
      await apiPost("/api/v1/autopilot/config", { regions: selectedRegions });
      push(`Regions saved: ${selectedRegions.join(", ")}. Next cycle will use them.`, "ok");
      await refresh();
    } catch (e) {
      push(e instanceof Error ? e.message : "Failed to save regions", "err");
    } finally {
      setSavingRegions(false);
    }
  }

  async function selectOnly(id: string) {
    setSelectedRegions([id]);
    setSavingRegions(true);
    try {
      await apiPost("/api/v1/autopilot/config", { regions: [id] });
      push(`Only trading: ${id}`, "ok");
      await refresh();
    } catch (e) {
      push(e instanceof Error ? e.message : "Failed", "err");
    } finally {
      setSavingRegions(false);
    }
  }

  async function selectAllRegions() {
    const all = (st?.available_regions || []).map((r) => r.id);
    const ids = all.length
      ? all
      : ["India", "US", "China", "Japan", "Crypto", "Forex", "Europe"];
    setSelectedRegions(ids);
    setSavingRegions(true);
    try {
      await apiPost("/api/v1/autopilot/config", { regions: ids });
      push("All regions enabled", "ok");
      await refresh();
    } catch (e) {
      push(e instanceof Error ? e.message : "Failed", "err");
    } finally {
      setSavingRegions(false);
    }
  }

  const eq = st?.portfolio?.equity ?? 1000;
  const scan = st?.last_scan || [];
  const weights = st?.rl?.strategy_weights || {};
  const regionOpts: RegionOpt[] =
    st?.available_regions ||
    [
      { id: "India", label: "India (NSE)", desc: "NSE stocks", count: 10 },
      { id: "US", label: "United States", desc: "US equities", count: 10 },
      { id: "China", label: "China / HK", desc: "China & HK", count: 9 },
      { id: "Japan", label: "Japan", desc: "TSE", count: 7 },
      { id: "Crypto", label: "Crypto", desc: "BTC ETH…", count: 5 },
      { id: "Forex", label: "Forex", desc: "EURUSD USDINR…", count: 8 },
      { id: "Europe", label: "Europe", desc: "EU stocks", count: 5 },
    ];

  return (
    <div>
      <section className="hero">
        <h1>Autopilot · Master indicator</h1>
        <p>
          Choose <strong>where</strong> to trade (India, US, China, Japan, Forex, Crypto, Europe),
          then auto buy/sell on a <strong>$1,000 paper</strong> book when the master indicator
          aligns. UI refreshes every <strong>1 second</strong>.
        </p>
      </section>

      <div className="banner">
        {st?.disclaimer ||
          "Paper research only. All-agree filters reduce trade count but do NOT guarantee profits. Not financial advice."}
        <br />
        Live clock tick #{tick} · server cycle every ~{st?.interval_sec ?? 5}s (not true 1s market
        fills — data is delayed research feed).
      </div>

      {error && <div className="error">{error}</div>}

      <div className="card" style={{ marginBottom: "1rem" }}>
        <h2>Trade regions</h2>
        <p className="muted" style={{ marginTop: 0, fontSize: "0.88rem" }}>
          Select markets to scan and paper-trade. Click a card to toggle · use{" "}
          <strong>Only</strong> for a single market · then <strong>Apply regions</strong>.
        </p>
        <div className="region-grid">
          {regionOpts.map((r) => {
            const on = selectedRegions.includes(r.id);
            return (
              <div
                key={r.id}
                className={`region-card ${on ? "region-on" : ""}`}
                onClick={() => toggleRegion(r.id)}
                role="button"
                tabIndex={0}
                onKeyDown={(e) => e.key === "Enter" && toggleRegion(r.id)}
              >
                <div className="region-card-top">
                  <strong>{r.label}</strong>
                  <span className={`region-check ${on ? "on" : ""}`}>{on ? "ON" : "OFF"}</span>
                </div>
                <div className="tiny muted">{r.desc}</div>
                <div className="tiny muted">{r.count} symbols</div>
                <button
                  type="button"
                  className="btn btn-ghost region-only"
                  onClick={(e) => {
                    e.stopPropagation();
                    void selectOnly(r.id);
                  }}
                >
                  Only this
                </button>
              </div>
            );
          })}
        </div>
        <div className="btn-row">
          <button
            className="btn btn-primary"
            disabled={savingRegions || !selectedRegions.length}
            onClick={() => void applyRegions()}
          >
            {savingRegions ? "Applying…" : "Apply regions & scan"}
          </button>
          <button className="btn" disabled={savingRegions} onClick={() => void selectAllRegions()}>
            Select all
          </button>
          <span className="muted tiny">
            Active: <strong>{selectedRegions.join(", ") || "none"}</strong>
            {st?.universe_size != null ? ` · ${st.universe_size} symbols` : ""}
          </span>
        </div>
      </div>

      <div className="grid grid-4" style={{ marginBottom: "1rem" }}>
        <StatCard
          label="Paper equity"
          value={`$${Number(eq).toLocaleString(undefined, { maximumFractionDigits: 2 })}`}
          hint="Practice $1,000 book"
        />
        <StatCard
          label="Cash"
          value={
            st?.portfolio
              ? `$${st.portfolio.cash.toLocaleString(undefined, { maximumFractionDigits: 2 })}`
              : "—"
          }
        />
        <StatCard
          label="Open / universe"
          value={`${st?.portfolio?.open_positions ?? 0} / ${st?.universe_size ?? "—"}`}
          hint={(st?.regions || []).join(" · ")}
        />
        <StatCard
          label="RL learn"
          value={`${st?.rl?.episodes ?? 0} ep`}
          hint={`wins ${st?.rl?.n_wins ?? 0} · mistakes ${st?.rl?.n_mistakes ?? 0}`}
        />
      </div>

      <div className="card" style={{ marginBottom: "1rem" }}>
        <div className="btn-row" style={{ marginTop: 0 }}>
          <button className="btn btn-primary" disabled={busy} onClick={() => void runCycle()}>
            {busy ? "Scanning…" : "Run cycle now"}
          </button>
          <button className="btn" onClick={() => void toggle()}>
            {st?.enabled ? "Pause auto trade" : "Start auto trade"}
          </button>
          <button className={`btn ${requireAll ? "btn-primary" : ""}`} onClick={() => void toggleStrict()}>
            {requireAll ? "Mode: ALL agree" : "Mode: majority"}
          </button>
          <button className="btn" onClick={() => void reset1k()}>
            Reset $1,000
          </button>
          <Link className="btn" href="/portfolio">
            Portfolio
          </Link>
          <Link className="btn" href="/charts">
            Charts
          </Link>
        </div>
        <table className="table" style={{ marginTop: "0.75rem" }}>
          <tbody>
            <tr>
              <td className="muted">Engine</td>
              <td>
                {st?.enabled ? "AUTO ON" : "PAUSED"} · {st?.running ? "loop" : "—"} · {st?.mode} ·{" "}
                {st?.message}
              </td>
            </tr>
            <tr>
              <td className="muted">Cycle</td>
              <td className="mono">
                #{st?.cycle ?? 0}
                {st?.last_cycle_at ? ` · ${new Date(st.last_cycle_at).toLocaleString()}` : ""}
              </td>
            </tr>
            <tr>
              <td className="muted">Last pick</td>
              <td>
                {st?.last_pick ? (
                  <>
                    <Link href={`/charts?symbol=${encodeURIComponent(st.last_pick.symbol)}`}>
                      <strong>{st.last_pick.symbol}</strong>
                    </Link>{" "}
                    <span className="pill pill-paper">{st.last_pick.region}</span> · conf{" "}
                    {((st.last_pick.prob || 0) * 100).toFixed(1)}% · checks{" "}
                    {st.last_pick.buy_pass}/{st.last_pick.total_checks}
                    {st.last_pick.all_buy ? " · ALL BUY ✓" : ""}
                    <div className="tiny muted">
                      {(st.last_pick.reasons || []).slice(0, 6).join(" · ")}
                    </div>
                  </>
                ) : (
                  "No unanimous BUY — holding cash (good discipline)"
                )}
              </td>
            </tr>
          </tbody>
        </table>
        {st?.last_error && <div className="error">{st.last_error}</div>}
      </div>

      <div className="grid grid-2">
        <div className="card">
          <h2>Live ranking (1s refresh)</h2>
          <table className="table">
            <thead>
              <tr>
                <th>Symbol</th>
                <th>Region</th>
                <th>Side</th>
                <th>Buy ✓</th>
                <th>All?</th>
                <th>Prob</th>
              </tr>
            </thead>
            <tbody>
              {scan.map((r) => (
                <tr key={r.symbol}>
                  <td>
                    <Link href={`/charts?symbol=${encodeURIComponent(r.symbol)}`}>
                      <strong>{r.symbol}</strong>
                    </Link>
                  </td>
                  <td className="tiny muted">{r.region}</td>
                  <td>
                    <SideBadge side={r.side || "HOLD"} />
                  </td>
                  <td className="mono">
                    {r.buy_pass ?? "—"}/{10}
                  </td>
                  <td>{r.all_buy ? "YES" : "no"}</td>
                  <td>{((r.prob || 0) * 100).toFixed(0)}%</td>
                </tr>
              ))}
              {!scan.length && (
                <tr>
                  <td colSpan={6} className="muted">
                    Waiting for first cycle…
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        <div className="card">
          <h2>Open paper positions</h2>
          {!st?.open_positions?.length && (
            <p className="muted">
              Flat. Autopilot only buys when the master indicator is fully aligned — fewer trades,
              stricter filter.
            </p>
          )}
          {!!st?.open_positions?.length && (
            <table className="table">
              <thead>
                <tr>
                  <th>Symbol</th>
                  <th>Region</th>
                  <th>Entry</th>
                  <th>Qty</th>
                  <th>Chart</th>
                </tr>
              </thead>
              <tbody>
                {st.open_positions.map((p) => (
                  <tr key={p.symbol + p.opened_at}>
                    <td>
                      <strong>{p.symbol}</strong>
                    </td>
                    <td className="tiny muted">{p.region}</td>
                    <td className="mono">{p.entry?.toFixed?.(2)}</td>
                    <td className="mono">{p.qty}</td>
                    <td>
                      <Link href={`/charts?symbol=${encodeURIComponent(p.symbol)}`}>Open</Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          <h2 style={{ marginTop: "1.25rem" }}>Decision log</h2>
          {(st?.recent_decisions || []).slice(0, 12).map((d) => (
            <div key={d.id} className="activity-item">
              <span className="activity-kind">{d.kind}</span>
              <div>
                <strong>{d.symbol}</strong>{" "}
                <span className="tiny muted">{new Date(d.ts).toLocaleTimeString()}</span>
                <div className="tiny muted">{JSON.stringify(d.meta).slice(0, 120)}</div>
              </div>
            </div>
          ))}
          {!st?.recent_decisions?.length && <p className="muted">No buys/sells yet</p>}
        </div>
      </div>

      <div className="card" style={{ marginTop: "1rem" }}>
        <h2>Master indicator checklist (BUY needs all)</h2>
        <p className="muted" style={{ margin: 0, lineHeight: 1.6 }}>
          EMA stack bull · MACD bull · ADX strength · RSI healthy band · ATR tradable · Volume
          confirm · SuperTrend bull · Stochastic bull · Ichimoku above cloud · VWAP bull.
          <br />
          <strong>SELL</strong> uses the bear mirror of the same checklist (or stop/target).
          <br />
          RL still learns from paper PnL and dampens setups similar to past mistakes.
        </p>
        {!!Object.keys(weights).length && (
          <table className="table" style={{ marginTop: "0.75rem" }}>
            <thead>
              <tr>
                <th>Learned strategy weight</th>
                <th>Value</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(weights)
                .sort((a, b) => b[1] - a[1])
                .map(([k, v]) => (
                  <tr key={k}>
                    <td className="mono">{k}</td>
                    <td className="mono">{v.toFixed(2)}</td>
                  </tr>
                ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
