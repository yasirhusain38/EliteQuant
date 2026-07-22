"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { apiGet } from "../lib/api";
import { useAuth } from "../lib/auth";

type Flags = { execution_mode: string; live_trading: boolean; paper_trading: boolean };
type Halt = { halted: boolean };
type Port = { portfolio: { equity: number; cash: number; open_positions: number } };

export function TopStatus() {
  const { user, logout } = useAuth();
  const [flags, setFlags] = useState<Flags | null>(null);
  const [halt, setHalt] = useState(false);
  const [equity, setEquity] = useState<number | null>(null);

  useEffect(() => {
    let alive = true;
    async function tick() {
      try {
        const [f, h, p] = await Promise.all([
          apiGet<Flags>("/api/v1/flags"),
          apiGet<Halt>("/api/v1/risk/halt"),
          apiGet<Port>("/api/v1/portfolio"),
        ]);
        if (!alive) return;
        setFlags(f);
        setHalt(h.halted);
        setEquity(p.portfolio.equity);
      } catch {
        /* API offline */
      }
    }
    void tick();
    const t = setInterval(() => void tick(), 8000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, []);

  const mode = flags?.execution_mode || "PAPER";

  return (
    <div className="top-status">
      {equity != null && (
        <span className="mono top-chip">Eq ${equity.toLocaleString(undefined, { maximumFractionDigits: 0 })}</span>
      )}
      <span className={`pill ${mode === "LIVE" ? "pill-live" : "pill-paper"}`}>{mode}</span>
      {halt && <span className="badge badge-halt">HALTED</span>}
      {user ? (
        <div className="user-chip">
          <span className="muted">{user.name}</span>
          <button className="btn btn-ghost" style={{ padding: "0.3rem 0.55rem" }} onClick={() => void logout()}>
            Logout
          </button>
        </div>
      ) : (
        <Link href="/login" className="btn btn-ghost" style={{ padding: "0.35rem 0.7rem" }}>
          Login
        </Link>
      )}
    </div>
  );
}
