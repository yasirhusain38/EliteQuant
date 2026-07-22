"use client";

import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export function EquityChart({
  data,
  height = 280,
}: {
  data: { date: string; equity: number }[];
  height?: number;
}) {
  if (!data.length) {
    return <div className="chart-empty muted">No equity data</div>;
  }
  return (
    <div style={{ width: "100%", height }}>
      <ResponsiveContainer>
        <AreaChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          <defs>
            <linearGradient id="eqFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#3d9cf0" stopOpacity={0.35} />
              <stop offset="100%" stopColor="#3d9cf0" stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid stroke="#1e2a40" strokeDasharray="3 3" />
          <XAxis
            dataKey="date"
            tick={{ fill: "#8b9bb8", fontSize: 11 }}
            minTickGap={40}
            tickFormatter={(v) => {
              const s = String(v);
              return s.length > 10 ? s.slice(5, 16) : s.slice(5);
            }}
          />
          <YAxis
            tick={{ fill: "#8b9bb8", fontSize: 11 }}
            domain={["auto", "auto"]}
            tickFormatter={(v) => `$${(Number(v) / 1000).toFixed(0)}k`}
            width={48}
          />
          <Tooltip
            contentStyle={{
              background: "#121a2b",
              border: "1px solid #1e2a40",
              borderRadius: 10,
              color: "#e8eef9",
            }}
            formatter={(v: number) => [`$${v.toLocaleString()}`, "Equity"]}
          />
          <Area
            type="monotone"
            dataKey="equity"
            stroke="#3d9cf0"
            fill="url(#eqFill)"
            strokeWidth={2}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
