"use client";

import { useEffect, useRef } from "react";
import type { Candle } from "../lib/api";

export type ChartMarker = {
  time: string;
  position?: "belowBar" | "aboveBar" | "inBar";
  color?: string;
  shape?: string;
  text?: string;
  side?: string;
  confidence?: number;
  price?: number;
};

export function PriceChart({
  bars,
  markers = [],
  height = 360,
}: {
  bars: Candle[];
  markers?: ChartMarker[];
  height?: number;
}) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!ref.current || !bars.length) return;
    let disposed = false;
    let chart: { remove: () => void } | null = null;

    (async () => {
      const lc = await import("lightweight-charts");
      if (disposed || !ref.current) return;
      ref.current.innerHTML = "";
      const c = lc.createChart(ref.current, {
        height,
        layout: {
          background: { type: lc.ColorType.Solid, color: "transparent" },
          textColor: "#8b9bb8",
        },
        grid: {
          vertLines: { color: "#1e2a40" },
          horzLines: { color: "#1e2a40" },
        },
        rightPriceScale: { borderColor: "#1e2a40" },
        timeScale: { borderColor: "#1e2a40" },
      });
      chart = c;
      const series = c.addCandlestickSeries({
        upColor: "#22c55e",
        downColor: "#f43f5e",
        borderVisible: false,
        wickUpColor: "#22c55e",
        wickDownColor: "#f43f5e",
      });
      const data = bars.map((b) => ({
        time: b.time.slice(0, 10) as `${number}-${number}-${number}`,
        open: b.open,
        high: b.high,
        low: b.low,
        close: b.close,
      }));
      const seen = new Set<string>();
      const unique = data.filter((d) => {
        const k = String(d.time);
        if (seen.has(k)) return false;
        seen.add(k);
        return true;
      });
      series.setData(unique);

      // BUY/SELL arrows on chart
      if (markers.length) {
        const mseen = new Set<string>();
        const ms = markers
          .map((m) => {
            const day = String(m.time).slice(0, 10);
            const key = `${day}-${m.side || m.text}`;
            if (mseen.has(key)) return null;
            mseen.add(key);
            const side = m.side || (m.text?.startsWith("SELL") ? "SELL" : "BUY");
            return {
              time: day as `${number}-${number}-${number}`,
              position: (m.position || (side === "BUY" ? "belowBar" : "aboveBar")) as
                | "belowBar"
                | "aboveBar",
              color: m.color || (side === "BUY" ? "#22c55e" : "#f43f5e"),
              shape: (m.shape || (side === "BUY" ? "arrowUp" : "arrowDown")) as
                | "arrowUp"
                | "arrowDown"
                | "circle",
              text: m.text || side,
            };
          })
          .filter(Boolean) as {
          time: `${number}-${number}-${number}`;
          position: "belowBar" | "aboveBar";
          color: string;
          shape: "arrowUp" | "arrowDown" | "circle";
          text: string;
        }[];
        // only markers that land on known bar times
        const barDays = new Set(unique.map((d) => String(d.time)));
        const valid = ms.filter((m) => barDays.has(String(m.time)));
        if (valid.length) {
          series.setMarkers(valid);
        }
      }

      c.timeScale().fitContent();
    })();

    return () => {
      disposed = true;
      chart?.remove();
    };
  }, [bars, markers, height]);

  if (!bars.length) {
    return <div className="chart-empty muted">No candle data</div>;
  }
  return <div ref={ref} className="tv-chart" style={{ height }} />;
}
