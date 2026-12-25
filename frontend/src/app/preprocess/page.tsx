"use client";

import React, { useState } from "react";
import { AlertTriangle, CheckCircle2, Loader2, Wand2 } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useApp } from "@/components/DatasetProvider";

interface PreprocessResult {
  run_id: string;
  output_dataset_id: string;
  output_dataset_name: string;
  summary: {
    before: { rows: number; columns: number; missing_cells: number; duplicate_rows: number };
    after: { rows: number; columns: number; missing_cells: number; duplicate_rows: number };
    actions: string[];
    leakage_warning?: string | null;
  };
}

export default function PreprocessPage() {
  const { activeDataset, refreshDatasets } = useApp();
  const [dropDuplicates, setDropDuplicates] = useState(true);
  const [numStrategy, setNumStrategy] = useState("median");
  const [catStrategy, setCatStrategy] = useState("mode");
  const [outliers, setOutliers] = useState("clip_iqr");
  const [encode, setEncode] = useState("none");
  const [scale, setScale] = useState("none");
  const [saveAsNew, setSaveAsNew] = useState(true);
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<PreprocessResult | null>(null);
  const [error, setError] = useState("");

  if (!activeDataset) {
    return (
      <div className="rounded-2xl border border-gray-800 bg-[#111827] p-12 text-center text-gray-400">
        Please select or upload a dataset first.
      </div>
    );
  }

  async function handleRun(e: React.FormEvent) {
    e.preventDefault();
    if (!activeDataset) return;
    setRunning(true);
    setError("");
    setResult(null);
    try {
      const res = await apiFetch<PreprocessResult>(`/api/preprocess/${activeDataset.id}`, {
        method: "POST",
        body: JSON.stringify({
          drop_duplicates: dropDuplicates,
          missing_numeric_strategy: numStrategy,
          missing_categorical_strategy: catStrategy,
          handle_outliers: outliers,
          encode_categoricals: encode,
          scale_numerics: scale,
          save_as_new: saveAsNew,
        }),
      });
      setResult(res);
      await refreshDatasets(res.output_dataset_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Preprocessing failed");
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Automated Data Preprocessing Studio</h1>
        <p className="text-sm text-gray-400 mt-1">
          Clean, impute, handle outliers, encode, and scale{" "}
          <span className="text-indigo-300 font-medium">{activeDataset.name}</span> with full before/after tracking.
        </p>
      </div>

      <div className="rounded-2xl border border-amber-500/30 bg-amber-500/10 p-4 flex items-start gap-3">
        <AlertTriangle className="h-5 w-5 text-amber-300 shrink-0 mt-0.5" />
        <div className="text-xs text-amber-100 leading-relaxed">
          <span className="font-semibold text-amber-300">Data Leakage Tip:</span> Global imputation, outlier clipping,
          encoding, and scaling in <code className="text-amber-200">/preprocess</code> operate on the full dataset. For
          unbiased ML evaluation, leave encoding and scaling as <code className="text-amber-200">&quot;none&quot;</code>{" "}
          here and let <strong>ML Studio</strong> fit them strictly on the training split.
        </div>
      </div>

      <form onSubmit={handleRun} className="rounded-2xl border border-gray-800 bg-[#111827] p-6 space-y-5">
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          <div>
            <label htmlFor="preprocess-num-strategy" className="block text-xs font-medium text-gray-300 mb-1.5">
              Numeric Missing Values
            </label>
            <select
              id="preprocess-num-strategy"
              value={numStrategy}
              onChange={(e) => setNumStrategy(e.target.value)}
              className="w-full rounded-lg border border-gray-700 bg-gray-900 px-3 py-2 text-sm text-white"
            >
              <option value="median">Impute with Median (Recommended)</option>
              <option value="mean">Impute with Mean</option>
              <option value="zero">Fill with 0</option>
              <option value="drop_rows">Drop rows</option>
            </select>
          </div>

          <div>
            <label htmlFor="preprocess-cat-strategy" className="block text-xs font-medium text-gray-300 mb-1.5">
              Categorical Missing Values
            </label>
            <select
              id="preprocess-cat-strategy"
              value={catStrategy}
              onChange={(e) => setCatStrategy(e.target.value)}
              className="w-full rounded-lg border border-gray-700 bg-gray-900 px-3 py-2 text-sm text-white"
            >
              <option value="mode">Impute with Mode (Most Frequent)</option>
              <option value="unknown">Fill with &quot;Unknown&quot;</option>
              <option value="drop_rows">Drop rows</option>
            </select>
          </div>

          <div>
            <label htmlFor="preprocess-outliers" className="block text-xs font-medium text-gray-300 mb-1.5">
              Outlier Treatment (1.5×IQR)
            </label>
            <select
              id="preprocess-outliers"
              value={outliers}
              onChange={(e) => setOutliers(e.target.value)}
              className="w-full rounded-lg border border-gray-700 bg-gray-900 px-3 py-2 text-sm text-white"
            >
              <option value="clip_iqr">Clip to IQR Bounds (Recommended)</option>
              <option value="remove_iqr">Remove Outlier Rows</option>
              <option value="none">Do Nothing</option>
            </select>
          </div>

          <div>
            <label htmlFor="preprocess-encode" className="block text-xs font-medium text-gray-300 mb-1.5">
              Categorical Encoding
            </label>
            <select
              id="preprocess-encode"
              value={encode}
              onChange={(e) => setEncode(e.target.value)}
              className="w-full rounded-lg border border-gray-700 bg-gray-900 px-3 py-2 text-sm text-white"
            >
              <option value="none">Keep Original (ML Studio auto-encodes)</option>
              <option value="label">Label Encoding</option>
              <option value="onehot">One-Hot Encoding</option>
            </select>
          </div>

          <div>
            <label htmlFor="preprocess-scale" className="block text-xs font-medium text-gray-300 mb-1.5">
              Feature Scaling
            </label>
            <select
              id="preprocess-scale"
              value={scale}
              onChange={(e) => setScale(e.target.value)}
              className="w-full rounded-lg border border-gray-700 bg-gray-900 px-3 py-2 text-sm text-white"
            >
              <option value="none">Keep Original Scale</option>
              <option value="standard">StandardScaler (Z-score)</option>
              <option value="minmax">MinMaxScaler (0 to 1)</option>
            </select>
          </div>

          <div className="flex flex-col justify-center gap-2.5 pt-2">
            <label htmlFor="preprocess-drop-duplicates" className="flex items-center gap-2 text-sm text-gray-200 cursor-pointer">
              <input
                id="preprocess-drop-duplicates"
                type="checkbox"
                checked={dropDuplicates}
                onChange={(e) => setDropDuplicates(e.target.checked)}
                className="rounded border-gray-700 bg-gray-900 accent-indigo-500"
              />
              Remove duplicate rows
            </label>
            <label htmlFor="preprocess-save-as-new" className="flex items-center gap-2 text-sm text-gray-200 cursor-pointer">
              <input
                id="preprocess-save-as-new"
                type="checkbox"
                checked={saveAsNew}
                onChange={(e) => setSaveAsNew(e.target.checked)}
                className="rounded border-gray-700 bg-gray-900 accent-indigo-500"
              />
              Save as new cleaned dataset version
            </label>
          </div>
        </div>

        {error && (
          <p role="alert" className="rounded-lg bg-red-500/10 border border-red-500/30 p-3 text-xs text-red-300">
            {error}
          </p>
        )}

        <button
          type="submit"
          disabled={running}
          className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-60 transition"
        >
          {running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Wand2 className="h-4 w-4" />}
          {running ? "Running Pipeline..." : "Run Automated Preprocessing"}
        </button>
      </form>

      {result && (
        <div
          role="status"
          aria-live="polite"
          className="rounded-2xl border border-emerald-500/30 bg-emerald-500/5 p-6 space-y-5"
        >
          <div className="flex items-center gap-2 text-emerald-300 font-semibold">
            <CheckCircle2 className="h-5 w-5" />
            Preprocessing Complete — Active dataset switched to &quot;{result.output_dataset_name}&quot;
          </div>

          {result.summary.leakage_warning && (
            <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-3.5 flex items-start gap-2.5 text-xs text-amber-100">
              <AlertTriangle className="h-4 w-4 text-amber-300 shrink-0 mt-0.5" />
              <span>{result.summary.leakage_warning}</span>
            </div>
          )}

          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            {[
              { label: "Rows", b: result.summary.before.rows, a: result.summary.after.rows },
              { label: "Columns", b: result.summary.before.columns, a: result.summary.after.columns },
              { label: "Missing Cells", b: result.summary.before.missing_cells, a: result.summary.after.missing_cells },
              { label: "Duplicates", b: result.summary.before.duplicate_rows, a: result.summary.after.duplicate_rows },
            ].map((item) => (
              <div key={item.label} className="rounded-xl border border-gray-800 bg-[#111827] p-4">
                <div className="text-xs text-gray-400">{item.label}</div>
                <div className="mt-1 flex items-baseline gap-2">
                  <span className="text-sm text-gray-500 line-through">{item.b.toLocaleString()}</span>
                  <span className="text-xl font-bold text-white">{item.a.toLocaleString()}</span>
                </div>
              </div>
            ))}
          </div>

          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-gray-400 mb-2">Pipeline Actions</h3>
            <ul className="space-y-1.5 text-sm text-gray-200">
              {result.summary.actions.map((act, i) => (
                <li key={i} className="flex items-start gap-2">
                  <span className="text-emerald-400">•</span>
                  <span>{act}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </div>
  );
}
