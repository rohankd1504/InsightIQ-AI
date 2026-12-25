"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiFetch, getToken, setToken } from "@/lib/api";
import type { AISettings, Dataset, User } from "@/lib/types";

export type AuthModalMode = "login" | "register";

interface AppContextValue {
  user: User | null;
  datasets: Dataset[];
  activeDataset: Dataset | null;
  setActiveDatasetId: (id: string) => void;
  refreshDatasets: (selectId?: string) => Promise<void>;
  loadingDatasets: boolean;
  aiSettings: AISettings;
  setAiSettings: (next: AISettings) => void;
  loginUser: (token: string, user: User) => void;
  logoutUser: () => void;
  authModalOpen: boolean;
  setAuthModalOpen: (open: boolean) => void;
  authModalMode: AuthModalMode;
  authModalNonce: number;
  openAuthModal: (mode?: AuthModalMode) => void;
  backendHealthy: boolean | null;
  dbBackend: string;
}

const defaultAI: AISettings = { provider: "builtin", apiKey: "", cloudflareAccountId: "", model: "" };

const AppContext = createContext<AppContextValue | undefined>(undefined);

export function DatasetProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [activeDatasetId, setActiveIdState] = useState<string | null>(null);
  const [loadingDatasets, setLoadingDatasets] = useState(true);
  const [aiSettings, setAiSettingsState] = useState<AISettings>(defaultAI);
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [authModalMode, setAuthModalMode] = useState<AuthModalMode>("login");
  const [authModalNonce, setAuthModalNonce] = useState(0);
  const [backendHealthy, setBackendHealthy] = useState<boolean | null>(null);
  const [dbBackend, setDbBackend] = useState<string>("unknown");

  const openAuthModal = useCallback((mode: AuthModalMode = "login") => {
    setAuthModalMode(mode);
    setAuthModalNonce((n) => n + 1);
    setAuthModalOpen(true);
  }, []);

  const setActiveDatasetId = useCallback((id: string) => {
    setActiveIdState(id);
    if (typeof window !== "undefined") {
      localStorage.setItem("insightiq_active_dataset", id);
    }
  }, []);

  const setAiSettings = useCallback((next: AISettings) => {
    setAiSettingsState(next);
    if (typeof window !== "undefined") {
      localStorage.setItem("insightiq_ai_settings", JSON.stringify(next));
    }
  }, []);

  const refreshDatasets = useCallback(
    async (selectId?: string) => {
      setLoadingDatasets(true);
      try {
        const list = await apiFetch<Dataset[]>("/api/datasets");
        setDatasets(list);
        if (selectId && list.some((d) => d.id === selectId)) {
          setActiveDatasetId(selectId);
        } else {
          const saved = typeof window !== "undefined" ? localStorage.getItem("insightiq_active_dataset") : null;
          if (saved && list.some((d) => d.id === saved)) {
            setActiveIdState(saved);
          } else if (list.length > 0) {
            setActiveDatasetId(list[0].id);
          } else {
            setActiveIdState(null);
          }
        }
      } catch {
        setDatasets([]);
      } finally {
        setLoadingDatasets(false);
      }
    },
    [setActiveDatasetId]
  );

  useEffect(() => {
    if (typeof window !== "undefined") {
      const savedAI = localStorage.getItem("insightiq_ai_settings");
      if (savedAI) {
        try {
          setAiSettingsState(JSON.parse(savedAI));
        } catch {
          // ignore
        }
      }
    }

    apiFetch<{
      status: string;
      database_backend: string;
      database?: { connected: boolean; backend: string; driver?: string; error?: string | null };
    }>("/api/health")
      .then((h) => {
        const dbConnected = h.database ? h.database.connected : h.status === "ok";
        const realBackend = dbConnected ? h.database?.backend || h.database_backend : "disconnected";
        setBackendHealthy(dbConnected);
        setDbBackend(realBackend);
      })
      .catch(() => {
        setBackendHealthy(false);
        setDbBackend("offline");
      });

    const tok = getToken();
    if (tok) {
      apiFetch<User>("/api/auth/me")
        .then((u) => setUser(u))
        .catch(() => setToken(null));
    }

    refreshDatasets();
  }, [refreshDatasets]);

  const loginUser = useCallback(
    (token: string, u: User) => {
      setToken(token);
      setUser(u);
      setAuthModalOpen(false);
      refreshDatasets(activeDatasetId ?? undefined);
    },
    [refreshDatasets, activeDatasetId]
  );

  const logoutUser = useCallback(() => {
    setToken(null);
    setUser(null);
    refreshDatasets();
  }, [refreshDatasets]);

  const activeDataset = datasets.find((d) => d.id === activeDatasetId) || null;

  return (
    <AppContext.Provider
      value={{
        user,
        datasets,
        activeDataset,
        setActiveDatasetId,
        refreshDatasets,
        loadingDatasets,
        aiSettings,
        setAiSettings,
        loginUser,
        logoutUser,
        authModalOpen,
        setAuthModalOpen,
        authModalMode,
        authModalNonce,
        openAuthModal,
        backendHealthy,
        dbBackend,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp must be used inside DatasetProvider");
  return ctx;
}
