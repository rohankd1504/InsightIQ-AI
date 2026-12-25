import type { CSSProperties } from "react";
import type { MLRun } from "@/lib/types";

export const CHART_PALETTE = [
  "#6366f1",
  "#22d3ee",
  "#10b981",
  "#f59e0b",
  "#f43f5e",
  "#a855f7",
  "#3b82f6",
  "#ec4899",
];

export const CHART_TOOLTIP_STYLE: CSSProperties = {
  backgroundColor: "rgba(15, 23, 42, 0.97)",
  borderColor: "rgba(99, 102, 241, 0.45)",
  borderRadius: 12,
  boxShadow: "0 12px 32px rgba(0, 0, 0, 0.55)",
  color: "#f8fafc",
  fontSize: 12,
};

export const CHART_TOOLTIP_ITEM_STYLE: CSSProperties = {
  color: "#f8fafc",
  fontWeight: 500,
};

export const CHART_TOOLTIP_LABEL_STYLE: CSSProperties = {
  color: "#a5b4fc",
  fontWeight: 600,
  marginBottom: 2,
};

function formatShortTimestamp(iso: string | undefined): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return date
    .toLocaleString("en-US", {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    })
    .replace(",", "");
}

function formatMetricBadge(run: MLRun): string {
  const m = run.best_metrics || {};
  if (run.task_type === "regression") {
    const val = Number(m.r2_score);
    return Number.isFinite(val) ? `R² ${val.toFixed(3)}` : "";
  }
  if (run.task_type === "classification") {
    if (m.f1_score !== undefined && m.f1_score !== null && Number.isFinite(Number(m.f1_score))) {
      return `F1 ${Number(m.f1_score).toFixed(3)}`;
    }
    if (m.accuracy !== undefined && m.accuracy !== null && Number.isFinite(Number(m.accuracy))) {
      return `Acc ${Number(m.accuracy).toFixed(3)}`;
    }
    return "";
  }
  const sil = Number(m.silhouette_score);
  return Number.isFinite(sil) ? `Sil ${sil.toFixed(3)}` : "";
}

export function formatRunLabel(run: MLRun): string {
  let model = run.best_model_name;
  if (run.task_type === "clustering") {
    const k = run.cluster_summary?.clusters?.length;
    if (k && !/k\s*=/i.test(model)) {
      model = `${model} (k=${k})`;
    }
  }
  const target = run.task_type === "clustering" ? "clusters" : run.target_column || "target";
  const metric = formatMetricBadge(run);
  const ts = formatShortTimestamp(run.created_at);
  return [model, target, metric, ts].filter(Boolean).join(" · ");
}
