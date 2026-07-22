"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { SymbolSearch } from "../../components/SymbolSearch";
import { apiDelete, apiGet, apiPost, type Quote } from "../../lib/api";

export default function WatchlistPage() {
  const [items, setItems] = useState<Quote[]>([]);
  const [symbol, setSymbol] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function load() {
    try {
      setError(null);
      const r = await apiGet<{ items: Quote[] }>("/api/v1/watchlist");
      setItems(r.items);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed");
    }
  }

  useEffect(() => {
    void load();
    const t = setInterval(() => void load(), 30000);
    return () => clearInterval(t);
  }, []);

  async function add() {
    if (!symbol.trim()) return;
    try {
      await apiPost("/api/v1/watchlist", { symbol: symbol.trim() });
      setSymbol("");
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Add failed");
    }
  }

  async function remove(sym: string) {
    try {
      await apiDelete(`/api/v1/watchlist/${encodeURIComponent(sym)}`);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Remove failed");
    }
  }

  return (
    <div>
      <section className="hero">
        <h1>Global watchlist</h1>
        <p>
          Track stocks worldwide (Yahoo symbols). Search by company name or ticker — US, India,
          Europe, Japan, HK, crypto, and more.
        </p>
      </section>

      <div className="card" style={{ marginBottom: "1rem" }}>
        <SymbolSearch
          onSelect={async (sym) => {
            setSymbol(sym);
            try {
              await apiPost("/api/v1/watchlist", { symbol: sym });
              await load();
            } catch (e) {
              setError(e instanceof Error ? e.message : "Add failed");
            }
          }}
        />
        <div className="form-row">
          <input
            className="input"
            placeholder="Or type Yahoo symbol e.g. 7203.T"
            value={symbol}
            onChange={(e) => setSymbol(e.target.value.toUpperCase())}
            onKeyDown={(e) => e.key === "Enter" && void add()}
          />
          <button className="btn btn-primary" onClick={() => void add()}>
            Add
          </button>
          <button className="btn" onClick={() => void load()}>
            Refresh
          </button>
        </div>
        {error && <div className="error">{error}</div>}
      </div>

      <div className="card">
        <table className="table">
          <thead>
            <tr>
              <th>Symbol</th>
              <th>Price</th>
              <th>Change</th>
              <th>Chg%</th>
              <th>Volume</th>
              <th>Source</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {items.map((q) => (
              <tr key={q.symbol}>
                <td>
                  <Link href={`/charts?symbol=${encodeURIComponent(q.symbol)}`}>
                    <strong>{q.symbol}</strong>
                  </Link>
                </td>
                <td className="mono">{q.price?.toFixed?.(2) ?? "—"}</td>
                <td className={((q.change ?? 0) >= 0 ? "text-up" : "text-down") + " mono"}>
                  {q.change?.toFixed?.(2) ?? "—"}
                </td>
                <td className={((q.change_pct ?? 0) >= 0 ? "text-up" : "text-down") + " mono"}>
                  {q.change_pct != null ? `${q.change_pct.toFixed(2)}%` : "—"}
                </td>
                <td className="mono muted">
                  {q.volume != null ? Math.round(q.volume).toLocaleString() : "—"}
                </td>
                <td className="muted">{q.source ?? q.error ?? "—"}</td>
                <td>
                  <button className="btn btn-ghost" onClick={() => void remove(q.symbol)}>
                    Remove
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
