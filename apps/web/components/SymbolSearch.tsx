"use client";

import { useEffect, useState } from "react";
import { apiGet, type SearchHit } from "../lib/api";

export function SymbolSearch({
  onSelect,
  placeholder = "Search any stock worldwide…",
}: {
  onSelect: (symbol: string, hit?: SearchHit) => void;
  placeholder?: string;
}) {
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (q.trim().length < 1) {
      setHits([]);
      return;
    }
    const t = setTimeout(() => {
      void (async () => {
        setLoading(true);
        setErr(null);
        try {
          const r = await apiGet<{ items: SearchHit[]; error?: string }>(
            `/api/v1/market/search?q=${encodeURIComponent(q.trim())}&limit=12`,
          );
          setHits(r.items || []);
          setOpen(true);
          if (r.error) setErr(r.error);
        } catch (e) {
          setErr(e instanceof Error ? e.message : "Search failed");
          setHits([]);
        } finally {
          setLoading(false);
        }
      })();
    }, 300);
    return () => clearTimeout(t);
  }, [q]);

  return (
    <div className="symbol-search">
      <div className="form-row" style={{ position: "relative" }}>
        <input
          className="input"
          style={{ maxWidth: "100%", flex: 1 }}
          value={q}
          onChange={(e) => setQ(e.target.value)}
          onFocus={() => hits.length && setOpen(true)}
          placeholder={placeholder}
          autoComplete="off"
        />
        <button
          className="btn btn-primary"
          type="button"
          onClick={() => {
            const sym = q.trim().toUpperCase();
            if (sym) {
              onSelect(sym);
              setOpen(false);
            }
          }}
        >
          Open
        </button>
      </div>
      {loading && <div className="tiny muted">Searching global markets…</div>}
      {err && <div className="tiny" style={{ color: "var(--warn)" }}>{err}</div>}
      {open && hits.length > 0 && (
        <ul className="search-dropdown">
          {hits.map((h) => (
            <li key={h.symbol}>
              <button
                type="button"
                className="search-hit"
                onClick={() => {
                  onSelect(h.symbol, h);
                  setQ(h.symbol);
                  setOpen(false);
                }}
              >
                <strong className="mono">{h.symbol}</strong>
                <span className="muted">{h.name}</span>
                <span className="tiny muted">
                  {h.exchange} {h.type} {h.region}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
      <p className="tiny muted" style={{ marginTop: "0.4rem" }}>
        Tip: India <code className="mono">RELIANCE.NS</code> · Japan <code className="mono">7203.T</code> ·
        HK <code className="mono">0700.HK</code> · UK <code className="mono">BP.L</code>
      </p>
    </div>
  );
}
