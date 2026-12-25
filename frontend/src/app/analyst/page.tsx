"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Loader2, Send, Settings, Sparkles, Trash2 } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useApp } from "@/components/DatasetProvider";
import type { ChatMessage } from "@/lib/types";

const SUGGESTED_PROMPTS = [
  "Give me an executive summary of this dataset",
  "What are the data quality issues, missing values, and outliers?",
  "Which columns have the strongest correlations?",
  "Recommend the best ML model and target for this dataset",
];

function renderInline(text: string): React.ReactNode[] {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g);
  return parts.map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return (
        <strong key={i} className="font-semibold text-white">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("`") && part.endsWith("`")) {
      return (
        <code
          key={i}
          className="rounded bg-gray-800 px-1.5 py-0.5 font-mono text-[12px] text-indigo-300"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    if (part.startsWith("*") && part.endsWith("*")) {
      return (
        <em key={i} className="italic text-gray-400">
          {part.slice(1, -1)}
        </em>
      );
    }
    return <React.Fragment key={i}>{part}</React.Fragment>;
  });
}

function FormattedMarkdown({ content }: { content: string }) {
  const lines = content.split("\n");
  const elements: React.ReactNode[] = [];
  let listItems: React.ReactNode[] = [];

  const flushList = (keyBase: number) => {
    if (listItems.length > 0) {
      elements.push(
        <ul key={`ul-${keyBase}`} className="list-disc pl-5 space-y-1 text-gray-200 my-1.5">
          {listItems}
        </ul>
      );
      listItems = [];
    }
  };

  lines.forEach((rawLine, idx) => {
    const line = rawLine.trim();
    if (!line) {
      flushList(idx);
      elements.push(<div key={`sp-${idx}`} className="h-1.5" />);
      return;
    }
    if (line.startsWith("### ")) {
      flushList(idx);
      elements.push(
        <h3 key={`h3-${idx}`} className="text-base font-semibold text-white mb-1">
          {renderInline(line.slice(4))}
        </h3>
      );
      return;
    }
    if (line.startsWith("## ")) {
      flushList(idx);
      elements.push(
        <h2 key={`h2-${idx}`} className="text-lg font-bold text-white mb-1.5">
          {renderInline(line.slice(3))}
        </h2>
      );
      return;
    }
    if (line.startsWith("> ")) {
      flushList(idx);
      elements.push(
        <blockquote
          key={`bq-${idx}`}
          className="border-l-2 border-amber-400/60 bg-amber-500/10 px-3 py-1.5 rounded-r-lg text-xs text-amber-200 my-1.5"
        >
          {renderInline(line.slice(2))}
        </blockquote>
      );
      return;
    }
    if (line.startsWith("- ") || line.startsWith("* ")) {
      listItems.push(<li key={`li-${idx}`}>{renderInline(line.slice(2))}</li>);
      return;
    }
    flushList(idx);
    elements.push(
      <p key={`p-${idx}`} className="text-gray-200">
        {renderInline(line)}
      </p>
    );
  });

  flushList(lines.length);
  return <div className="space-y-1">{elements}</div>;
}

export default function AnalystPage() {
  const { activeDataset, aiSettings } = useApp();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [question, setQuestion] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!activeDataset) return;
    apiFetch<ChatMessage[]>(`/api/assistant/${activeDataset.id}/history`)
      .then(setMessages)
      .catch(() => setMessages([]));
  }, [activeDataset]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  if (!activeDataset) {
    return (
      <div className="rounded-2xl border border-gray-800 bg-[#111827] p-12 text-center text-gray-400">
        Please select or upload a dataset first.
      </div>
    );
  }

  async function ask(text: string) {
    if (!activeDataset || !text.trim()) return;
    setError("");
    const userMsg: ChatMessage = {
      id: `tmp-${Date.now()}`,
      role: "user",
      content: text.trim(),
      provider_used: "user",
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, userMsg]);
    setQuestion("");
    setSending(true);
    try {
      const reply = await apiFetch<ChatMessage>("/api/assistant/query", {
        method: "POST",
        body: JSON.stringify({
          dataset_id: activeDataset.id,
          question: text.trim(),
          provider: aiSettings.provider,
          api_key: aiSettings.apiKey || null,
          cloudflare_account_id: aiSettings.cloudflareAccountId || null,
          model: aiSettings.model || null,
        }),
      });
      setMessages((prev) => [...prev, reply]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to get response");
    } finally {
      setSending(false);
    }
  }

  async function handleClear() {
    if (!activeDataset) return;
    await apiFetch(`/api/assistant/${activeDataset.id}/history`, { method: "DELETE" });
    setMessages([]);
  }

  return (
    <div className="flex flex-col h-[calc(100vh-7.5rem)] max-h-[820px] space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white flex items-center gap-2">
            <Sparkles className="h-5 w-5 text-indigo-400" />
            Natural-Language AI Analyst
          </h1>
          <p className="text-xs text-gray-400 mt-0.5">
            Analyzing <strong className="text-indigo-300">{activeDataset.name}</strong> · Provider:{" "}
            <strong className="text-gray-200 uppercase">{aiSettings.provider}</strong>
            {aiSettings.provider === "builtin"
              ? " (No API key required — Pandas & ML rule-based analyst)"
              : aiSettings.apiKey
              ? " (Key active, with automatic built-in fallback)"
              : " (Falls back to built-in analyst if unconfigured)"}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Link
            href="/settings"
            className="rounded-lg border border-gray-700 px-3 py-1.5 text-xs text-gray-300 hover:bg-gray-800 inline-flex items-center gap-1.5"
          >
            <Settings className="h-3.5 w-3.5" /> API Keys
          </Link>
          {messages.length > 0 && (
            <button
              type="button"
              onClick={handleClear}
              aria-label="Clear conversation"
              className="rounded-lg border border-gray-700 px-3 py-1.5 text-xs text-gray-400 hover:text-red-400 inline-flex items-center gap-1.5"
            >
              <Trash2 className="h-3.5 w-3.5" /> Clear
            </button>
          )}
        </div>
      </div>

      {/* Chat Area */}
      <div
        role="log"
        aria-live="polite"
        aria-label="AI Analyst conversation"
        className="flex-1 overflow-y-auto rounded-2xl border border-gray-800 bg-[#111827] p-5 space-y-4"
      >
        {messages.length === 0 ? (
          <div className="h-full flex flex-col items-center justify-center text-center max-w-lg mx-auto space-y-5">
            <div className="h-12 w-12 rounded-2xl bg-indigo-500/15 border border-indigo-500/30 flex items-center justify-center text-indigo-300">
              <Sparkles className="h-6 w-6" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-white">Ask anything about your dataset</h2>
              <p className="text-xs text-gray-400 mt-1">
                InsightIQ AI inspects your live statistics, correlations, and latest ML model runs to give accurate answers.
              </p>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 w-full">
              {SUGGESTED_PROMPTS.map((p) => (
                <button
                  key={p}
                  onClick={() => ask(p)}
                  className="text-left rounded-xl border border-gray-800 bg-gray-900/70 hover:border-indigo-500/40 p-3 text-xs text-gray-300 hover:text-white transition"
                >
                  {p}
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((m) => (
            <div key={m.id} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
              <div
                className={`max-w-[82%] rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                  m.role === "user"
                    ? "bg-indigo-600 text-white whitespace-pre-wrap"
                    : "bg-gray-900 border border-gray-800 text-gray-200"
                }`}
              >
                {m.role === "assistant" ? <FormattedMarkdown content={m.content} /> : m.content}
                {m.role === "assistant" && (
                  <div className="mt-2 pt-2 border-t border-gray-800 text-[10px] text-gray-500">
                    Powered by {m.provider_used}
                  </div>
                )}
              </div>
            </div>
          ))
        )}
        {sending && (
          <div className="flex justify-start">
            <div className="rounded-2xl bg-gray-900 border border-gray-800 px-4 py-3 text-xs text-gray-400 flex items-center gap-2">
              <Loader2 className="h-3.5 w-3.5 animate-spin text-indigo-400" />
              Analyzing dataset...
            </div>
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      {error && <div role="alert" className="rounded-xl border border-red-500/30 bg-red-500/10 px-4 py-2 text-xs text-red-300">{error}</div>}

      {/* Input */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          ask(question);
        }}
        className="flex gap-2"
      >
        <input
          type="text"
          aria-label="Ask the AI Analyst a question"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask about patterns, missing values, column stats, or ML predictions..."
          className="flex-1 rounded-xl border border-gray-700 bg-[#111827] px-4 py-3 text-sm text-white focus:border-indigo-500 focus:outline-none"
        />
        <button
          type="submit"
          aria-label="Send question"
          disabled={sending || !question.trim()}
          className="rounded-xl bg-indigo-600 px-5 py-3 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-50 inline-flex items-center gap-2"
        >
          <Send className="h-4 w-4" />
        </button>
      </form>
    </div>
  );
}
