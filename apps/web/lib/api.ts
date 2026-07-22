/**
 * API client — prefers same-origin `/backend` proxy so charts work even if
 * NEXT_PUBLIC_API_URL is wrong; falls back to direct API URL.
 */

function candidates(): string[] {
  const env = process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "");
  const list = [
    "", // same-origin rewrite: /backend/...
    env || "",
    "http://127.0.0.1:8000",
    "http://localhost:8000",
  ].filter((v, i, a) => a.indexOf(v) === i);
  return list;
}

function urlFor(base: string, path: string): string {
  if (!base) {
    // empty base => use Next rewrite proxy
    const p = path.startsWith("/") ? path : `/${path}`;
    return `/backend${p}`;
  }
  return `${base}${path.startsWith("/") ? path : `/${path}`}`;
}

async function handle<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`${res.status}: ${text.slice(0, 200)}`);
  }
  return res.json() as Promise<T>;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let lastErr: Error | null = null;
  for (const base of candidates()) {
    try {
      const res = await fetch(urlFor(base, path), {
        ...init,
        cache: "no-store",
      });
      return await handle<T>(res);
    } catch (e) {
      lastErr = e instanceof Error ? e : new Error(String(e));
    }
  }
  throw lastErr || new Error("API unreachable — start backend on port 8000");
}

export async function apiGet<T>(path: string): Promise<T> {
  return request<T>(path, { method: "GET" });
}

export async function apiPost<T>(path: string, body?: unknown): Promise<T> {
  return request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
}

export async function apiPatch<T>(path: string, body?: unknown): Promise<T> {
  return request<T>(path, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
}

export async function apiDelete<T>(path: string): Promise<T> {
  return request<T>(path, { method: "DELETE" });
}

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

export type Quote = {
  symbol: string;
  price?: number;
  change?: number;
  change_pct?: number;
  volume?: number;
  source?: string;
  exchange?: string;
  currency?: string;
  error?: string;
};

export type SearchHit = {
  symbol: string;
  name?: string;
  exchange?: string;
  type?: string;
  region?: string;
};

export type SignalItem = {
  id: string;
  symbol: string;
  side: string;
  confidence: number;
  size_fraction: number;
  regime: string;
  asof: string;
  reasons: string[];
  stop_loss?: number | null;
  take_profit?: number | null;
  entry_ref?: number | null;
};

export type Candle = {
  time: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
};

export type ScanRow = {
  symbol: string;
  side: string;
  confidence: number;
  score: number;
  price?: number;
  stop_loss?: number | null;
  take_profit?: number | null;
  regime?: string;
  votes?: number;
  vote_names?: string[];
  passes_gate?: boolean;
  reasons?: string[];
  error?: string;
  source?: string;
};
