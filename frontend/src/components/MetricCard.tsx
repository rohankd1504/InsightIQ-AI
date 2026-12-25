import React from "react";

interface MetricCardProps {
  label: string;
  value: string | number;
  sublabel?: string;
  accent?: "indigo" | "emerald" | "amber" | "cyan" | "rose";
}

const ACCENT_MAP: Record<string, string> = {
  indigo: "text-indigo-300 bg-indigo-500/10 border-indigo-500/20",
  emerald: "text-emerald-300 bg-emerald-500/10 border-emerald-500/20",
  amber: "text-amber-300 bg-amber-500/10 border-amber-500/20",
  cyan: "text-cyan-300 bg-cyan-500/10 border-cyan-500/20",
  rose: "text-rose-300 bg-rose-500/10 border-rose-500/20",
};

export function MetricCard({ label, value, sublabel, accent = "indigo" }: MetricCardProps) {
  return (
    <div className="rounded-2xl border border-gray-800 bg-[#111827] p-4 flex flex-col justify-between">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-gray-400">{label}</span>
        <span className={`h-2 w-2 rounded-full border ${ACCENT_MAP[accent]}`} />
      </div>
      <div className="mt-2 text-2xl font-bold tracking-tight text-white">{value}</div>
      {sublabel && <div className="mt-1 text-xs text-gray-500">{sublabel}</div>}
    </div>
  );
}
