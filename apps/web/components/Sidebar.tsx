"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const LINKS = [
  { href: "/", label: "Dashboard", icon: "DB" },
  { href: "/autopilot", label: "Autopilot", icon: "AI" },
  { href: "/live", label: "Live Scanner", icon: "LV" },
  { href: "/portfolio", label: "Portfolio", icon: "PF" },
  { href: "/charts", label: "Charts", icon: "CH" },
  { href: "/signals", label: "Signals", icon: "SG" },
  { href: "/watchlist", label: "Watchlist", icon: "WL" },
  { href: "/news", label: "News", icon: "NW" },
  { href: "/performance", label: "Performance", icon: "PR" },
  { href: "/backtest", label: "Backtest", icon: "BT" },
  { href: "/risk", label: "Risk", icon: "RK" },
  { href: "/settings", label: "Settings", icon: "ST" },
];

export function Sidebar() {
  const path = usePathname();
  return (
    <aside className="sidebar">
      <div className="sidebar-brand">
        <span className="logo">EQ</span>
        <div>
          <div className="title">EliteQuant</div>
          <div className="subtitle">AI Trading Desk v0.5</div>
        </div>
      </div>
      <nav className="sidebar-nav">
        {LINKS.map((l) => {
          const active = path === l.href;
          return (
            <Link key={l.href} href={l.href} className={`nav-item ${active ? "active" : ""}`}>
              <span className="nav-icon">{l.icon}</span>
              {l.label}
            </Link>
          );
        })}
      </nav>
      <div className="sidebar-foot">
        <div className="pill pill-paper">PAPER DEFAULT</div>
        <p className="tiny muted">Not financial advice · Capital at risk · Live off</p>
      </div>
    </aside>
  );
}
