"use client";

import React, { useEffect, useState } from "react";
import { X, Loader2, CheckCircle2 } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useApp } from "@/components/DatasetProvider";
import type { User } from "@/lib/types";

type AuthMode = "login" | "register" | "forgot" | "reset";

export function AuthModal() {
  const {
    authModalOpen,
    setAuthModalOpen,
    authModalMode = "login",
    authModalNonce = 0,
    loginUser,
  } = useApp();
  const [mode, setMode] = useState<AuthMode>(authModalMode);
  const [lastNonce, setLastNonce] = useState(authModalNonce);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [resetToken, setResetToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [devTokenVisible, setDevTokenVisible] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");

  // Sync mode whenever openAuthModal(mode) explicitly triggers a new modal open
  if (authModalNonce !== lastNonce) {
    setLastNonce(authModalNonce);
    setMode(authModalMode);
    setError("");
    setInfo("");
    setDevTokenVisible(false);
  }

  // Support opening directly from an emailed reset link: https://app/?reset_token=...
  useEffect(() => {
    if (typeof window === "undefined") return;
    const params = new URLSearchParams(window.location.search);
    const urlToken = params.get("reset_token");
    if (urlToken) {
      setResetToken(urlToken);
      setDevTokenVisible(false);
      setMode("reset");
      setAuthModalOpen(true);
      // Remove the sensitive reset token from the visible address bar / history immediately
      params.delete("reset_token");
      const cleanQuery = params.toString();
      const nextUrl = `${window.location.pathname}${cleanQuery ? `?${cleanQuery}` : ""}${window.location.hash}`;
      window.history.replaceState({}, document.title, nextUrl);
    }
  }, [setAuthModalOpen]);

  // Support Escape key to close modal when open
  useEffect(() => {
    if (!authModalOpen) return;
    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setAuthModalOpen(false);
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [authModalOpen, setAuthModalOpen]);

  if (!authModalOpen) return null;

  function switchMode(next: AuthMode) {
    setMode(next);
    setError("");
    setInfo("");
    if (next !== "reset") setDevTokenVisible(false);
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setInfo("");
    setLoading(true);
    try {
      if (mode === "forgot") {
        const res = await apiFetch<{ message: string; reset_token?: string; dev_mode?: boolean }>(
          "/api/auth/forgot-password",
          {
            method: "POST",
            body: JSON.stringify({ email }),
          }
        );
        // Only reveal/pre-fill a token when the backend explicitly signals local dev fallback mode
        if (res.dev_mode && res.reset_token) {
          setResetToken(res.reset_token);
          setDevTokenVisible(true);
          setInfo(res.message);
          setMode("reset");
        } else {
          setResetToken("");
          setDevTokenVisible(false);
          setInfo(res.message);
        }
        return;
      }

      if (mode === "reset") {
        const res = await apiFetch<{ reset: boolean; message: string }>("/api/auth/reset-password", {
          method: "POST",
          body: JSON.stringify({ token: resetToken.trim(), new_password: newPassword }),
        });
        setInfo(res.message);
        setPassword("");
        setNewPassword("");
        setResetToken("");
        setDevTokenVisible(false);
        setMode("login");
        return;
      }

      const path = mode === "login" ? "/api/auth/login" : "/api/auth/register";
      const body = mode === "login" ? { email, password } : { email, password, full_name: fullName };
      const res = await apiFetch<{ access_token: string; user: User }>(path, {
        method: "POST",
        body: JSON.stringify(body),
      });
      loginUser(res.access_token, res.user);
      setEmail("");
      setPassword("");
      setFullName("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  }

  const titleMap: Record<AuthMode, string> = {
    login: "Sign in to InsightIQ AI",
    register: "Create your account",
    forgot: "Reset your password",
    reset: "Set a new password",
  };

  const subtitleMap: Record<AuthMode, string> = {
    login: "Save your datasets, ML runs, and analyst conversations.",
    register: "Start analyzing datasets with AI in seconds.",
    forgot: "Enter your registered email to receive a single-use reset link (valid 15 minutes).",
    reset: "Choose a strong new password (minimum 12 characters).",
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/65 backdrop-blur-sm p-4">
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="auth-modal-title"
        className="w-full max-w-md rounded-2xl border border-gray-800 bg-[#111827] p-6 shadow-2xl"
      >
        <div className="flex items-center justify-between mb-5">
          <div>
            <h2 id="auth-modal-title" className="text-lg font-semibold text-white">{titleMap[mode]}</h2>
            <p className="text-xs text-gray-400 mt-0.5">{subtitleMap[mode]}</p>
          </div>
          <button
            type="button"
            onClick={() => setAuthModalOpen(false)}
            aria-label="Close dialog"
            className="rounded-lg p-1.5 text-gray-400 hover:bg-gray-800 hover:text-white"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          {mode === "register" && (
            <div>
              <label htmlFor="auth-fullname" className="block text-xs font-medium text-gray-300 mb-1">Full Name</label>
              <input
                id="auth-fullname"
                type="text"
                autoComplete="name"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Alex Rivera"
                className="w-full rounded-lg border border-gray-700 bg-gray-900 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
              />
            </div>
          )}

          {mode !== "reset" && (
            <div>
              <label htmlFor="auth-email" className="block text-xs font-medium text-gray-300 mb-1">Email</label>
              <input
                id="auth-email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@company.com"
                className="w-full rounded-lg border border-gray-700 bg-gray-900 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
              />
            </div>
          )}

          {(mode === "login" || mode === "register") && (
            <div>
              <div className="flex items-center justify-between mb-1">
                <label htmlFor="auth-password" className="block text-xs font-medium text-gray-300">Password</label>
                {mode === "login" && (
                  <button
                    type="button"
                    onClick={() => switchMode("forgot")}
                    className="text-[11px] text-indigo-400 hover:text-indigo-300"
                  >
                    Forgot password?
                  </button>
                )}
              </div>
              <input
                id="auth-password"
                type="password"
                autoComplete={mode === "register" ? "new-password" : "current-password"}
                required
                minLength={mode === "register" ? 12 : 1}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={mode === "register" ? "At least 12 characters" : "••••••••••••"}
                className="w-full rounded-lg border border-gray-700 bg-gray-900 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
              />
              {mode === "register" && (
                <p className="text-[11px] text-gray-500 mt-1">Minimum 12 characters required.</p>
              )}
            </div>
          )}

          {mode === "reset" && (
            <>
              {devTokenVisible && (
                <div>
                  <label htmlFor="auth-reset-token" className="block text-xs font-medium text-amber-300 mb-1">
                    Dev Mode Reset Token (hidden in production)
                  </label>
                  <input
                    id="auth-reset-token"
                    type="text"
                    autoComplete="off"
                    required
                    value={resetToken}
                    onChange={(e) => setResetToken(e.target.value)}
                    className="w-full rounded-lg border border-amber-500/40 bg-gray-900 px-3 py-2 text-xs font-mono text-white focus:border-amber-400 focus:outline-none"
                  />
                </div>
              )}
              <div>
                <label htmlFor="auth-new-password" className="block text-xs font-medium text-gray-300 mb-1">New Password</label>
                <input
                  id="auth-new-password"
                  type="password"
                  autoComplete="new-password"
                  required
                  minLength={12}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="At least 12 characters"
                  className="w-full rounded-lg border border-gray-700 bg-gray-900 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
                />
                <p className="text-[11px] text-gray-500 mt-1">
                  Minimum 12 characters. All previously issued reset links will be invalidated.
                </p>
              </div>
            </>
          )}

          {info && (
            <p
              role="status"
              className="rounded-lg bg-emerald-500/10 border border-emerald-500/30 px-3 py-2 text-xs text-emerald-300 flex items-start gap-2"
            >
              <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
              <span>{info}</span>
            </p>
          )}

          {error && (
            <p
              role="alert"
              className="rounded-lg bg-red-500/10 border border-red-500/30 px-3 py-2 text-xs text-red-300"
            >
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full flex items-center justify-center gap-2 rounded-lg bg-indigo-600 py-2.5 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-60 transition"
          >
            {loading && <Loader2 className="h-4 w-4 animate-spin" />}
            {mode === "login"
              ? "Sign In"
              : mode === "register"
              ? "Create Account"
              : mode === "forgot"
              ? "Send Reset Link"
              : "Update Password"}
          </button>
        </form>

        <p className="mt-4 text-center text-xs text-gray-400">
          {mode === "login" && (
            <>
              New to InsightIQ AI?{" "}
              <button
                type="button"
                onClick={() => switchMode("register")}
                className="text-indigo-400 hover:text-indigo-300 font-medium"
              >
                Create an account
              </button>
            </>
          )}
          {(mode === "register" || mode === "forgot" || mode === "reset") && (
            <>
              Remember your password?{" "}
              <button
                type="button"
                onClick={() => switchMode("login")}
                className="text-indigo-400 hover:text-indigo-300 font-medium"
              >
                Back to sign in
              </button>
            </>
          )}
        </p>
      </div>
    </div>
  );
}
