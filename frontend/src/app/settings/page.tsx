"use client";

import React, { useState } from "react";
import { CheckCircle2, Database, KeyRound } from "lucide-react";
import { useApp } from "@/components/DatasetProvider";
import type { AISettings } from "@/lib/types";

export default function SettingsPage() {
  const { aiSettings, setAiSettings, dbBackend, backendHealthy } = useApp();
  const [draft, setDraft] = useState<AISettings>(aiSettings);
  const [saved, setSaved] = useState(false);

  function handleSave(e: React.FormEvent) {
    e.preventDefault();
    setAiSettings(draft);
    setSaved(true);
    setTimeout(() => setSaved(false), 2500);
  }

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-bold text-white">Settings</h1>
        <p className="text-sm text-gray-400 mt-1">
          Configure your Natural-Language AI Analyst provider (stored locally in your browser) and inspect cloud status.
        </p>
      </div>

      {/* AI Provider Form */}
      <form onSubmit={handleSave} className="rounded-2xl border border-gray-800 bg-[#111827] p-6 space-y-5">
        <div className="flex items-center gap-2 text-base font-semibold text-white">
          <KeyRound className="h-5 w-5 text-indigo-400" />
          AI Analyst Provider Settings (No Paid Key Required)
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label htmlFor="ai-provider" className="block text-xs font-medium text-gray-300 mb-1.5">Provider</label>
            <select
              id="ai-provider"
              value={draft.provider}
              onChange={(e) => setDraft({ ...draft, provider: e.target.value as AISettings["provider"] })}
              className="w-full rounded-lg border border-gray-700 bg-gray-900 px-3 py-2 text-sm text-white"
            >
              <option value="builtin">Smart Built-in Analyst (Default · Free · No Key)</option>
              <option value="cloudflare">Cloudflare Workers AI (Preferred Hosted · Free Tier)</option>
              <option value="auto">Auto (Prefer Cloudflare → BYO Keys → Built-in)</option>
              <option value="openai">OpenAI (Optional BYO Key)</option>
              <option value="gemini">Google Gemini (Optional BYO Key)</option>
              <option value="anthropic">Anthropic Claude (Optional BYO Key)</option>
            </select>
          </div>
          <div>
            <label htmlFor="ai-model" className="block text-xs font-medium text-gray-300 mb-1.5">Optional Model Override</label>
            <input
              id="ai-model"
              type="text"
              value={draft.model}
              onChange={(e) => setDraft({ ...draft, model: e.target.value })}
              placeholder={
                draft.provider === "cloudflare"
                  ? "@cf/meta/llama-3.1-8b-instruct"
                  : "e.g. gpt-4o-mini or gemini-2.0-flash"
              }
              className="w-full rounded-lg border border-gray-700 bg-gray-900 px-3 py-2 text-sm text-white"
            />
          </div>
        </div>

        {(draft.provider === "cloudflare" || draft.provider === "auto") && (
          <div>
            <label htmlFor="cf-account-id" className="block text-xs font-medium text-gray-300 mb-1.5">
              Cloudflare Account ID (for Cloudflare Workers AI free tier)
            </label>
            <input
              id="cf-account-id"
              type="text"
              value={draft.cloudflareAccountId || ""}
              onChange={(e) => setDraft({ ...draft, cloudflareAccountId: e.target.value })}
              placeholder="Optional — or set CLOUDFLARE_ACCOUNT_ID on the backend"
              className="w-full rounded-lg border border-gray-700 bg-gray-900 px-3 py-2 text-sm text-white"
            />
          </div>
        )}

        <div>
          <label htmlFor="ai-api-key" className="block text-xs font-medium text-gray-300 mb-1.5">
            {draft.provider === "cloudflare"
              ? "Cloudflare API Token (optional if set on server)"
              : "Optional API Key (stored only in browser localStorage)"}
          </label>
          <input
            id="ai-api-key"
            type="password"
            value={draft.apiKey}
            onChange={(e) => setDraft({ ...draft, apiKey: e.target.value })}
            placeholder={draft.provider === "cloudflare" ? "Cloudflare Workers AI token..." : "sk-... / AIza... / sk-ant-..."}
            className="w-full rounded-lg border border-gray-700 bg-gray-900 px-3 py-2 text-sm text-white"
          />
          <p className="text-[11px] text-gray-500 mt-1.5">
            The smart built-in analyst is the default and requires no API key. If any hosted AI service is unavailable or
            unconfigured, InsightIQ AI automatically provides rule-based statistical explanations using actual Pandas and ML results.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            type="submit"
            className="rounded-xl bg-indigo-600 px-5 py-2 text-sm font-medium text-white hover:bg-indigo-500 transition"
          >
            Save Preferences
          </button>
          {saved && (
            <span role="status" aria-live="polite" className="text-xs text-emerald-400 flex items-center gap-1">
              <CheckCircle2 className="h-4 w-4" /> Saved
            </span>
          )}
        </div>
      </form>

      {/* Cloud Database Status */}
      <div className="rounded-2xl border border-gray-800 bg-[#111827] p-6 space-y-3">
        <div className="flex items-center gap-2 text-base font-semibold text-white">
          <Database className="h-5 w-5 text-cyan-400" />
          Database Status (Neon PostgreSQL / psycopg)
        </div>
        <div className="text-sm text-gray-300 space-y-1">
          <div>
            Database Connection:{" "}
            <strong className={backendHealthy ? "text-emerald-400" : "text-red-400"}>
              {backendHealthy ? "Connected (verified via SELECT 1)" : "Disconnected / Offline"}
            </strong>
          </div>
          <div>
            Active Database Engine:{" "}
            <strong className={dbBackend === "postgresql" ? "text-emerald-300 uppercase" : "text-amber-300 uppercase"}>
              {dbBackend === "postgresql"
                ? "PostgreSQL"
                : dbBackend === "sqlite"
                ? "SQLite (Offline Testing Only)"
                : dbBackend}
            </strong>
          </div>
        </div>
        <p className="text-xs text-gray-400 leading-relaxed">
          Configure <code className="text-indigo-300">DATABASE_URL</code> in{" "}
          <code className="text-indigo-300">backend/.env</code> with your Neon PostgreSQL connection string, run{" "}
          <code className="text-indigo-300">alembic upgrade head</code>, then run{" "}
          <code className="text-indigo-300">python scripts/migrate_sqlite_to_postgres.py</code>. See{" "}
          <code className="text-indigo-300">NEON_MIGRATION.md</code> for full instructions.
        </p>
      </div>
    </div>
  );
}
