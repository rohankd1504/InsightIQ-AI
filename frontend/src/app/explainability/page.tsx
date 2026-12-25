"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Loader2, ShieldCheck, Sparkles } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useApp } from "@/components/DatasetProvider";
import { CHART_TOOLTIP_STYLE, formatRunLabel } from "@/components/charts/theme";
import type { MLRun, PredictExplainResponse, ShapGlobalResponse } from "@/lib/types";

export default function ExplainabilityPage() {
  const { activeDataset } = useApp();
  const [runs, setRuns] = useState<MLRun[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<string>("");
  const [shap, setShap] = useState<ShapGlobalResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  // What-if predictor
  const [formValues, setFormValues] = useState<Record<string, string>>({});
  const [predicting, setPredicting] = useState(false);
  const [prediction, setPrediction] = useState<PredictExplainResponse | null>(null);

  useEffect(() => {
    if (!activeDataset) return;
    apiFetch<MLRun[]>(`/api/ml/${activeDataset.id}/runs`)
      .then((list) => {
        const supervised = list.filter((r) => r.task_type !== "clustering");
        setRuns(supervised);
        if (supervised.length > 0) setSelectedRunId(supervised[0].id);
        else {
          setSelectedRunId("");
          setShap(null);
        }
      })
      .catch(() => {});
  }, [activeDataset]);

  useEffect(() => {
    if (!selectedRunId) return;
    setLoading(true);
    setError("");
    setPrediction(null);
    apiFetch<ShapGlobalResponse>(`/api/ml/runs/${selectedRunId}/explain`)
      .then((res) => {
        setShap(res);
        const initial: Record<string, string> = {};
        res.feature_columns.forEach((col) => {
          initial[col] = "";
        });
        setFormValues(initial);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load SHAP explanations"))
      .finally(() => setLoading(false));
  }, [selectedRunId]);

  async function handlePredict(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedRunId) return;
    setPredicting(true);
    setError("");
    try {
      const res = await apiFetch<PredictExplainResponse>(`/api/ml/runs/${selectedRunId}/predict`, {
        method: "POST",
        body: JSON.stringify({ input_data: formValues }),
      });
      setPrediction(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Prediction failed");
    } finally {
      setPredicting(false);
    }
  }

  if (!activeDataset) {
    return (
      <div className="rounded-2xl border border-gray-800 bg-[#111827] p-12 text-center text-gray-400">
        Please select or upload a dataset first.
      </div>
    );
  }

  if (runs.length === 0) {
    return (
      <div className="rounded-2xl border border-gray-800 bg-[#111827] p-12 text-center space-y-3">
        <ShieldCheck className="h-10 w-10 text-indigo-400 mx-auto" />
        <h2 className="text-lg font-semibold text-white">No trained supervised model yet</h2>
        <p className="text-sm text-gray-400 max-w-md mx-auto">
          Train a Classification or Regression model in ML Studio first to unlock global and local SHAP explanations.
        </p>
        <Link
          href="/ml-studio"
          className="inline-flex items-center rounded-xl bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500"
        >
          Go to ML Studio
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">Explainable AI (SHAP)</h1>
          <p className="text-sm text-gray-400 mt-1">
            Understand why your model makes predictions globally and for individual scenarios.
          </p>
        </div>
        <select
          aria-label="Select trained model"
          value={selectedRunId}
          onChange={(e) => setSelectedRunId(e.target.value)}
          className="rounded-lg border border-gray-700 bg-gray-900 px-3 py-2 text-xs text-white"
        >
          {runs.map((r) => (
            <option key={r.id} value={r.id}>
              {formatRunLabel(r)}
            </option>
          ))}
        </select>
      </div>

      {error && <div role="alert" className="rounded-xl border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-300">{error}</div>}

      {loading || !shap ? (
        <div role="status" className="p-16 flex items-center justify-center gap-3 text-gray-400">
          <Loader2 className="h-5 w-5 animate-spin text-indigo-400" />
          Computing SHAP values...
        </div>
      ) : (
        <>
          {/* Narrative */}
          <div className="rounded-2xl border border-cyan-500/25 bg-cyan-500/5 p-5">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-semibold text-cyan-300 flex items-center gap-1.5">
                <Sparkles className="h-4 w-4" /> Plain-English Explanation
              </span>
              <span className="text-[11px] rounded-full bg-gray-900 px-2.5 py-0.5 text-gray-400 border border-gray-800">
                Engine: {shap.method}
              </span>
            </div>
            <p className="text-sm text-gray-200 leading-relaxed">{shap.narrative}</p>
            {(shap.excluded_columns?.length || shap.date_columns?.length) ? (
              <div className="mt-3 pt-3 border-t border-cyan-500/20 flex flex-wrap gap-x-5 gap-y-1 text-[11px] text-gray-300">
                {shap.excluded_columns && shap.excluded_columns.length > 0 && (
                  <span>
                    Excluded IDs:{" "}
                    <strong className="text-amber-300">
                      {shap.excluded_columns.map((c) => c.column).join(", ")}
                    </strong>
                  </span>
                )}
                {shap.date_columns && shap.date_columns.length > 0 && (
                  <span>
                    Date features extracted from:{" "}
                    <strong className="text-cyan-300">{shap.date_columns.join(", ")}</strong> (year, month, day, weekday, is_weekend)
                  </span>
                )}
              </div>
            ) : null}
          </div>

          {/* Global SHAP Bar Chart */}
          <div className="rounded-2xl border border-gray-800 bg-[#111827] p-5">
            <h2 className="text-base font-semibold text-white mb-4">Global Feature Impact (Mean |SHAP Value|)</h2>
            <div className="h-[360px]">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={shap.global_summary.slice(0, 12)}
                  layout="vertical"
                  margin={{ top: 5, right: 30, left: 16, bottom: 5 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                  <XAxis type="number" stroke="#9ca3af" fontSize={11} unit="%" />
                  <YAxis type="category" dataKey="feature" stroke="#cbd5e1" fontSize={11} width={215} />
                  <Tooltip contentStyle={CHART_TOOLTIP_STYLE} />
                  <Bar dataKey="share_pct" name="Impact Share (%)" radius={[0, 6, 6, 0]}>
                    {shap.global_summary.slice(0, 12).map((entry, idx) => (
                      <Cell
                        key={idx}
                        fill={
                          entry.direction === "Positive"
                            ? "#10b981"
                            : entry.direction === "Negative"
                            ? "#f43f5e"
                            : "#6366f1"
                        }
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
            <p className="text-[11px] text-gray-500 mt-2">
              Green = generally increases target value/probability · Rose = generally decreases · Indigo = mixed/non-linear
            </p>
          </div>

          {/* Interactive What-If Predictor & Local SHAP */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <form onSubmit={handlePredict} className="min-w-0 rounded-2xl border border-gray-800 bg-[#111827] p-5 space-y-4">
              <div>
                <h2 className="text-base font-semibold text-white">Interactive What-If Predictor</h2>
                <p className="text-xs text-gray-400 mt-0.5">
                  Leave any field blank to use the dataset&apos;s median/mode baseline.
                </p>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 max-h-80 overflow-y-auto pr-1">
                {shap.feature_columns.map((col) => {
                  const baseVal = shap.raw_baselines?.[col];
                  const inputId = `whatif-${col}`;
                  return (
                    <div key={col} className="min-w-0">
                      <label htmlFor={inputId} className="block text-[11px] text-gray-400 mb-1 truncate">{col}</label>
                      <input
                        id={inputId}
                        type="text"
                        value={formValues[col] || ""}
                        onChange={(e) => setFormValues((prev) => ({ ...prev, [col]: e.target.value }))}
                        placeholder={baseVal !== undefined && baseVal !== "" ? `Baseline: ${baseVal}` : "Auto baseline"}
                        className="w-full rounded-lg border border-gray-700 bg-gray-900 px-2.5 py-1.5 text-xs text-white focus:border-indigo-500 focus:outline-none"
                      />
                    </div>
                  );
                })}
              </div>
              <button
                type="submit"
                disabled={predicting}
                className="w-full rounded-xl bg-indigo-600 py-2.5 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-60 flex items-center justify-center gap-2"
              >
                {predicting && <Loader2 className="h-4 w-4 animate-spin" />}
                Predict &amp; Explain Locally
              </button>
            </form>

            <div className="min-w-0 rounded-2xl border border-gray-800 bg-[#111827] p-5 space-y-4">
              <h2 className="text-base font-semibold text-white">Local Prediction Explanation</h2>
              {!prediction ? (
                <div className="h-64 flex items-center justify-center text-sm text-gray-500 text-center px-4">
                  Submit a scenario on the left to see the model&apos;s prediction and local SHAP feature contributions.
                </div>
              ) : (
                <div className="space-y-4">
                  <div className="rounded-xl border border-indigo-500/30 bg-indigo-500/10 p-4 flex items-center justify-between gap-4">
                    <div className="shrink-0">
                      <div className="text-xs text-indigo-300 flex items-center gap-2">
                        <span>Predicted {shap.target_column}</span>
                        {prediction.confidence_level && (
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-medium border ${
                              prediction.confidence_level === "High"
                                ? "bg-emerald-500/15 border-emerald-500/30 text-emerald-300"
                                : prediction.confidence_level === "Moderate"
                                ? "bg-amber-500/15 border-amber-500/30 text-amber-300"
                                : "bg-rose-500/15 border-rose-500/30 text-rose-300"
                            }`}
                          >
                            {prediction.confidence_level} confidence
                          </span>
                        )}
                      </div>
                      <div className="text-2xl font-bold text-white mt-0.5">{String(prediction.prediction)}</div>
                    </div>
                    {prediction.probabilities && (() => {
                      const entries = Object.entries(prediction.probabilities).sort((a, b) => b[1] - a[1]);
                      const top = entries.slice(0, 5);
                      const remaining = entries.length - top.length;
                      return (
                        <div className="text-right text-xs space-y-0.5 max-w-[220px]">
                          {top.map(([k, v]) => (
                            <div key={k} className="text-gray-300 truncate">
                              {k}: <strong className="text-white">{(v * 100).toFixed(1)}%</strong>
                            </div>
                          ))}
                          {remaining > 0 && (
                            <div className="text-[10px] text-gray-400">+{remaining} more classes</div>
                          )}
                        </div>
                      );
                    })()}
                  </div>

                  {prediction.explanation_text && (
                    <div className="rounded-xl border border-cyan-500/20 bg-cyan-500/5 px-3.5 py-2.5 text-xs text-gray-200 leading-relaxed">
                      <span className="font-semibold text-cyan-300">Why this prediction? </span>
                      {prediction.explanation_text}
                    </div>
                  )}

                  {prediction.input_used && Object.keys(prediction.input_used).length > 0 && (
                    <div className="space-y-1.5">
                      <div className="text-[10px] uppercase tracking-wider text-gray-500 font-semibold">
                        Input Scenario Evaluated
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {Object.entries(prediction.input_used).map(([k, v]) => (
                          <span
                            key={k}
                            className="rounded-md border border-gray-800 bg-gray-900/80 px-2 py-0.5 text-[11px] text-gray-300"
                          >
                            <span className="text-gray-500">{k}:</span>{" "}
                            <strong className="text-white font-medium">{String(v)}</strong>
                          </span>
                        ))}
                      </div>
                    </div>
                  )}

                  <div className="h-[300px]">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart
                        data={prediction.contributions.slice(0, 8)}
                        layout="vertical"
                        margin={{ top: 5, right: 20, left: 16, bottom: 5 }}
                      >
                        <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                        <XAxis type="number" stroke="#9ca3af" fontSize={10} />
                        <YAxis type="category" dataKey="feature" stroke="#cbd5e1" fontSize={11} width={205} />
                        <ReferenceLine x={0} stroke="#6b7280" />
                        <Tooltip contentStyle={CHART_TOOLTIP_STYLE} />
                        <Bar dataKey="shap_value" name="SHAP Contribution">
                          {prediction.contributions.slice(0, 8).map((c, idx) => (
                            <Cell key={idx} fill={c.shap_value >= 0 ? "#10b981" : "#f43f5e"} />
                          ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Side-by-Side Model Predictions Comparison on Identical Input */}
          {prediction && prediction.model_predictions && prediction.model_predictions.length > 0 && (
            <div className="rounded-2xl border border-gray-800 bg-[#111827] overflow-hidden">
              <div className="px-5 py-4 border-b border-gray-800 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold text-white">
                    All-Model Prediction Comparison (Identical Input &amp; Test Metrics)
                  </h2>
                  <p className="text-xs text-gray-400 mt-0.5">
                    Every model used the exact same input values, train/test split, and fitted preprocessing pipeline.
                  </p>
                </div>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-gray-900/70 text-gray-400 uppercase tracking-wider">
                    <tr>
                      <th className="px-5 py-3">Model / Baseline</th>
                      <th className="px-4 py-3">Predicted {shap.target_column}</th>
                      {shap.task_type === "regression" ? (
                        <>
                          <th className="px-4 py-3">Test R²</th>
                          <th className="px-4 py-3">Test MAE</th>
                          <th className="px-4 py-3">Test RMSE</th>
                        </>
                      ) : (
                        <>
                          <th className="px-4 py-3">Test Accuracy</th>
                          <th className="px-4 py-3">Test F1</th>
                          <th className="px-4 py-3">ROC AUC</th>
                        </>
                      )}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-800/70">
                    {prediction.baseline_prediction && (
                      <tr className="bg-cyan-500/5">
                        <td className="px-5 py-3 font-semibold text-cyan-300">
                          {prediction.baseline_prediction.model}
                          <span className="ml-2 rounded-full bg-cyan-500/20 px-2 py-0.5 text-[10px] text-cyan-200">
                            Baseline Formula
                          </span>
                        </td>
                        <td className="px-4 py-3 font-mono text-sm font-bold text-cyan-200">
                          {prediction.baseline_prediction.prediction.toLocaleString()}
                        </td>
                        <td className="px-4 py-3 font-mono text-gray-200">
                          {String(prediction.baseline_prediction.metrics.r2_score ?? "—")}
                        </td>
                        <td className="px-4 py-3 font-mono text-gray-200">
                          {String(prediction.baseline_prediction.metrics.mae ?? "—")}
                        </td>
                        <td className="px-4 py-3 font-mono text-gray-200">
                          {String(prediction.baseline_prediction.metrics.rmse ?? "—")}
                        </td>
                      </tr>
                    )}
                    {prediction.model_predictions.map((mp) => (
                      <tr key={mp.model} className={mp.is_best ? "bg-emerald-500/5" : "hover:bg-gray-900/40"}>
                        <td className="px-5 py-3 font-medium text-white">
                          {mp.model}
                          {mp.is_best && (
                            <span className="ml-2 rounded-full bg-emerald-500/20 px-2 py-0.5 text-[10px] text-emerald-300">
                              Best ML
                            </span>
                          )}
                        </td>
                        <td className="px-4 py-3 font-mono text-sm font-bold text-white">
                          {typeof mp.prediction === "number" ? mp.prediction.toLocaleString() : mp.prediction}
                        </td>
                        {shap.task_type === "regression" ? (
                          <>
                            <td className="px-4 py-3 font-mono text-gray-200">{String(mp.metrics.r2_score ?? "—")}</td>
                            <td className="px-4 py-3 font-mono text-gray-200">{String(mp.metrics.mae ?? "—")}</td>
                            <td className="px-4 py-3 font-mono text-gray-200">{String(mp.metrics.rmse ?? "—")}</td>
                          </>
                        ) : (
                          <>
                            <td className="px-4 py-3 font-mono text-gray-200">{String(mp.metrics.accuracy ?? "—")}</td>
                            <td className="px-4 py-3 font-mono text-gray-200">{String(mp.metrics.f1_score ?? "—")}</td>
                            <td className="px-4 py-3 font-mono text-gray-200">{String(mp.metrics.roc_auc ?? "—")}</td>
                          </>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
