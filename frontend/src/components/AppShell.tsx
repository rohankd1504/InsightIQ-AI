"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  BarChart3,
  BrainCircuit,
  Database,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquareText,
  Settings,
  ShieldCheck,
  Sparkles,
  UserCircle2,
  Wand2,
  X,
} from "lucide-react";
import { useApp } from "@/components/DatasetProvider";
import { AuthModal } from "@/components/AuthModal";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/datasets", label: "Datasets", icon: Database },
  { href: "/preprocess", label: "Preprocessing", icon: Wand2 },
  { href: "/eda", label: "EDA & Charts", icon: BarChart3 },
  { href: "/ml-studio", label: "ML Studio", icon: BrainCircuit },
  { href: "/explainability", label: "Explainable AI", icon: ShieldCheck },
  { href: "/analyst", label: "AI Analyst", icon: MessageSquareText },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [lastPathname, setLastPathname] = useState(pathname);
  const {
    user,
    datasets,
    activeDataset,
    setActiveDatasetId,
    openAuthModal,
    logoutUser,
    backendHealthy,
    dbBackend,
  } = useApp();

  if (lastPathname !== pathname) {
    setLastPathname(pathname);
    if (mobileOpen) {
      setMobileOpen(false);
    }
  }

  useEffect(() => {
    if (!mobileOpen) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setMobileOpen(false);
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [mobileOpen]);

  const renderSidebarBody = (onNavigate?: () => void, isMobile = false) => (
    <>
      <nav aria-label="Primary navigation" className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = pathname === item.href;
          return (
            <Link
              key={item.href}
              href={item.href}
              aria-current={active ? "page" : undefined}
              onClick={onNavigate}
              className={`flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition ${
                active
                  ? "bg-indigo-600/20 text-indigo-300 border border-indigo-500/30"
                  : "text-gray-400 hover:bg-gray-800/60 hover:text-gray-100 border border-transparent"
              }`}
            >
              <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{item.label}</span>
            </Link>
          );
        })}
      </nav>

      <div className="p-4 border-t border-gray-800/80 space-y-3">
        <div className="rounded-xl bg-gray-900/70 border border-gray-800 px-3 py-2 text-[11px] flex items-center justify-between">
          <span className="text-gray-400">API Status</span>
          <span className="flex items-center gap-1.5 font-medium">
            <span
              className={`h-2 w-2 rounded-full ${
                backendHealthy === true
                  ? "bg-emerald-400"
                  : backendHealthy === false
                  ? "bg-red-400"
                  : "bg-amber-400"
              }`}
            />
            {backendHealthy === true ? dbBackend : backendHealthy === false ? "offline" : "checking"}
          </span>
        </div>

        {user ? (
          <div className="flex items-center justify-between gap-2 rounded-xl bg-gray-900/70 border border-gray-800 px-3 py-2">
            <div className="min-w-0">
              <div className="text-xs font-medium text-white truncate">{user.full_name}</div>
              <div className="text-[11px] text-gray-400 truncate">{user.email}</div>
            </div>
            <button
              type="button"
              onClick={() => {
                logoutUser();
                onNavigate?.();
              }}
              aria-label="Sign out"
              title="Sign out"
              className="p-1.5 text-gray-400 hover:text-red-400 rounded-lg hover:bg-gray-800 shrink-0"
            >
              <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
        ) : isMobile ? (
          <div className="space-y-2">
            <button
              type="button"
              onClick={() => {
                onNavigate?.();
                openAuthModal("register");
              }}
              className="w-full rounded-xl bg-indigo-600 py-2.5 text-xs font-medium text-white hover:bg-indigo-500 transition focus:outline-none focus:ring-2 focus:ring-indigo-400"
            >
              Get Started
            </button>
            <button
              type="button"
              onClick={() => {
                onNavigate?.();
                openAuthModal("login");
              }}
              className="w-full flex items-center justify-center gap-2 rounded-xl border border-gray-700 bg-gray-900/80 py-2 text-xs font-medium text-gray-200 hover:bg-gray-800 hover:text-white transition focus:outline-none focus:ring-2 focus:ring-indigo-400"
            >
              <UserCircle2 className="h-4 w-4" aria-hidden="true" />
              Sign In
            </button>
          </div>
        ) : (
          <button
            type="button"
            onClick={() => {
              onNavigate?.();
              openAuthModal("login");
            }}
            className="w-full flex items-center justify-center gap-2 rounded-xl border border-indigo-500/40 bg-indigo-600/15 py-2 text-xs font-medium text-indigo-300 hover:bg-indigo-600/25 transition focus:outline-none focus:ring-2 focus:ring-indigo-400"
          >
            <UserCircle2 className="h-4 w-4" aria-hidden="true" />
            Sign In / Register
          </button>
        )}

        <p className="text-center text-[10px] text-gray-500 pt-0.5">
          Built by{" "}
          <span className="text-gray-400 font-medium">Rohan Dagade</span>
          {" · "}
          <a
            href="https://github.com/rohankd1504/InsightIQ-AI"
            target="_blank"
            rel="noopener noreferrer"
            className="text-gray-400 hover:text-indigo-300 underline-offset-2 hover:underline transition focus:outline-none focus:ring-1 focus:ring-indigo-400 rounded"
          >
            GitHub
          </a>
        </p>
      </div>
    </>
  );

  return (
    <div className="min-h-screen flex bg-[#0b0f19] text-gray-100">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-indigo-600 focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-white focus:shadow-lg"
      >
        Skip to main content
      </a>

      {/* Desktop Sidebar */}
      <aside className="hidden md:flex w-64 shrink-0 border-r border-gray-800/80 bg-[#0d121f] flex-col">
        <div className="px-5 py-5 border-b border-gray-800/80">
          <Link href="/" className="flex items-center gap-2.5">
            <div className="h-9 w-9 rounded-xl bg-gradient-to-br from-indigo-500 to-cyan-500 flex items-center justify-center shadow-lg shadow-indigo-500/20">
              <Sparkles className="h-5 w-5 text-white" aria-hidden="true" />
            </div>
            <div>
              <div className="font-bold tracking-tight text-white leading-tight">InsightIQ AI</div>
              <div className="text-[11px] text-gray-400">Analytics &amp; ML Studio</div>
            </div>
          </Link>
        </div>

        {renderSidebarBody()}
      </aside>

      {/* Mobile Navigation Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex md:hidden">
          <div
            className="fixed inset-0 bg-black/60 backdrop-blur-xs"
            aria-hidden="true"
            onClick={() => setMobileOpen(false)}
          />
          <div
            id="mobile-nav-drawer"
            role="dialog"
            aria-modal="true"
            aria-label="Navigation menu"
            className="relative z-10 flex h-full w-72 max-w-[85vw] flex-col border-r border-gray-800/80 bg-[#0d121f] shadow-2xl"
          >
            <div className="flex items-center justify-between px-5 py-4 border-b border-gray-800/80">
              <Link
                href="/"
                onClick={() => setMobileOpen(false)}
                className="flex items-center gap-2.5 min-w-0"
              >
                <div className="h-9 w-9 shrink-0 rounded-xl bg-gradient-to-br from-indigo-500 to-cyan-500 flex items-center justify-center shadow-lg shadow-indigo-500/20">
                  <Sparkles className="h-5 w-5 text-white" aria-hidden="true" />
                </div>
                <div className="min-w-0">
                  <div className="font-bold tracking-tight text-white leading-tight truncate">
                    InsightIQ AI
                  </div>
                  <div className="text-[11px] text-gray-400 truncate">Analytics &amp; ML Studio</div>
                </div>
              </Link>
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                aria-label="Close navigation menu"
                className="rounded-lg p-1.5 text-gray-400 hover:bg-gray-800 hover:text-white transition shrink-0"
              >
                <X className="h-5 w-5" aria-hidden="true" />
              </button>
            </div>

            {renderSidebarBody(() => setMobileOpen(false), true)}
          </div>
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="min-h-16 border-b border-gray-800/80 bg-[#0d121f]/80 backdrop-blur-md px-4 sm:px-6 py-2 flex items-center justify-between gap-2 sm:gap-4 sticky top-0 z-20">
          <div className="flex items-center gap-2 sm:gap-3 min-w-0 flex-1">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation menu"
              aria-expanded={mobileOpen}
              aria-controls="mobile-nav-drawer"
              className="md:hidden inline-flex items-center justify-center rounded-lg border border-gray-800 bg-gray-900/80 p-2 text-gray-300 hover:bg-gray-800 hover:text-white transition shrink-0"
            >
              <Menu className="h-5 w-5" aria-hidden="true" />
            </button>
            <span className="text-xs uppercase tracking-wider text-gray-500 font-semibold hidden sm:inline shrink-0">
              Active Dataset
            </span>
            <select
              aria-label="Active dataset"
              value={activeDataset?.id || ""}
              onChange={(e) => setActiveDatasetId(e.target.value)}
              className="w-full max-w-[180px] sm:max-w-xs min-w-0 rounded-lg border border-gray-700 bg-gray-900 px-2.5 sm:px-3 py-1.5 text-xs sm:text-sm text-white focus:border-indigo-500 focus:outline-none"
            >
              {datasets.length === 0 && <option value="">No datasets loaded</option>}
              {datasets.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name} ({d.row_count.toLocaleString()} × {d.column_count})
                </option>
              ))}
            </select>
            {activeDataset?.is_cleaned && (
              <span className="hidden sm:inline-flex rounded-full bg-emerald-500/15 border border-emerald-500/30 px-2 py-0.5 text-[10px] font-medium text-emerald-300 shrink-0">
                Cleaned
              </span>
            )}
            {activeDataset?.is_sample && (
              <span className="hidden sm:inline-flex rounded-full bg-cyan-500/15 border border-cyan-500/30 px-2 py-0.5 text-[10px] font-medium text-cyan-300 shrink-0">
                Sample
              </span>
            )}
          </div>
          <div className="flex items-center gap-1.5 sm:gap-2 shrink-0">
            {user ? (
              <Link
                href="/datasets"
                className="whitespace-nowrap rounded-lg bg-indigo-600 px-2.5 sm:px-3.5 py-1.5 text-xs font-medium text-white hover:bg-indigo-500 transition focus:outline-none focus:ring-2 focus:ring-indigo-400"
              >
                <span className="sm:hidden">+ Upload</span>
                <span className="hidden sm:inline">+ Upload Dataset</span>
              </Link>
            ) : (
              <>
                <button
                  type="button"
                  onClick={() => openAuthModal("login")}
                  className="hidden lg:inline-flex whitespace-nowrap rounded-lg border border-indigo-500/40 bg-indigo-600/10 px-3 py-1.5 text-xs font-medium text-indigo-300 hover:bg-indigo-600/20 transition focus:outline-none focus:ring-2 focus:ring-indigo-400"
                >
                  + Upload Dataset
                </button>
                <button
                  type="button"
                  onClick={() => openAuthModal("login")}
                  className="whitespace-nowrap rounded-lg border border-gray-700 bg-gray-900/80 px-2.5 sm:px-3 py-1.5 text-xs font-medium text-gray-200 hover:bg-gray-800 hover:text-white transition focus:outline-none focus:ring-2 focus:ring-indigo-400"
                >
                  Sign In
                </button>
                <button
                  type="button"
                  onClick={() => openAuthModal("register")}
                  className="whitespace-nowrap rounded-lg bg-indigo-600 px-2.5 sm:px-3.5 py-1.5 text-xs font-medium text-white hover:bg-indigo-500 transition focus:outline-none focus:ring-2 focus:ring-indigo-400"
                >
                  Get Started
                </button>
              </>
            )}
          </div>
        </header>

        <main id="main-content" className="flex-1 min-w-0 p-4 sm:p-6 max-w-7xl w-full mx-auto">
          {children}
        </main>
      </div>
      <AuthModal />
    </div>
  );
}
