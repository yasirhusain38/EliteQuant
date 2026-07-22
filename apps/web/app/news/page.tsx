"use client";

import { useEffect, useState } from "react";
import { apiGet } from "../../lib/api";

type NewsItem = {
  id: string;
  symbol: string;
  headline: string;
  source: string;
  sentiment: number;
  event_type: string;
  published_at: string;
};

export default function NewsPage() {
  const [items, setItems] = useState<NewsItem[]>([]);
  const [filter, setFilter] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      try {
        const q = filter ? `?symbol=${encodeURIComponent(filter)}` : "";
        const r = await apiGet<{ items: NewsItem[] }>(`/api/v1/news${q}`);
        setItems(r.items);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Failed");
      }
    })();
  }, [filter]);

  return (
    <div>
      <section className="hero">
        <h1>News & sentiment</h1>
        <p>
          Event feed fused into confluence (sentiment alignment gate). Current source is a stub —
          wire Polygon News / X / Reddit next.
        </p>
      </section>

      <div className="banner">
        Stub headlines for UI wiring. Dual timestamps (published_at / ingested_at) ready for leakage
        control. Not real-time news. Not financial advice.
      </div>

      <div className="card" style={{ marginBottom: "1rem" }}>
        <div className="form-row">
          <input
            className="input"
            placeholder="Filter symbol (optional)"
            value={filter}
            onChange={(e) => setFilter(e.target.value.toUpperCase())}
          />
          <button className="btn" onClick={() => setFilter("")}>
            Clear
          </button>
        </div>
        {error && <div className="error">{error}</div>}
      </div>

      <div className="news-grid">
        {items.map((n) => (
          <article key={n.id} className="card news-card">
            <div className="news-meta">
              <strong>{n.symbol}</strong>
              <span className="badge badge-hold">{n.event_type}</span>
              <span
                className={
                  n.sentiment >= 0.1 ? "text-up mono" : n.sentiment <= -0.1 ? "text-down mono" : "muted mono"
                }
              >
                sent {n.sentiment.toFixed(2)}
              </span>
            </div>
            <h3 className="news-headline">{n.headline}</h3>
            <div className="tiny muted">
              {n.source} · {new Date(n.published_at).toLocaleString()}
            </div>
          </article>
        ))}
      </div>
    </div>
  );
}
