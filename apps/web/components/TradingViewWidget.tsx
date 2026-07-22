"use client";

import { useEffect, useRef } from "react";

/**
 * TradingView Advanced Chart embed (official widget).
 * Symbol format: EXCHANGE:TICKER e.g. NASDAQ:AAPL, NSE:RELIANCE, BINANCE:BTCUSDT
 */
export function TradingViewWidget({
  symbol,
  height = 480,
}: {
  symbol: string;
  height?: number;
}) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!ref.current) return;
    ref.current.innerHTML = "";
    const script = document.createElement("script");
    script.src = "https://s3.tradingview.com/tv.js";
    script.async = true;
    script.onload = () => {
      // @ts-expect-error TradingView global
      if (typeof TradingView === "undefined" || !ref.current) return;
      const containerId = `tv_${symbol.replace(/[^a-zA-Z0-9]/g, "_")}_${Date.now()}`;
      const el = document.createElement("div");
      el.id = containerId;
      el.style.height = `${height}px`;
      ref.current.appendChild(el);
      // @ts-expect-error TradingView global
      new TradingView.widget({
        autosize: true,
        symbol: toTvSymbol(symbol),
        interval: "D",
        timezone: "Etc/UTC",
        theme: "dark",
        style: "1",
        locale: "en",
        enable_publishing: false,
        allow_symbol_change: true,
        calendar: false,
        support_host: "https://www.tradingview.com",
        container_id: containerId,
        hide_top_toolbar: false,
        withdateranges: true,
        details: true,
        hotlist: false,
        studies: ["STD;RSI", "STD;MACD", "STD;Average%1True%1Range"],
      });
    };
    document.body.appendChild(script);
    return () => {
      script.remove();
      if (ref.current) ref.current.innerHTML = "";
    };
  }, [symbol, height]);

  return (
    <div className="tv-wrap">
      <div ref={ref} style={{ height, minHeight: height }} />
      <p className="tiny muted" style={{ marginTop: "0.5rem" }}>
        Chart by TradingView · symbol mapped as <code className="mono">{toTvSymbol(symbol)}</code>
      </p>
    </div>
  );
}

/** Map Yahoo-style symbols to TradingView EXCHANGE:TICKER where possible. */
export function toTvSymbol(yahoo: string): string {
  const s = yahoo.trim().toUpperCase();
  if (s.includes(":")) return s;
  if (s.endsWith(".NS")) return `NSE:${s.replace(".NS", "")}`;
  if (s.endsWith(".BO")) return `BSE:${s.replace(".BO", "")}`;
  if (s.endsWith(".L")) return `LSE:${s.replace(".L", "")}`;
  if (s.endsWith(".DE")) return `XETR:${s.replace(".DE", "")}`;
  if (s.endsWith(".T")) return `TSE:${s.replace(".T", "")}`;
  if (s.endsWith(".HK")) {
    const code = s.replace(".HK", "").padStart(4, "0");
    return `HKEX:${code}`;
  }
  if (s.endsWith(".TO")) return `TSX:${s.replace(".TO", "")}`;
  if (s.endsWith(".AX")) return `ASX:${s.replace(".AX", "")}`;
  if (s.endsWith("-USD") && (s.startsWith("BTC") || s.startsWith("ETH"))) {
    return `BINANCE:${s.replace("-USD", "USDT")}`;
  }
  // US defaults
  const usMap: Record<string, string> = {
    AAPL: "NASDAQ:AAPL",
    MSFT: "NASDAQ:MSFT",
    NVDA: "NASDAQ:NVDA",
    GOOGL: "NASDAQ:GOOGL",
    AMZN: "NASDAQ:AMZN",
    META: "NASDAQ:META",
    TSLA: "NASDAQ:TSLA",
    SPY: "AMEX:SPY",
    QQQ: "NASDAQ:QQQ",
    GLD: "AMEX:GLD",
  };
  return usMap[s] || s;
}
