"use client";

import { useEffect, useState } from "react";
import { API_BASE, apiGet, apiPatch } from "../../lib/api";

type Flags = {
  paper_trading: boolean;
  live_trading: boolean;
  rl_policy: string;
  tv_webhooks: boolean;
  finbert: boolean;
  execution_mode: string;
  auto_paper_trade?: boolean;
};

export default function SettingsPage() {
  const [flags, setFlags] = useState<Flags | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    try {
      setError(null);
      setFlags(await apiGet<Flags>("/api/v1/flags"));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed");
    }
  }

  useEffect(() => {
    void load();
  }, []);

  async function patch(partial: Partial<Flags>) {
    setMsg(null);
    setError(null);
    try {
      const next = await apiPatch<Flags>("/api/v1/flags", partial);
      setFlags(next);
      setMsg("Saved");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Save failed");
      await load();
    }
  }

  if (!flags && !error) {
    return <p className="muted">Loading settings…</p>;
  }

  return (
    <div>
      <section className="hero">
        <h1>Settings</h1>
        <p>
          Feature flags and execution mode. Live trading cannot be enabled casually — paper soak
          gates must pass first.
        </p>
      </section>

      <div className="banner">
        Not financial advice. Enabling LIVE without soak + risk review can lose real money. Default
        remains paper.
      </div>

      <div className="grid grid-2-eq">
        <div className="card">
          <h2>Feature flags</h2>
          {flags && (
            <>
              <Toggle
                label="Paper trading"
                hint="Allow paper execution path"
                on={flags.paper_trading}
                onChange={(on) => void patch({ paper_trading: on })}
              />
              <Toggle
                label="Auto paper trade on signals"
                hint="When chart/scan shows BUY or SELL, risk engine paper-fills"
                on={!!flags.auto_paper_trade}
                onChange={(on) => void patch({ auto_paper_trade: on })}
              />
              <Toggle
                label="Live trading flag"
                hint="Master arm for live — still needs execution_mode=LIVE"
                on={flags.live_trading}
                onChange={(on) => void patch({ live_trading: on })}
              />
              <Toggle
                label="TradingView webhooks"
                hint="HMAC-verified alerts"
                on={flags.tv_webhooks}
                onChange={(on) => void patch({ tv_webhooks: on })}
              />
              <Toggle
                label="FinBERT"
                hint="Optional async NLP (off in MVP)"
                on={flags.finbert}
                onChange={(on) => void patch({ finbert: on })}
              />
              <div className="field" style={{ marginTop: "0.75rem" }}>
                <label>RL policy</label>
                <select
                  className="select"
                  value={flags.rl_policy}
                  onChange={(e) => void patch({ rl_policy: e.target.value })}
                >
                  <option value="shadow">shadow</option>
                  <option value="off">off</option>
                  <option value="primary">primary (only after OOS win)</option>
                </select>
              </div>
            </>
          )}
          {msg && <div className="ok">{msg}</div>}
          {error && <div className="error">{error}</div>}
        </div>

        <div className="card">
          <h2>Execution mode</h2>
          {flags && (
            <>
              <p>
                Current:{" "}
                <span className={`pill ${flags.execution_mode === "LIVE" ? "pill-live" : "pill-paper"}`}>
                  {flags.execution_mode}
                </span>
              </p>
              <div className="btn-row">
                <button
                  className="btn btn-primary"
                  onClick={() => void patch({ execution_mode: "PAPER" })}
                >
                  Paper
                </button>
                <button
                  className="btn btn-danger"
                  onClick={() =>
                    void patch({ live_trading: true, execution_mode: "LIVE" }).catch(() => undefined)
                  }
                >
                  Request LIVE
                </button>
              </div>
              <p className="tiny muted">
                LIVE requires live_trading=true. Still no real broker wiring until Alpaca paper PR
                is complete — this toggle only arms the flag plane.
              </p>
            </>
          )}

          <h2 style={{ marginTop: "1.25rem" }}>Environment</h2>
          <table className="table">
            <tbody>
              <tr>
                <td className="muted">API</td>
                <td className="mono">{API_BASE}</td>
              </tr>
              <tr>
                <td className="muted">Web version</td>
                <td className="mono">0.2.0</td>
              </tr>
              <tr>
                <td className="muted">Confluence</td>
                <td className="mono">v1.3</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

function Toggle({
  label,
  hint,
  on,
  onChange,
}: {
  label: string;
  hint: string;
  on: boolean;
  onChange: (v: boolean) => void;
}) {
  return (
    <div className="toggle">
      <div>
        <div style={{ fontWeight: 600 }}>{label}</div>
        <div className="tiny muted">{hint}</div>
      </div>
      <button
        type="button"
        className={`switch ${on ? "on" : ""}`}
        aria-label={label}
        onClick={() => onChange(!on)}
      />
    </div>
  );
}
