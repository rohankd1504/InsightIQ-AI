"use client";

import React, { useEffect, useRef, useState } from "react";
import { Download, Eye, Info, Loader2, Sparkles, Trash2, UploadCloud } from "lucide-react";
import { apiFetch, getApiBase } from "@/lib/api";
import { useApp } from "@/components/DatasetProvider";
import type { Dataset, DatasetPreview } from "@/lib/types";

interface SampleItem {
  key: string;
  name: string;
  description: string;
  recommended_task: string;
}

export default function DatasetsPage() {
  const { user, datasets, activeDataset, setActiveDatasetId, refreshDatasets, openAuthModal } = useApp();
  const [samples, setSamples] = useState<SampleItem[]>([]);
  const [uploading, setUploading] = useState(false);
  const [loadingKey, setLoadingKey] = useState<string | null>(null);
  const [preview, setPreview] = useState<DatasetPreview | null>(null);
  const [loadingPreview, setLoadingPreview] = useState(false);
  const [error, setError] = useState("");
  const fileRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    apiFetch<SampleItem[]>("/api/datasets/samples")
      .then(setSamples)
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!activeDataset) {
      setPreview(null);
      return;
    }
    setLoadingPreview(true);
    apiFetch<DatasetPreview>(`/api/datasets/${activeDataset.id}/preview?limit=30`)
      .then(setPreview)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load preview"))
      .finally(() => setLoadingPreview(false));
  }, [activeDataset]);

  function handleDropzoneActivate() {
    if (!user) {
      openAuthModal("login");
      return;
    }
    fileRef.current?.click();
  }

  async function handleUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!user) {
      if (fileRef.current) fileRef.current.value = "";
      openAuthModal("login");
      return;
    }
    setError("");
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const created = await apiFetch<Dataset>("/api/datasets/upload", {
        method: "POST",
        body: fd,
      });
      await refreshDatasets(created.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  async function handleLoadSample(key: string) {
    setError("");
    setLoadingKey(key);
    try {
      const ds = await apiFetch<Dataset>(`/api/datasets/samples/${key}`, { method: "POST" });
      await refreshDatasets(ds.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load sample");
    } finally {
      setLoadingKey(null);
    }
  }

  async function handleDelete(id: string) {
    if (!confirm("Delete this dataset permanently?")) return;
    try {
      await apiFetch(`/api/datasets/${id}`, { method: "DELETE" });
      await refreshDatasets();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">Dataset Hub</h1>
          <p className="text-sm text-gray-400 mt-1">
            Upload CSV, Excel, JSON, or TSV files, manage versions, and preview your data.
          </p>
        </div>
      </div>

      {!user && (
        <div
          role="region"
          aria-label="Account required to upload datasets"
          className="rounded-2xl border border-indigo-500/30 bg-indigo-500/10 px-5 py-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
        >
          <div className="flex items-start gap-3">
            <div className="h-9 w-9 shrink-0 rounded-xl bg-indigo-500/20 border border-indigo-500/30 flex items-center justify-center text-indigo-300 mt-0.5">
              <Info className="h-4 w-4" aria-hidden="true" />
            </div>
            <div>
              <h2 className="text-sm font-semibold text-white">Want to upload your own dataset?</h2>
              <p className="text-xs text-gray-300 mt-0.5">
                Sign in or create a free account to upload, save and manage your datasets.
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2 shrink-0 sm:ml-auto">
            <button
              type="button"
              onClick={() => openAuthModal("login")}
              className="whitespace-nowrap rounded-lg border border-gray-600 bg-gray-900/80 px-3.5 py-2 text-xs font-medium text-gray-100 hover:bg-gray-800 transition focus:outline-none focus:ring-2 focus:ring-indigo-400"
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => openAuthModal("register")}
              className="whitespace-nowrap rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-indigo-500 transition focus:outline-none focus:ring-2 focus:ring-indigo-400"
            >
              Create Free Account
            </button>
          </div>
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300"
        >
          {error}
        </div>
      )}

      {/* Upload Dropzone */}
      <div
        role="button"
        tabIndex={0}
        aria-label={user ? "Upload a dataset file" : "Sign in to upload a dataset file"}
        onClick={handleDropzoneActivate}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            handleDropzoneActivate();
          }
        }}
        className="cursor-pointer rounded-2xl border-2 border-dashed border-gray-700 bg-[#111827] hover:border-indigo-500/60 hover:bg-[#141d31] focus:outline-none focus:ring-2 focus:ring-indigo-500 transition p-8 flex flex-col items-center text-center"
      >
        <input
          ref={fileRef}
          type="file"
          accept=".csv,.xlsx,.xls,.json,.tsv"
          onChange={handleUpload}
          className="hidden"
        />
        <div className="h-12 w-12 rounded-2xl bg-indigo-500/15 border border-indigo-500/30 flex items-center justify-center text-indigo-300 mb-3">
          {uploading ? <Loader2 className="h-6 w-6 animate-spin" /> : <UploadCloud className="h-6 w-6" />}
        </div>
        <div className="text-sm font-semibold text-white">
          {uploading ? "Uploading and profiling dataset..." : "Click to upload a dataset"}
        </div>
        <p className="text-xs text-gray-400 mt-1">
          {user
            ? "Supports CSV, XLSX, XLS, JSON, and TSV files"
            : "Supports CSV, XLSX, XLS, JSON, and TSV files · Sign in required to upload"}
        </p>
      </div>

      {/* Built-in Sample Datasets */}
      <section>
        <h2 className="text-sm font-semibold text-gray-300 mb-3 flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-cyan-400" />
          Built-in Sample Datasets
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {samples.map((s) => (
            <div key={s.key} className="rounded-2xl border border-gray-800 bg-[#111827] p-4 flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-sm text-white">{s.name}</span>
                  <span className="rounded-full bg-indigo-500/15 px-2 py-0.5 text-[10px] font-medium text-indigo-300 capitalize">
                    {s.recommended_task}
                  </span>
                </div>
                <p className="text-xs text-gray-400 mt-2 leading-relaxed">{s.description}</p>
              </div>
              <button
                onClick={() => handleLoadSample(s.key)}
                disabled={loadingKey === s.key}
                className="mt-4 w-full rounded-lg border border-gray-700 bg-gray-900 py-1.5 text-xs font-medium text-gray-200 hover:bg-gray-800 transition flex items-center justify-center gap-2"
              >
                {loadingKey === s.key && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                Open Dataset
              </button>
            </div>
          ))}
        </div>
      </section>

      {/* Workspace Datasets Table */}
      <section className="rounded-2xl border border-gray-800 bg-[#111827] overflow-hidden">
        <div className="px-5 py-4 border-b border-gray-800 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-white">Your Datasets ({datasets.length})</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-gray-900/70 text-gray-400 uppercase tracking-wider">
              <tr>
                <th scope="col" className="px-5 py-3">Name</th>
                <th scope="col" className="px-4 py-3">Format</th>
                <th scope="col" className="px-4 py-3">Rows</th>
                <th scope="col" className="px-4 py-3">Columns</th>
                <th scope="col" className="px-4 py-3">Status</th>
                <th scope="col" className="px-5 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-800/70">
              {datasets.map((d) => {
                const isSelected = activeDataset?.id === d.id;
                return (
                  <tr key={d.id} className={isSelected ? "bg-indigo-500/10" : "hover:bg-gray-900/40"}>
                    <td className="px-5 py-3 font-medium text-white">
                      {d.name}
                      <div className="text-[11px] text-gray-500 font-normal">{d.original_filename}</div>
                    </td>
                    <td className="px-4 py-3 uppercase text-gray-300">{d.file_format}</td>
                    <td className="px-4 py-3 text-gray-300">{d.row_count.toLocaleString()}</td>
                    <td className="px-4 py-3 text-gray-300">{d.column_count}</td>
                    <td className="px-4 py-3">
                      <div className="flex gap-1.5">
                        {d.is_cleaned && (
                          <span className="rounded-full bg-emerald-500/15 px-2 py-0.5 text-[10px] text-emerald-300">
                            Cleaned
                          </span>
                        )}
                        {d.is_sample && (
                          <span className="rounded-full bg-cyan-500/15 px-2 py-0.5 text-[10px] text-cyan-300">
                            Sample
                          </span>
                        )}
                        {!d.is_sample && !d.is_cleaned && (
                          <span className="rounded-full bg-gray-800 px-2 py-0.5 text-[10px] text-gray-300">Raw</span>
                        )}
                      </div>
                    </td>
                    <td className="px-5 py-3 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          onClick={() => setActiveDatasetId(d.id)}
                          className="rounded-lg border border-gray-700 px-2.5 py-1 text-[11px] text-gray-200 hover:bg-gray-800 inline-flex items-center gap-1"
                        >
                          <Eye className="h-3 w-3" /> {isSelected ? "Active" : "Select"}
                        </button>
                        <a
                          href={`${getApiBase()}/api/datasets/${d.id}/download`}
                          className="rounded-lg border border-gray-700 p-1.5 text-gray-300 hover:bg-gray-800"
                          title="Download"
                          aria-label={`Download ${d.name}`}
                        >
                          <Download className="h-3 w-3" aria-hidden="true" />
                        </a>
                        {!d.is_sample && (
                          <button
                            onClick={() => handleDelete(d.id)}
                            className="rounded-lg border border-gray-700 p-1.5 text-gray-400 hover:text-red-400 hover:border-red-500/40"
                            title="Delete"
                            aria-label={`Delete ${d.name}`}
                          >
                            <Trash2 className="h-3 w-3" aria-hidden="true" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* Preview Table */}
      {activeDataset && (
        <section className="rounded-2xl border border-gray-800 bg-[#111827] overflow-hidden">
          <div className="px-5 py-4 border-b border-gray-800 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-white">
              Data Preview — {activeDataset.name}
            </h2>
            <span className="text-xs text-gray-400">
              Showing first {preview?.rows.length || 0} of {activeDataset.row_count.toLocaleString()} rows
            </span>
          </div>
          {loadingPreview ? (
            <div className="p-10 flex items-center justify-center text-gray-400 text-sm gap-2">
              <Loader2 className="h-4 w-4 animate-spin" /> Loading rows...
            </div>
          ) : preview ? (
            <div className="overflow-x-auto max-h-96">
              <table className="w-full text-left text-xs">
                <thead className="bg-gray-900 text-gray-400 sticky top-0">
                  <tr>
                    {preview.columns.map((col) => (
                      <th
                        key={col}
                        scope="col"
                        className="px-4 py-2.5 whitespace-nowrap font-medium border-b border-gray-800"
                      >
                        {col}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-800/60">
                  {preview.rows.map((row, idx) => (
                    <tr key={idx} className="hover:bg-gray-900/40">
                      {preview.columns.map((col) => {
                        const val = row[col];
                        return (
                          <td key={col} className="px-4 py-2 whitespace-nowrap text-gray-300">
                            {val === null || val === undefined ? (
                              <span className="text-amber-400/80 italic">null</span>
                            ) : (
                              String(val)
                            )}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
        </section>
      )}
    </div>
  );
}
