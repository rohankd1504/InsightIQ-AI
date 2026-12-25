"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { BrainCircuit, Loader2, ShieldCheck, Trash2, Trophy } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useApp } from "@/components/DatasetProvider";
import { MetricCard } from "@/components/MetricCard";
import { CHART_PALETTE, CHART_TOOLTIP_STYLE, formatRunLabel } from "@/components/charts/theme";
import type { MLRun } from "@/lib/types";

export default function MLStudioPage() {
  const { activeDataset } = useApp();
  const [taskType, setTaskType] = useState<"classification" | "regression" | "clustering">("classification");
  const [targetCol, setTargetCol] = useState("");
  const [nClusters, setNClusters] = useState(3);
  const [testSize, setTestSize] = useState(0.2);
  const [training, setTraining] = useState(false);
  const [runs, setRuns] = useState<MLRun[]>([]);
  const [activeRun, setActiveRun] = useState<MLRun | null>(null);
  const [residualModel, setResidualModel] = useState<string>("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!activeDataset) return;
    const cols = activeDataset.columns_meta || [];
    const lastCol = cols[cols.length - 1];
    if (lastCol) {
      setTargetCol(lastCol.name);
      if (lastCol.inferred_type === "numeric") setTaskType("regression");
      else setTaskType("classification");
    }
    apiFetch<MLRun[]>(`/api/ml/${activeDataset.id}/runs`)
      .then((list) => {
        setRuns(list);
        setActiveRun(list[0] || null);
        setResidualModel(list[0]?.best_model_name || "");
      })
      .catch(() => {});
  }, [activeDataset]);

  if (!activeDataset) {
    return (
      <div className="rounded-2xl border border-gray-800 bg-[#111827] p-12 text-center text-gray-400">
        Please select or upload a dataset first.
      </div>
    );
  }

  async function handleTrain(e: React.FormEvent) {
    e.preventDefault();
    if (!activeDataset) return;
    setTraining(true);
    setError("");
    try {
      const run = await apiFetch<MLRun>(`/api/ml/${activeDataset.id}/train`, {
        method: "POST",
        body: JSON.stringify({
          task_type: taskType,
          target_column: taskType === "clustering" ? null : targetCol,
          test_size: testSize,
          n_clusters: nClusters,
        }),
      });
      setRuns((prev) => [run, ...prev]);
      setActiveRun(run);
      setResidualModel(run.best_model_name);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Training failed");
    } finally {
      setTraining(false);
    }
  }

  async function handleDeleteRun(run: MLRun) {
    if (!window.confirm(`Delete ML run "${formatRunLabel(run)}"?`)) return;
    setError("");
    try {
      await apiFetch(`/api/ml/runs/${run.id}`, { method: "DELETE" });
      setRuns((prev) => {
        const next = prev.filter((r) => r.id !== run.id);
        if (activeRun?.id === run.id) {
          const fallback = next[0] || null;
          setActiveRun(fallback);
          setResidualModel(fallback?.best_model_name || "");
        }
        return next;
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete ML run");
    }
  }

  const metricKeys = activeRun?.metrics_comparison[0]
    ? Object.keys(activeRun.metrics_comparison[0]).filter((k) => k !== "model")
    : [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Integrated ML Studio</h1>
        <p className="text-sm text-gray-400 mt-1">
          Train, evaluate, and compare Classification, Regression, and Clustering models on{" "}
          <span className="text-indigo-300 font-medium">{activeDataset.name}</span>.
        </p>
      </div>

      {/* Training Controls */}
      <form onSubmit={handleTrain} className="rounded-2xl border border-gray-800 bg-[#111827] p-6 space-y-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div>
            <label htmlFor="ml-task" className="block text-xs font-medium text-gray-300 mb-1.5">ML Task</label>
            <select
              id="ml-task"
              value={taskType}
              onChange={(e) => setTaskType(e.target.value as typeof taskType)}
              className="w-full rounded-lg border border-gray-700 bg-gray-900 px-3 py-2 text-sm text-white"
            >
              <option value="classification">Classification</option>
              <option value="regression">Regression</option>
              <option value="clustering">Clustering (Unsupervised)</option>
            </select>
          </div>

          {taskType !== "clustering" ? (
            <div>
              <label htmlFor="ml-target" className="block text-xs font-medium text-gray-300 mb-1.5">Target Column</label>
              <select
                id="ml-target"
                value={targetCol}
                onChange={(e) => setTargetCol(e.target.value)}
                className="w-full rounded-lg border border-gray-700 bg-gray-900 px-3 py-2 text-sm text-white"
              >
                {(activeDataset.columns_meta || []).map((c) => (
                  <option key={c.name} value={c.name}>
                    {c.name} ({c.inferred_type})
                  </option>
                ))}
              </select>
            </div>
          ) : (
            <div>
              <label htmlFor="ml-clusters" className="block text-xs font-medium text-gray-300 mb-1.5">Number of Clusters (k)</label>
              <input
                id="ml-clusters"
                type="number"
                min={2}
                max={10}
                value={nClusters}
                onChange={(e) => setNClusters(Number(e.target.value))}
                className="w-full rounded-lg border border-gray-700 bg-gray-900 px-3 py-2 text-sm text-white"
              />
            </div>
          )}

          {taskType !== "clustering" && (
            <div>
              <label htmlFor="ml-test-size" className="block text-xs font-medium text-gray-300 mb-1.5">Test Split Size</label>
              <select
                id="ml-test-size"
                value={testSize}
                onChange={(e) => setTestSize(Number(e.target.value))}
                className="w-full rounded-lg border border-gray-700 bg-gray-900 px-3 py-2 text-sm text-white"
              >
                <option value={0.15}>15% Test / 85% Train</option>
                <option value={0.2}>20% Test / 80% Train</option>
                <option value={0.25}>25% Test / 75% Train</option>
                <option value={0.3}>30% Test / 70% Train</option>
              </select>
            </div>
          )}

          <div className="flex items-end">
            <button
              type="submit"
              disabled={training}
              className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-60 transition"
            >
              {training ? <Loader2 className="h-4 w-4 animate-spin" /> : <BrainCircuit className="h-4 w-4" />}
              {training ? "Training Models..." : "Train & Compare"}
            </button>
          </div>
        </div>

        {error && <p role="alert" className="rounded-lg bg-red-500/10 border border-red-500/30 p-3 text-xs text-red-300">{error}</p>}
      </form>

      {/* Run History Selector */}
      {runs.length > 1 && (
        <div className="flex items-center gap-2 overflow-x-auto pb-1">
          <span className="text-xs text-gray-400 shrink-0">Saved Runs:</span>
          {runs.map((r) => (
            <button
              key={r.id}
              type="button"
              aria-pressed={activeRun?.id === r.id}
              onClick={() => {
                setActiveRun(r);
                setResidualModel(r.best_model_name);
              }}
              className={`shrink-0 rounded-full px-3 py-1 text-xs border transition ${
                activeRun?.id === r.id
                  ? "bg-indigo-600/20 border-indigo-500/40 text-indigo-300"
                  : "bg-gray-900 border-gray-800 text-gray-400 hover:text-white"
              }`}
            >
              {formatRunLabel(r)}
            </button>
          ))}
        </div>
      )}

      {/* Results Dashboard */}
      {activeRun && (
        <div className="space-y-6">
          {/* Best Model Summary */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="rounded-2xl border border-emerald-500/30 bg-emerald-500/5 p-4">
              <div className="flex items-center justify-between gap-2">
                <div className="text-xs font-medium text-emerald-300 flex items-center gap-1.5">
                  <Trophy className="h-3.5 w-3.5" /> Best Model
                </div>
                <button
                  type="button"
                  onClick={() => handleDeleteRun(activeRun)}
                  aria-label="Delete ML run"
                  title="Delete ML run"
                  className="rounded-lg p-1 text-gray-400 hover:bg-rose-500/15 hover:text-rose-300 transition"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
              <div className="mt-2 text-lg font-bold text-white">{activeRun.best_model_name}</div>
              <div className="text-xs text-gray-400 capitalize mt-0.5">{activeRun.task_type}</div>
            </div>
            {metricKeys.slice(0, 3).map((k) => (
              <MetricCard
                key={k}
                label={k.replace(/_/g, " ").toUpperCase()}
                value={String(activeRun.best_metrics[k] ?? "—")}
                accent="indigo"
              />
            ))}
          </div>

          {activeRun.task_type !== "clustering" && (
            <div className="flex justify-end">
              <Link
                href={`/explainability?run=${activeRun.id}`}
                className="inline-flex items-center gap-2 rounded-xl border border-cyan-500/30 bg-cyan-500/10 px-4 py-2 text-xs font-medium text-cyan-300 hover:bg-cyan-500/20 transition"
              >
                <ShieldCheck className="h-4 w-4" />
                Inspect SHAP Explainability &amp; What-If Predictor
              </Link>
            </div>
          )}

          {/* Model Comparison Table */}
          <div className="rounded-2xl border border-gray-800 bg-[#111827] overflow-hidden">
            <div className="px-5 py-4 border-b border-gray-800">
              <h2 className="text-base font-semibold text-white">Model Evaluation Comparison</h2>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-gray-900/70 text-gray-400 uppercase tracking-wider">
                  <tr>
                    <th scope="col" className="px-5 py-3">Model</th>
                    {metricKeys.map((k) => (
                      <th key={k} scope="col" className="px-4 py-3">
                        {k.replace(/_/g, " ")}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-800/70">
                  {activeRun.metrics_comparison.map((row, idx) => (
                    <tr key={String(row.model)} className={idx === 0 ? "bg-emerald-500/5" : "hover:bg-gray-900/40"}>
                      <td className="px-5 py-3 font-medium text-white flex items-center gap-2">
                        {String(row.model)}
                        {idx === 0 && (
                          <span className="rounded-full bg-emerald-500/20 px-2 py-0.5 text-[10px] text-emerald-300">
                            Best
                          </span>
                        )}
                      </td>
                      {metricKeys.map((k) => (
                        <td key={k} className="px-4 py-3 font-mono text-gray-200">
                          {row[k] !== null && row[k] !== undefined ? String(row[k]) : "—"}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Pipeline Transparency Banner (Excluded IDs, Date Features, Split, Deterministic Formula) */}
          {activeRun.meta && (
            <div className="rounded-2xl border border-indigo-500/20 bg-indigo-500/5 p-4 space-y-2 text-xs text-gray-200">
              <div className="flex flex-wrap items-center gap-x-5 gap-y-1.5">
                {activeRun.meta.train_rows !== undefined && (
                  <span>
                    Shared split: <strong className="text-white">{activeRun.meta.train_rows}</strong> train /{" "}
                    <strong className="text-white">{activeRun.meta.test_rows}</strong> test (
                    <code>random_state={activeRun.meta.random_state}</code>)
                  </span>
                )}
                {activeRun.meta.excluded_columns && activeRun.meta.excluded_columns.length > 0 && (
                  <span>
                    Excluded IDs:{" "}
                    <strong className="text-amber-300">
                      {activeRun.meta.excluded_columns.map((c) => c.column).join(", ")}
                    </strong>
                  </span>
                )}
                {activeRun.meta.date_columns_engineered && activeRun.meta.date_columns_engineered.length > 0 && (
                  <span>
                    Date features extracted from{" "}
                    <strong className="text-cyan-300">{activeRun.meta.date_columns_engineered.join(", ")}</strong>{" "}
                    (year, month, day, weekday, is_weekend)
                  </span>
                )}
              </div>
              {activeRun.meta.formula_baseline && (
                <div className="pt-2 border-t border-indigo-500/15 text-emerald-300">
                  Deterministic baseline detected:{" "}
                  <strong>{activeRun.meta.formula_baseline.formula}</strong> matches{" "}
                  <strong>
                    {activeRun.meta.formula_baseline.dataset_exact_matches}/
                    {activeRun.meta.formula_baseline.dataset_total_valid}
                  </strong>{" "}
                  rows ({activeRun.meta.formula_baseline.dataset_match_pct}%, r ={" "}
                  {activeRun.meta.formula_baseline.dataset_correlation}, dataset MAE ={" "}
                  {activeRun.meta.formula_baseline.dataset_mae}, max diff ={" "}
                  {activeRun.meta.formula_baseline.dataset_max_diff}).
                </div>
              )}
            </div>
          )}

          {/* Diagnostics Charts */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Feature Importance */}
            {activeRun.feature_importance.length > 0 && (
              <div className="min-w-0 rounded-2xl border border-gray-800 bg-[#111827] p-5">
                <h3 className="text-sm font-semibold text-white mb-4">Top Feature Importance</h3>
                <div className="h-72 min-w-0">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={activeRun.feature_importance.slice(0, 10).map((f) => ({
                        name: f.feature,
                        pct: Number((f.importance * 100).toFixed(1)),
                      }))}
                      layout="vertical"
                      margin={{ top: 5, right: 20, left: 20, bottom: 5 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                      <XAxis type="number" stroke="#9ca3af" fontSize={11} unit="%" />
                      <YAxis type="category" dataKey="name" stroke="#9ca3af" fontSize={10} width={110} />
                      <Tooltip contentStyle={CHART_TOOLTIP_STYLE} />
                      <Bar dataKey="pct" fill="#6366f1" radius={[0, 6, 6, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            )}

            {/* Confusion Matrix */}
            {activeRun.confusion_matrix && (
              <div className="min-w-0 rounded-2xl border border-gray-800 bg-[#111827] p-5">
                <h3 className="text-sm font-semibold text-white mb-4">Confusion Matrix ({activeRun.best_model_name})</h3>
                <div className="overflow-x-auto">
                  <table className="text-xs border-separate border-spacing-2 mx-auto">
                    <thead>
                      <tr>
                        <th scope="col" className="text-gray-500 font-normal">Actual \ Pred</th>
                        {activeRun.confusion_matrix.labels.map((lbl) => (
                          <th key={lbl} scope="col" className="px-3 py-1 text-gray-300 font-semibold">
                            {lbl}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {activeRun.confusion_matrix.matrix.map((row, i) => (
                        <tr key={i}>
                          <td className="pr-2 text-gray-300 font-semibold text-right">
                            {activeRun.confusion_matrix!.labels[i]}
                          </td>
                          {row.map((val, j) => (
                            <td
                              key={j}
                              className={`rounded-xl px-6 py-4 text-center font-mono text-base font-bold ${
                                i === j
                                  ? "bg-indigo-600/30 border border-indigo-500/40 text-indigo-200"
                                  : "bg-gray-900 border border-gray-800 text-gray-300"
                              }`}
                            >
                              {val}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {/* ROC Curve */}
            {activeRun.roc_curve && (
              <div className="min-w-0 rounded-2xl border border-gray-800 bg-[#111827] p-5">
                <h3 className="text-sm font-semibold text-white mb-4">ROC Curve</h3>
                <div className="h-72 min-w-0">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={activeRun.roc_curve}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                      <XAxis dataKey="fpr" stroke="#9ca3af" fontSize={11} label={{ value: "FPR", position: "insideBottom", offset: -4, fill: "#9ca3af" }} />
                      <YAxis stroke="#9ca3af" fontSize={11} />
                      <Tooltip contentStyle={CHART_TOOLTIP_STYLE} />
                      <Line type="monotone" dataKey="tpr" stroke="#22d3ee" strokeWidth={2.5} dot={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>
            )}

            {/* Regression Actual vs Predicted + Residual Plot */}
            {activeRun.residuals && (() => {
              const residMap = activeRun.meta?.residuals_by_model || {};
              const modelOptions = Object.keys(residMap);
              const selectedModel = residMap[residualModel] ? residualModel : activeRun.best_model_name;
              const points = residMap[selectedModel] || activeRun.residuals || [];
              const vals = points.flatMap((p) => [p.actual, p.predicted]);
              const minV = vals.length ? Math.floor(Math.min(...vals)) : 0;
              const maxV = vals.length ? Math.ceil(Math.max(...vals)) : 1;
              return (
                <>
                  <div className="min-w-0 rounded-2xl border border-gray-800 bg-[#111827] p-5">
                    <div className="flex items-center justify-between gap-2 mb-4">
                      <h3 className="text-sm font-semibold text-white">Actual vs Predicted ({selectedModel})</h3>
                      {modelOptions.length > 1 && (
                        <>
                          <label htmlFor="residual-model-select" className="sr-only">
                            Model for residual diagnostics
                          </label>
                          <select
                            id="residual-model-select"
                            value={selectedModel}
                            onChange={(e) => setResidualModel(e.target.value)}
                            className="rounded-lg border border-gray-700 bg-gray-900 px-2.5 py-1 text-[11px] text-white"
                          >
                            {modelOptions.map((m) => (
                              <option key={m} value={m}>
                                {m}
                              </option>
                            ))}
                          </select>
                        </>
                      )}
                    </div>
                    <div className="h-72 min-w-0">
                      <ResponsiveContainer width="100%" height="100%">
                        <ScatterChart margin={{ top: 10, right: 16, bottom: 10, left: 10 }}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                          <XAxis type="number" dataKey="actual" name="Actual" domain={[minV, maxV]} stroke="#9ca3af" fontSize={11} />
                          <YAxis type="number" dataKey="predicted" name="Predicted" domain={[minV, maxV]} stroke="#9ca3af" fontSize={11} />
                          <Tooltip contentStyle={CHART_TOOLTIP_STYLE} />
                          <Scatter name="Test Points" data={points} fill="#10b981" fillOpacity={0.8} />
                          <Scatter
                            name="Ideal (y = x)"
                            data={[{ actual: minV, predicted: minV }, { actual: maxV, predicted: maxV }]}
                            line={{ stroke: "#22d3ee", strokeWidth: 2, strokeDasharray: "6 4" }}
                            shape={() => <></>}
                          />
                        </ScatterChart>
                      </ResponsiveContainer>
                    </div>
                  </div>

                  <div className="min-w-0 rounded-2xl border border-gray-800 bg-[#111827] p-5">
                    <h3 className="text-sm font-semibold text-white mb-4">
                      Residual Plot (Actual − Predicted · {selectedModel})
                    </h3>
                    <div className="h-72 min-w-0">
                      <ResponsiveContainer width="100%" height="100%">
                        <ScatterChart margin={{ top: 10, right: 16, bottom: 10, left: 10 }}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                          <XAxis type="number" dataKey="predicted" name="Predicted" stroke="#9ca3af" fontSize={11} />
                          <YAxis type="number" dataKey="residual" name="Residual" stroke="#9ca3af" fontSize={11} />
                          <ReferenceLine y={0} stroke="#22d3ee" strokeDasharray="5 4" />
                          <Tooltip contentStyle={CHART_TOOLTIP_STYLE} />
                          <Scatter name="Residuals" data={points} fill="#f59e0b" fillOpacity={0.8} />
                        </ScatterChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                </>
              );
            })()}

            {/* Clustering PCA Scatter */}
            {activeRun.cluster_summary && (
              <>
                <div className="min-w-0 rounded-2xl border border-gray-800 bg-[#111827] p-5">
                  <h3 className="text-sm font-semibold text-white mb-1">Cluster Projection (2D PCA)</h3>
                  <p className="text-xs text-gray-400 mb-3">
                    Explained variance: {activeRun.cluster_summary.explained_variance.join("% + ")}%
                  </p>
                  <div className="h-72 min-w-0">
                    <ResponsiveContainer width="100%" height="100%">
                      <ScatterChart>
                        <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                        <XAxis dataKey="x" name="PC1" stroke="#9ca3af" fontSize={11} />
                        <YAxis dataKey="y" name="PC2" stroke="#9ca3af" fontSize={11} />
                        <Tooltip contentStyle={CHART_TOOLTIP_STYLE} />
                        <Scatter data={activeRun.cluster_summary.points}>
                          {activeRun.cluster_summary.points.map((pt, i) => (
                            <Cell key={i} fill={CHART_PALETTE[pt.cluster % CHART_PALETTE.length]} />
                          ))}
                        </Scatter>
                      </ScatterChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                <div className="min-w-0 rounded-2xl border border-gray-800 bg-[#111827] p-5 overflow-x-auto">
                  <h3 className="text-sm font-semibold text-white mb-3">Cluster Profiles (Feature Means)</h3>
                  <table className="w-full text-left text-xs">
                    <thead className="text-gray-400 border-b border-gray-800">
                      <tr>
                        <th scope="col" className="py-2 pr-3">Cluster</th>
                        <th scope="col" className="py-2 pr-3">Size</th>
                        {activeRun.feature_columns.map((fc) => (
                          <th key={fc} scope="col" className="py-2 pr-3">
                            {fc}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-800/60">
                      {activeRun.cluster_summary.clusters.map((cl) => (
                        <tr key={cl.cluster}>
                          <td className="py-2.5 pr-3 font-semibold text-white flex items-center gap-2">
                            <span
                              className="h-2.5 w-2.5 rounded-full"
                              style={{ backgroundColor: CHART_PALETTE[cl.cluster % CHART_PALETTE.length] }}
                            />
                            Cluster {cl.cluster}
                          </td>
                          <td className="py-2.5 pr-3 text-gray-300">
                            {cl.count} ({cl.pct}%)
                          </td>
                          {activeRun.feature_columns.map((fc) => (
                            <td key={fc} className="py-2.5 pr-3 font-mono text-gray-300">
                              {cl.feature_means[fc]}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
