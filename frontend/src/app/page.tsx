"use client";

import React from "react";
import Link from "next/link";
import {
  ArrowRight,
  BarChart3,
  BrainCircuit,
  Database,
  MessageSquareText,
  ShieldCheck,
  Sparkles,
  Wand2,
} from "lucide-react";
import { useApp } from "@/components/DatasetProvider";
import { MetricCard } from "@/components/MetricCard";

const WORKFLOW_STEPS = [
  {
    href: "/datasets",
    title: "1. Dataset Hub",
    problem: "Multiple scattered files",
    desc: "Upload CSV, Excel, JSON, or TSV datasets—or explore built-in sample datasets in one centralized hub.",
    icon: Database,
  },
  {
    href: "/preprocess",
    title: "2. Automated Preprocessing",
    problem: "Manual data cleaning",
    desc: "Remove duplicates, impute missing values, handle IQR outliers, encode categories, and scale features in one click.",
    icon: Wand2,
  },
  {
    href: "/eda",
    title: "3. Automated EDA & Charts",
    problem: "Complex EDA process",
    desc: "Instant statistical summaries, data quality scoring, correlation matrices, and interactive Recharts visualizations.",
    icon: BarChart3,
  },
  {
    href: "/ml-studio",
    title: "4. Integrated ML Studio",
    problem: "Separate ML tools required",
    desc: "Train and compare Classification, Regression, and Clustering models side-by-side with metrics & diagnostic charts.",
    icon: BrainCircuit,
  },
  {
    href: "/explainability",
    title: "5. Explainable AI (SHAP)",
    problem: "Difficult model interpretation",
    desc: "Understand global feature drivers and run interactive what-if predictions with local SHAP contribution breakdowns.",
    icon: ShieldCheck,
  },
  {
    href: "/analyst",
    title: "6. Natural-Language AI Analyst",
    problem: "Technical knowledge required",
    desc: "Ask questions in plain English using OpenAI, Gemini, Anthropic (BYO key), or the built-in statistical analyst.",
    icon: MessageSquareText,
  },
];

export default function OverviewPage() {
  const { datasets, activeDataset, dbBackend, backendHealthy } = useApp();

  return (
    <div className="space-y-8">
      {/* Hero */}
      <section className="relative overflow-hidden rounded-3xl border border-indigo-500/20 bg-gradient-to-br from-[#131b31] via-[#111827] to-[#0f172a] p-8">
        <div className="max-w-3xl">
          <div className="inline-flex items-center gap-2 rounded-full bg-indigo-500/15 border border-indigo-500/30 px-3 py-1 text-xs font-medium text-indigo-300 mb-4">
            <Sparkles className="h-3.5 w-3.5" />
            Unified Data Analytics, ML Studio &amp; Explainable AI
          </div>
          <h1 className="text-3xl sm:text-4xl font-bold tracking-tight text-white">
            From raw dataset to explainable insights in one workspace.
          </h1>
          <p className="mt-3 text-sm sm:text-base text-gray-300 leading-relaxed">
            InsightIQ AI integrates automated data preprocessing, exploratory analysis, interactive visualizations,
            scikit-learn model comparison, SHAP explainability, and a natural-language AI Analyst—no tool switching required.
          </p>
          <div className="mt-6 flex flex-wrap gap-3">
            <Link
              href="/eda"
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-indigo-500 transition"
            >
              Explore Active Dataset <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              href="/ml-studio"
              className="inline-flex items-center gap-2 rounded-xl border border-gray-700 bg-gray-900/70 px-5 py-2.5 text-sm font-medium text-gray-200 hover:bg-gray-800 transition"
            >
              Open ML Studio
            </Link>
          </div>
        </div>
      </section>

      {/* KPI Row */}
      <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard
          label="Datasets in Workspace"
          value={datasets.length}
          sublabel="Uploaded & built-in samples"
          accent="indigo"
        />
        <MetricCard
          label="Active Dataset Rows"
          value={activeDataset ? activeDataset.row_count.toLocaleString() : "—"}
          sublabel={activeDataset ? activeDataset.name : "Select or upload a dataset"}
          accent="cyan"
        />
        <MetricCard
          label="Active Columns"
          value={activeDataset ? activeDataset.column_count : "—"}
          sublabel={activeDataset ? `${activeDataset.file_format.toUpperCase()} format` : "—"}
          accent="emerald"
        />
        <MetricCard
        label="Storage Backend"
        value={
          backendHealthy && dbBackend === "postgresql"
            ? "PostgreSQL"
            : backendHealthy && dbBackend === "sqlite"
            ? "SQLite (Offline)"
            : backendHealthy === false
            ? "Disconnected"
            : "Checking"
        }
        sublabel="Neon PostgreSQL (psycopg)"
        accent={backendHealthy && dbBackend === "postgresql" ? "emerald" : "amber"}
        />
      </section>

      {/* End-to-End Lifecycle Grid */}
      <section>
        <h2 className="text-lg font-semibold text-white mb-4">Complete Data Analysis Lifecycle</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {WORKFLOW_STEPS.map((step) => {
            const Icon = step.icon;
            return (
              <Link
                key={step.href}
                href={step.href}
                className="group rounded-2xl border border-gray-800 bg-[#111827] p-5 hover:border-indigo-500/40 hover:bg-[#151e33] transition flex flex-col justify-between"
              >
                <div>
                  <div className="flex items-center justify-between mb-3">
                    <div className="h-10 w-10 rounded-xl bg-indigo-500/15 border border-indigo-500/20 flex items-center justify-center text-indigo-300">
                      <Icon className="h-5 w-5" />
                    </div>
                    <span className="text-[11px] rounded-full bg-gray-800 px-2.5 py-0.5 text-gray-400">
                      Solves: {step.problem}
                    </span>
                  </div>
                  <h3 className="text-base font-semibold text-white group-hover:text-indigo-300 transition">
                    {step.title}
                  </h3>
                  <p className="mt-1.5 text-xs text-gray-400 leading-relaxed">{step.desc}</p>
                </div>
                <div className="mt-4 inline-flex items-center gap-1 text-xs font-medium text-indigo-400">
                  Launch module <ArrowRight className="h-3.5 w-3.5 group-hover:translate-x-0.5 transition" />
                </div>
              </Link>
            );
          })}
        </div>
      </section>
    </div>
  );
}
