"use client";

import React, { useEffect, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  Pie,
  PieChart,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Activity, Loader2, Sparkles, TrendingDown, TrendingUp } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useApp } from "@/components/DatasetProvider";
import { MetricCard } from "@/components/MetricCard";
import {
  CHART_PALETTE,
  CHART_TOOLTIP_ITEM_STYLE,
  CHART_TOOLTIP_LABEL_STYLE,
  CHART_TOOLTIP_STYLE,
} from "@/components/charts/theme";
import type { EDAResponse } from "@/lib/types";

type ChartKind = "area" | "line" | "bar" | "histogram" | "scatter" | "pie";

interface ChartResponse {
  chart_type: ChartKind;
  data: Array<Record<string, unknown>>;
  stats?: { mean?: number | null; median?: number | null; std?: number | null; min?: number | null; max?: number | null } | null;
  trend?: {
    slope?: number;
    intercept?: number;
    r?: number;
    r2?: number;
    line?: Array<{ x: number; y: number }>;
    start?: number;
    end?: number;
    pct_change?: number;
    direction?: "up" | "down" | "flat";
  } | null;
}

export default function EDAPage() {
  const { activeDataset } = useApp();
  const [eda, setEda] = useState<EDAResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  // Interactive chart builder
  const [chartType, setChartType] = useState<ChartKind>("area");
  const [xCol, setXCol] = useState("");
  const [yCol, setYCol] = useState("");
  const [agg, setAgg] = useState<"mean" | "sum" | "median" | "count">("mean");
  const [chartRes, setChartRes] = useState<ChartResponse | null>(null);

  useEffect(() => {
    if (!activeDataset) return;
    setLoading(true);
    setError("");
    apiFetch<EDAResponse>(`/api/analytics/${activeDataset.id}/eda`)
      .then((res) => {
        setEda(res);
        const nums = res.columns.filter((c) => c.inferred_type === "numeric");
        const firstNum = nums[0]?.name || res.columns[0]?.name || "";
        const secondNum = nums[1]?.name || nums[0]?.name || "";
        setXCol(firstNum);
        setYCol(secondNum);
        setChartType(nums.length >= 2 ? "area" : "histogram");
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load EDA"))
      .finally(() => setLoading(false));
  }, [activeDataset]);

  useEffect(() => {
    if (!activeDataset || !xCol) return;
    if ((chartType === "scatter" || chartType === "line" || chartType === "area") && !yCol) return;
    const params = new URLSearchParams({ chart_type: chartType, x_col: xCol, agg });
    if (yCol && chartType !== "histogram" && chartType !== "pie") params.set("y_col", yCol);
    apiFetch<ChartResponse>(`/api/analytics/${activeDataset.id}/chart?${params.toString()}`)
      .then(setChartRes)
      .catch(() => setChartRes(null));
  }, [activeDataset, chartType, xCol, yCol, agg]);

  if (!activeDataset) {
    return (
      <div className="rounded-2xl border border-gray-800 bg-[#111827] p-12 text-center text-gray-400">
        Please select or upload a dataset first.
      </div>
    );
  }

  if (loading || !eda) {
    return (
      <div role="status" className="p-16 flex items-center justify-center gap-3 text-gray-400">
        <Loader2 className="h-5 w-5 animate-spin text-indigo-400" />
        Running automated exploratory data analysis...
      </div>
    );
  }

  const ov = eda.overview;
  const chartData = chartRes?.data || [];
  const numericProfiles = eda.columns.filter((c) => c.histogram && c.histogram.length > 0).slice(0, 6);
  const categoricalProfiles = eda.columns.filter((c) => c.top_values && c.top_values.length > 0).slice(0, 4);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Automated EDA &amp; Interactive Visualizations</h1>
        <p className="text-sm text-gray-400 mt-1">
          Trend analysis, distributions, category breakdowns, and correlations for{" "}
          <span className="text-indigo-300 font-medium">{activeDataset.name}</span>.
        </p>
      </div>

      {error && <div role="alert" className="rounded-xl border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-300">{error}</div>}

      {/* KPIs */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
        <MetricCard label="Data Quality Score" value={`${ov.quality_score}/100`} accent={ov.quality_score >= 85 ? "emerald" : "amber"} />
        <MetricCard label="Rows" value={ov.row_count.toLocaleString()} accent="indigo" />
        <MetricCard label="Columns" value={ov.column_count} sublabel={`${ov.numeric_count} num · ${ov.categorical_count} cat`} accent="cyan" />
        <MetricCard label="Missing Cells" value={ov.total_missing.toLocaleString()} sublabel={`${ov.missing_pct}% of total`} accent={ov.total_missing > 0 ? "amber" : "emerald"} />
        <MetricCard label="Duplicate Rows" value={ov.duplicate_rows.toLocaleString()} accent={ov.duplicate_rows > 0 ? "rose" : "emerald"} />
      </div>

      {/* Automated Insights */}
      <div className="rounded-2xl border border-indigo-500/20 bg-gradient-to-r from-indigo-500/10 via-[#111827] to-cyan-500/10 p-5">
        <h2 className="text-sm font-semibold text-indigo-300 flex items-center gap-2 mb-3">
          <Sparkles className="h-4 w-4" /> Automated Insights
        </h2>
        <ul className="space-y-2 text-sm text-gray-200">
          {eda.insights.map((ins, i) => (
            <li key={i} className="flex items-start gap-2.5">
              <span className="mt-1.5 h-1.5 w-1.5 rounded-full bg-cyan-400 shrink-0" />
              <span>{ins}</span>
            </li>
          ))}
        </ul>
      </div>

      {/* Interactive Trend & Visualization Studio */}
      <div className="rounded-2xl border border-gray-800 bg-[#111827] p-6 space-y-5 shadow-xl shadow-black/20">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="h-9 w-9 rounded-xl bg-indigo-500/15 border border-indigo-500/25 flex items-center justify-center text-indigo-300">
              <Activity className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-white">Interactive Trend &amp; Chart Builder</h2>
              <p className="text-xs text-gray-400">
                Smoothly binned trends with moving average, OLS regression trendlines, and composition donuts.
              </p>
            </div>
          </div>

          {/* Trend / Stats Badge */}
          {chartRes?.trend && chartRes.trend.pct_change !== undefined && (
            <div
              className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium border ${
                chartRes.trend.direction === "up"
                  ? "bg-emerald-500/15 border-emerald-500/30 text-emerald-300"
                  : chartRes.trend.direction === "down"
                  ? "bg-rose-500/15 border-rose-500/30 text-rose-300"
                  : "bg-gray-800 border-gray-700 text-gray-300"
              }`}
            >
              {chartRes.trend.direction === "up" ? (
                <TrendingUp className="h-3.5 w-3.5" />
              ) : chartRes.trend.direction === "down" ? (
                <TrendingDown className="h-3.5 w-3.5" />
              ) : null}
              Trend: {chartRes.trend.pct_change > 0 ? "+" : ""}
              {chartRes.trend.pct_change}% ({chartRes.trend.start} → {chartRes.trend.end})
            </div>
          )}
          {chartRes?.trend && chartRes.trend.r2 !== undefined && (
            <div className="inline-flex items-center gap-2 rounded-full bg-cyan-500/15 border border-cyan-500/30 px-3 py-1 text-xs font-medium text-cyan-300">
              r = {chartRes.trend.r} · R² = {chartRes.trend.r2}
            </div>
          )}
          {chartRes?.stats && (
            <div className="inline-flex items-center gap-3 rounded-full bg-gray-900 border border-gray-800 px-3 py-1 text-[11px] text-gray-300">
              <span>Mean: <strong className="text-white">{chartRes.stats.mean}</strong></span>
              <span>Median: <strong className="text-cyan-300">{chartRes.stats.median}</strong></span>
              <span>Std: <strong className="text-indigo-300">{chartRes.stats.std}</strong></span>
            </div>
          )}
        </div>

        {/* Chart Type Pills + Column Controls */}
        <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
          <div
            role="group"
            aria-label="Chart type"
            className="flex flex-wrap gap-1.5 rounded-xl bg-gray-900/90 border border-gray-800 p-1"
          >
            {(
              [
                { id: "area", label: "Area Trend" },
                { id: "line", label: "Line Trend" },
                { id: "bar", label: "Bar" },
                { id: "histogram", label: "Histogram" },
                { id: "scatter", label: "Scatter + Fit" },
                { id: "pie", label: "Donut" },
              ] as Array<{ id: ChartKind; label: string }>
            ).map((t) => (
              <button
                key={t.id}
                type="button"
                aria-pressed={chartType === t.id}
                onClick={() => setChartType(t.id)}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                  chartType === t.id
                    ? "bg-indigo-600 text-white shadow-sm"
                    : "text-gray-400 hover:text-white hover:bg-gray-800/70"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap gap-2">
            <select
              aria-label="X-axis column"
              value={xCol}
              onChange={(e) => setXCol(e.target.value)}
              className="rounded-lg border border-gray-700 bg-gray-900 px-3 py-1.5 text-xs text-white focus:border-indigo-500 focus:outline-none"
            >
              {eda.columns.map((c) => (
                <option key={c.name} value={c.name}>
                  X: {c.name}
                </option>
              ))}
            </select>
            {chartType !== "histogram" && chartType !== "pie" && (
              <select
                aria-label="Y-axis column"
                value={yCol}
                onChange={(e) => setYCol(e.target.value)}
                className="rounded-lg border border-gray-700 bg-gray-900 px-3 py-1.5 text-xs text-white focus:border-indigo-500 focus:outline-none"
              >
                {chartType === "bar" && <option value="">Y: Count</option>}
                {eda.columns.map((c) => (
                  <option key={c.name} value={c.name}>
                    Y: {c.name}
                  </option>
                ))}
              </select>
            )}
            {(chartType === "area" || chartType === "line" || (chartType === "bar" && yCol)) && (
              <select
                aria-label="Aggregation function"
                value={agg}
                onChange={(e) => setAgg(e.target.value as typeof agg)}
                className="rounded-lg border border-gray-700 bg-gray-900 px-3 py-1.5 text-xs text-white focus:border-indigo-500 focus:outline-none"
              >
                <option value="mean">Mean</option>
                <option value="sum">Sum</option>
                <option value="median">Median</option>
                <option value="count">Count</option>
              </select>
            )}
          </div>
        </div>

        {/* Main Chart Canvas */}
        <div className="h-[360px] w-full min-w-0 pt-2">
          <ResponsiveContainer width="100%" height="100%">
            {chartType === "area" ? (
              <AreaChart data={chartData} margin={{ top: 10, right: 20, bottom: 28, left: 10 }}>
                <defs>
                  <linearGradient id="areaGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#6366f1" stopOpacity={0.55} />
                    <stop offset="55%" stopColor="#22d3ee" stopOpacity={0.22} />
                    <stop offset="95%" stopColor="#0f172a" stopOpacity={0.0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" vertical={false} />
                <XAxis dataKey="label" stroke="#9ca3af" fontSize={10} angle={-18} textAnchor="end" interval={0} />
                <YAxis stroke="#9ca3af" fontSize={11} />
                <Tooltip contentStyle={CHART_TOOLTIP_STYLE} />
                <Legend wrapperStyle={{ fontSize: 11, paddingTop: 14 }} />
                <Area
                  type="monotone"
                  dataKey="value"
                  name={`${agg}(${yCol})`}
                  stroke="#6366f1"
                  strokeWidth={2.5}
                  fill="url(#areaGrad)"
                  activeDot={{ r: 5, fill: "#22d3ee", stroke: "#fff", strokeWidth: 2 }}
                />
                <Line
                  type="monotone"
                  dataKey="ma"
                  name="3-pt Moving Avg"
                  stroke="#22d3ee"
                  strokeWidth={2}
                  strokeDasharray="5 4"
                  dot={false}
                />
              </AreaChart>
            ) : chartType === "line" ? (
              <ComposedChart data={chartData} margin={{ top: 10, right: 20, bottom: 28, left: 10 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" vertical={false} />
                <XAxis dataKey="label" stroke="#9ca3af" fontSize={10} angle={-18} textAnchor="end" interval={0} />
                <YAxis stroke="#9ca3af" fontSize={11} />
                <Tooltip contentStyle={CHART_TOOLTIP_STYLE} />
                <Legend wrapperStyle={{ fontSize: 11, paddingTop: 14 }} />
                <Line
                  type="monotone"
                  dataKey="value"
                  name={`${agg}(${yCol})`}
                  stroke="#22d3ee"
                  strokeWidth={2.5}
                  dot={{ r: 3.5, fill: "#22d3ee", strokeWidth: 0 }}
                  activeDot={{ r: 6, fill: "#6366f1", stroke: "#fff", strokeWidth: 2 }}
                />
                <Line
                  type="monotone"
                  dataKey="ma"
                  name="3-pt Moving Avg"
                  stroke="#a855f7"
                  strokeWidth={2}
                  strokeDasharray="6 4"
                  dot={false}
                />
              </ComposedChart>
            ) : chartType === "scatter" ? (
              <ScatterChart margin={{ top: 10, right: 20, bottom: 20, left: 10 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                <XAxis type="number" dataKey="x" name={xCol} stroke="#9ca3af" fontSize={11} />
                <YAxis type="number" dataKey="y" name={yCol} stroke="#9ca3af" fontSize={11} />
                <Tooltip cursor={{ strokeDasharray: "3 3", stroke: "#475569" }} contentStyle={CHART_TOOLTIP_STYLE} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Scatter name="Data Points" data={chartData} fill="#6366f1" fillOpacity={0.72} />
                {chartRes?.trend?.line && (
                  <Scatter
                    name={`Trendline (R²=${chartRes.trend.r2})`}
                    data={chartRes.trend.line}
                    fill="#22d3ee"
                    line={{ stroke: "#22d3ee", strokeWidth: 2.5, strokeDasharray: "6 4" }}
                    shape={() => <></>}
                  />
                )}
              </ScatterChart>
            ) : chartType === "pie" ? (
              <PieChart>
                <Tooltip
                  contentStyle={CHART_TOOLTIP_STYLE}
                  itemStyle={CHART_TOOLTIP_ITEM_STYLE}
                  labelStyle={CHART_TOOLTIP_LABEL_STYLE}
                  formatter={(value: unknown, name: unknown, props: { payload?: { pct?: number } }) => {
                    const pct = props?.payload?.pct;
                    return [pct !== undefined ? `${value} (${pct}%)` : String(value), String(name)];
                  }}
                />
                <Legend wrapperStyle={{ fontSize: 12, color: "#e2e8f0" }} />
                <Pie
                  data={chartData}
                  dataKey="value"
                  nameKey="label"
                  cx="50%"
                  cy="50%"
                  innerRadius={75}
                  outerRadius={130}
                  paddingAngle={3}
                  stroke="rgba(17,24,39,0.9)"
                  strokeWidth={2}
                >
                  {chartData.map((_, i) => (
                    <Cell key={i} fill={CHART_PALETTE[i % CHART_PALETTE.length]} />
                  ))}
                </Pie>
              </PieChart>
            ) : (
              <BarChart data={chartData} margin={{ top: 10, right: 20, bottom: 32, left: 10 }}>
                <defs>
                  <linearGradient id="barGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#818cf8" stopOpacity={1} />
                    <stop offset="100%" stopColor="#4f46e5" stopOpacity={0.65} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" vertical={false} />
                <XAxis dataKey="label" stroke="#9ca3af" fontSize={10} angle={-20} textAnchor="end" interval={0} />
                <YAxis stroke="#9ca3af" fontSize={11} />
                <Tooltip contentStyle={CHART_TOOLTIP_STYLE} cursor={{ fill: "rgba(99,102,241,0.08)" }} />
                <Bar dataKey="value" name={chartType === "histogram" ? "Count" : yCol || "Count"} fill="url(#barGrad)" radius={[8, 8, 0, 0]} />
              </BarChart>
            )}
          </ResponsiveContainer>
        </div>
      </div>

      {/* Auto-Generated Numeric Distributions Gallery */}
      {numericProfiles.length > 0 && (
        <section className="space-y-3">
          <h2 className="text-base font-semibold text-white">Numeric Distribution Profiles</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {numericProfiles.map((col, idx) => {
              const color = CHART_PALETTE[idx % CHART_PALETTE.length];
              return (
                <div key={col.name} className="min-w-0 rounded-2xl border border-gray-800 bg-[#111827] p-4 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-semibold text-white truncate">{col.name}</span>
                    <span className="text-[10px] rounded-full bg-gray-900 border border-gray-800 px-2 py-0.5 text-gray-400">
                      μ = {col.mean}
                    </span>
                  </div>
                  <div className="h-32 w-full min-w-0">
                    <ResponsiveContainer width="100%" height="100%">
                      <AreaChart data={col.histogram}>
                        <defs>
                          <linearGradient id={`mini-${idx}`} x1="0" y1="0" x2="0" y2="1">
                            <stop offset="5%" stopColor={color} stopOpacity={0.55} />
                            <stop offset="95%" stopColor={color} stopOpacity={0.0} />
                          </linearGradient>
                        </defs>
                        <Tooltip contentStyle={CHART_TOOLTIP_STYLE} labelFormatter={(l) => `Range: ${l}`} />
                        <Area type="monotone" dataKey="count" stroke={color} strokeWidth={2} fill={`url(#mini-${idx})`} />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="flex items-center justify-between text-[11px] text-gray-500 pt-1 border-t border-gray-800/70">
                    <span>Min: {col.min}</span>
                    <span>Med: {col.median}</span>
                    <span>Max: {col.max}</span>
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* Categorical Breakdown Donuts + Top Correlations Diverging Bar */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {categoricalProfiles.length > 0 && (
          <div className="min-w-0 rounded-2xl border border-gray-800 bg-[#111827] p-5 space-y-4">
            <h2 className="text-base font-semibold text-white">Category Composition</h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              {categoricalProfiles.map((col) => (
                <div key={col.name} className="min-w-0 rounded-xl border border-gray-800/80 bg-gray-900/40 p-3">
                  <div className="text-xs font-semibold text-gray-200 mb-2 truncate">{col.name}</div>
                  <div className="h-36 min-w-0">
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Tooltip contentStyle={CHART_TOOLTIP_STYLE} />
                        <Pie
                          data={col.top_values?.slice(0, 5)}
                          dataKey="count"
                          nameKey="label"
                          innerRadius={28}
                          outerRadius={52}
                          paddingAngle={2}
                          stroke="none"
                        >
                          {(col.top_values || []).slice(0, 5).map((_, i) => (
                            <Cell key={i} fill={CHART_PALETTE[i % CHART_PALETTE.length]} />
                          ))}
                        </Pie>
                      </PieChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="space-y-1 mt-1">
                    {(col.top_values || []).slice(0, 3).map((tv, i) => (
                      <div key={tv.label} className="flex items-center justify-between text-[11px]">
                        <span className="flex items-center gap-1.5 text-gray-300 truncate">
                          <span className="h-2 w-2 rounded-full shrink-0" style={{ backgroundColor: CHART_PALETTE[i % CHART_PALETTE.length] }} />
                          <span className="truncate">{tv.label}</span>
                        </span>
                        <span className="text-gray-400 font-mono">{tv.pct}%</span>
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {eda.correlation.top_pairs.length > 0 && (
          <div className="min-w-0 rounded-2xl border border-gray-800 bg-[#111827] p-5 space-y-4">
            <h2 className="text-base font-semibold text-white">Strongest Correlations (Diverging r)</h2>
            <div className="h-72 min-w-0">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={eda.correlation.top_pairs.slice(0, 8).map((p) => ({
                    pair: `${p.col_a} × ${p.col_b}`,
                    r: p.correlation,
                  }))}
                  layout="vertical"
                  margin={{ top: 5, right: 20, left: 20, bottom: 5 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" horizontal={false} />
                  <XAxis type="number" domain={[-1, 1]} stroke="#9ca3af" fontSize={10} />
                  <YAxis type="category" dataKey="pair" stroke="#cbd5e1" fontSize={10} width={145} />
                  <ReferenceLine x={0} stroke="#64748b" />
                  <Tooltip contentStyle={CHART_TOOLTIP_STYLE} />
                  <Bar dataKey="r" name="Pearson r" radius={[4, 4, 4, 4]}>
                    {eda.correlation.top_pairs.slice(0, 8).map((p, idx) => (
                      <Cell key={idx} fill={p.correlation >= 0 ? "#6366f1" : "#f43f5e"} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}
      </div>

      {/* Correlation Heatmap Matrix */}
      {eda.correlation.columns.length >= 2 && (
        <div className="rounded-2xl border border-gray-800 bg-[#111827] p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-white">Correlation Matrix (Pearson r)</h2>
            {eda.correlation.top_pairs[0] && (
              <span className="text-xs text-gray-400">
                Top pair: <strong className="text-indigo-300">{eda.correlation.top_pairs[0].col_a}</strong> vs{" "}
                <strong className="text-indigo-300">{eda.correlation.top_pairs[0].col_b}</strong> (r ={" "}
                {eda.correlation.top_pairs[0].correlation})
              </span>
            )}
          </div>
          <div className="overflow-x-auto">
            <table className="text-[11px] border-separate border-spacing-1.5">
              <thead>
                <tr>
                  <th scope="col" />
                  {eda.correlation.columns.map((c) => (
                    <th key={c} scope="col" className="px-2 py-1 text-gray-400 font-medium whitespace-nowrap">
                      {c}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {eda.correlation.columns.map((rowCol, i) => (
                  <tr key={rowCol}>
                    <td className="pr-3 py-1 text-gray-300 font-medium whitespace-nowrap text-right">{rowCol}</td>
                    {eda.correlation.matrix[i].map((val, j) => {
                      const intensity = Math.min(1, Math.abs(val));
                      const bg =
                        val >= 0
                          ? `rgba(99, 102, 241, ${0.14 + intensity * 0.78})`
                          : `rgba(244, 63, 94, ${0.14 + intensity * 0.78})`;
                      return (
                        <td
                          key={j}
                          title={`${rowCol} × ${eda.correlation.columns[j]}: r = ${val.toFixed(3)}`}
                          style={{ backgroundColor: bg }}
                          className="rounded-lg px-3.5 py-2.5 text-center font-mono text-white font-medium"
                        >
                          {val.toFixed(2)}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Column Profiles Table */}
      <div className="rounded-2xl border border-gray-800 bg-[#111827] overflow-hidden">
        <div className="px-5 py-4 border-b border-gray-800">
          <h2 className="text-base font-semibold text-white">Column Statistical Profiles</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-gray-900/70 text-gray-400 uppercase tracking-wider">
              <tr>
                <th scope="col" className="px-4 py-3">Column</th>
                <th scope="col" className="px-3 py-3">Type</th>
                <th scope="col" className="px-3 py-3">Missing</th>
                <th scope="col" className="px-3 py-3">Unique</th>
                <th scope="col" className="px-3 py-3">Mean / Top</th>
                <th scope="col" className="px-3 py-3">Median</th>
                <th scope="col" className="px-3 py-3">Min – Max</th>
                <th scope="col" className="px-3 py-3">Outliers</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-800/70">
              {eda.columns.map((c) => (
                <tr key={c.name} className="hover:bg-gray-900/40">
                  <td className="px-4 py-3 font-medium text-white">{c.name}</td>
                  <td className="px-3 py-3">
                    <span className="rounded-full bg-gray-800 px-2 py-0.5 text-[10px] text-gray-300">
                      {c.inferred_type}
                    </span>
                  </td>
                  <td className={`px-3 py-3 ${c.missing_count > 0 ? "text-amber-300" : "text-gray-400"}`}>
                    {c.missing_count} ({c.missing_pct}%)
                  </td>
                  <td className="px-3 py-3 text-gray-300">{c.unique_count}</td>
                  <td className="px-3 py-3 text-gray-300">
                    {c.mean !== undefined ? c.mean : c.top_values?.[0]?.label ?? "—"}
                  </td>
                  <td className="px-3 py-3 text-gray-300">{c.median ?? "—"}</td>
                  <td className="px-3 py-3 text-gray-400">
                    {c.min !== undefined && c.max !== undefined ? `${c.min} – ${c.max}` : "—"}
                  </td>
                  <td className="px-3 py-3 text-gray-300">{c.outlier_count ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
