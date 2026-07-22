"use client";

import { Suspense, useCallback, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import dynamic from "next/dynamic";
import { SymbolSearch } from "../../components/SymbolSearch";
import { SideBadge } from "../../components/SideBadge";
import { useToast } from "../../components/Toast";
import { apiGet, type Candle, type Quote } from "../../lib/api";
import type { ChartMarker } from "../../components/PriceChart";

const PriceChart = dynamic(
  () => import("../../components/PriceChart").then((m) => m.PriceChart),
  { ssr: false, loading: () => <div className="muted">Loading chart…</div> },
);

const TradingViewWidget = dynamic(
  () => import("../../components/TradingViewWidget").then((m) => m.TradingViewWidget),
  { ssr: false, loading: () => <div className="muted">Loading TradingView…</div> },
);

type ChartPayload = {
  symbol: string;
  source: string;
  bars: Candle[];
  markers: ChartMarker[];
  latest: {
    side: string;
    confidence: number;
    price: number;
    buy_votes?: number;
    sell_votes?: number;
    rsi?: number;
    adx?: number;
  };
  stats?: { buy_markers: number; sell_markers: number };
  paper?: { status: string; reason?: string; qty?: number; side?: string; price?: number };
  model_version?: string;
  disclaimer?: string;
};

function ChartsInner() {
  const params = useSearchParams();
  const initial = params.get("symbol") || "AAPL";
  const { push } = useToast();
  const [symbol, setSymbol] = useState(initial);
  const [payload, setPayload] = useState<ChartPayload | null>(null);
  const [quote, setQuote] = useState<Quote | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [chartMode, setChartMode] = useState<"signals" | "tv">("signals");
  const [loading, setLoading] = useState(false);
  const [autoPaper, setAutoPaper] = useState(true);

  const load = useCallback(
    async (sym: string, doPaper: boolean) => {
      setError(null);
      setLoading(true);
      setSymbol(sym);
      try {
        const [chart, q] = await Promise.all([
          apiGet<ChartPayload>(
            `/api/v1/market/chart-signals?symbol=${encodeURIComponent(sym)}&period=1y&paper_trade=${doPaper}`,
          ),
          apiGet<Quote>(`/api/v1/market/quote?symbol=${encodeURIComponent(sym)}`).catch(() => null),
        ]);
        setPayload(chart);
        if (q) setQuote(q);
        if (chart.paper?.status === "filled") {
          push(
            `Paper ${chart.paper.side} ${chart.symbol} qty ${chart.paper.qty} @ ${chart.paper.price}`,
            "ok",
          );
        } else if (chart.paper?.status === "rejected") {
          push(`Paper rejected: ${chart.paper.reason}`, "err");
        }
      } catch (e) {
        setError(
          e instanceof Error
            ? `${e.message} — start API on port 8000`
            : "Failed to load chart signals",
        );
        setPayload(null);
      } finally {
        setLoading(false);
      }
    },
    [push],
  );

  useEffect(() => {
    void load(initial, autoPaper);
  }, [initial, load, autoPaper]);

  // Auto-refresh chart signals every 2 minutes
  useEffect(() => {
    const t = setInterval(() => void load(symbol, autoPaper), 120_000);
    return () => clearInterval(t);
  }, [symbol, autoPaper, load]);

  const latest = payload?.latest;

  return (
    <div>
      <section className="hero">
        <h1>Chart signals</h1>
        <p>
          Search any world stock — <strong>BUY / SELL arrows appear on the chart automatically</strong>.
          No manual generate. Optional <strong>paper trading</strong> fills when the latest signal
          is BUY or SELL.
        </p>
      </section>

      <div className="banner">
        Research + paper only. Auto markers from multi-indicator confluence; model confidence when
        auto-train has run. Not financial advice. Not live capital.
      </div>

      <div className="card" style={{ marginBottom: "1rem" }}>
        <SymbolSearch
          onSelect={(sym) => {
            void load(sym, autoPaper);
          }}
        />
        <div className="btn-row">
          <button
            className={`btn ${chartMode === "signals" ? "btn-primary" : ""}`}
            onClick={() => setChartMode("signals")}
          >
            Signal chart
          </button>
          <button
            className={`btn ${chartMode === "tv" ? "btn-primary" : ""}`}
            onClick={() => setChartMode("tv")}
          >
            TradingView
          </button>
          <button
            className={`btn ${autoPaper ? "btn-primary" : ""}`}
            onClick={() => setAutoPaper((v) => !v)}
          >
            Paper auto: {autoPaper ? "ON" : "OFF"}
          </button>
          <button className="btn" disabled={loading} onClick={() => void load(symbol, autoPaper)}>
            {loading ? "Updating…" : "Refresh"}
          </button>
        </div>

        {(quote || latest) && (
          <div
            style={{
              marginTop: "0.9rem",
              display: "flex",
              gap: "0.85rem",
              flexWrap: "wrap",
              alignItems: "center",
            }}
          >
            <strong style={{ fontSize: "1.2rem" }}>{symbol}</strong>
            <span className="mono">
              {(latest?.price ?? quote?.price)?.toFixed?.(2) ?? "—"}
            </span>
            {latest && (
              <>
                <SideBadge side={latest.side || "HOLD"} />
                <span>
                  conf {((latest.confidence || 0) * 100).toFixed(0)}% · votes{" "}
                  {latest.side === "SELL" ? latest.sell_votes : latest.buy_votes}
                </span>
              </>
            )}
            {payload?.stats && (
              <span className="muted tiny">
                history: {payload.stats.buy_markers} BUY / {payload.stats.sell_markers} SELL
                markers
              </span>
            )}
            {payload?.model_version && (
              <span className="muted tiny">model {payload.model_version}</span>
            )}
          </div>
        )}

        {payload?.paper && (
          <div className="tiny" style={{ marginTop: "0.55rem" }}>
            Paper: <strong>{payload.paper.status}</strong>
            {payload.paper.reason ? ` · ${payload.paper.reason}` : ""}
            {payload.paper.qty != null ? ` · qty ${payload.paper.qty}` : ""}
          </div>
        )}
        {error && <div className="error">{error}</div>}
      </div>

      <div className="card">
        <h2>
          {symbol} · {chartMode === "signals" ? "auto BUY/SELL markers" : "TradingView"}
        </h2>
        {chartMode === "signals" ? (
          <PriceChart bars={payload?.bars || []} markers={payload?.markers || []} height={480} />
        ) : (
          <TradingViewWidget symbol={symbol} height={520} />
        )}
        {chartMode === "tv" && latest && (
          <div className="card" style={{ marginTop: "0.75rem", background: "#0c1424" }}>
            <strong>Live EliteQuant signal (same kernel): </strong>
            <SideBadge side={latest.side} />{" "}
            {((latest.confidence || 0) * 100).toFixed(0)}% @ {latest.price?.toFixed?.(2)}
          </div>
        )}
      </div>
    </div>
  );
}

export default function ChartsPage() {
  return (
    <Suspense fallback={<div className="muted">Loading charts…</div>}>
      <ChartsInner />
    </Suspense>
  );
}
