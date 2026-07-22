import type { Metadata } from "next";
import "./globals.css";
import { Sidebar } from "../components/Sidebar";
import { Providers } from "../components/Providers";
import { TopStatus } from "../components/TopStatus";

export const metadata: Metadata = {
  title: "EliteQuant AI — Trading Desk",
  description:
    "AI-powered stock trading control plane. Confluence, meta-labeling, hard risk gates. Not financial advice.",
};

/** Critical CSS so the desk is never plain white text if CSS chunk fails */
const CRITICAL_CSS = `
html,body{margin:0;padding:0;min-height:100%;background:#060910!important;color:#e9eef8!important;font-family:Segoe UI,system-ui,sans-serif!important}
.app-frame{display:grid!important;grid-template-columns:240px 1fr!important;min-height:100vh!important;background:#060910}
.sidebar{background:#0a1220;border-right:1px solid #1c2940;padding:1rem;color:#e9eef8}
.content{background:#060910;min-width:0}
.topbar{display:flex;justify-content:space-between;padding:0.9rem 1.4rem;border-bottom:1px solid #1c2940;background:#0b1220;color:#e9eef8}
.main{padding:1.25rem 1.4rem;max-width:1280px;margin:0 auto;width:100%}
.card{background:#101827!important;border:1px solid #1c2940!important;border-radius:14px!important;padding:1rem!important;color:#e9eef8!important}
.btn{background:#17233a;color:#e9eef8;border:1px solid #1c2940;border-radius:10px;padding:0.55rem 0.9rem;cursor:pointer}
.btn-primary{background:linear-gradient(135deg,#2563eb,#0ea5e9)!important;border:none!important;color:#fff!important}
.muted{color:#8b9bb8!important}
@media(max-width:1100px){.app-frame{grid-template-columns:1fr!important}}
`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <head>
        <meta name="viewport" content="width=device-width, initial-scale=1" />
        <style dangerouslySetInnerHTML={{ __html: CRITICAL_CSS }} />
      </head>
      <body style={{ margin: 0, background: "#060910", color: "#e9eef8" }}>
        <Providers>
          <div className="app-frame">
            <Sidebar />
            <div className="content">
              <header className="topbar">
                <div>
                  <div className="topbar-title">EliteQuant AI</div>
                  <div className="topbar-meta">
                    v0.6 · Autopilot RL · $1k paper · Multi-strategy
                  </div>
                </div>
                <TopStatus />
              </header>
              <main className="main">{children}</main>
              <footer className="footer">
                Research &amp; education only. Not financial advice. High risk of loss. Paper
                portfolio is simulated in-process — not a brokerage. Live trading remains
                default-off until soak gates pass.
              </footer>
            </div>
          </div>
        </Providers>
      </body>
    </html>
  );
}
