"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { ErrorBanner, ToastProvider, useToast } from "@/components/ui";
import { api, getApiBaseUrl } from "@/services/api";
import { BenchmarkExplorerView } from "@/features/BenchmarkExplorerView";
import { EvalLabView } from "@/features/EvalLabView";
import { HumanBaselineView } from "@/features/HumanBaselineView";
import { ImageInspectorView } from "@/features/ImageInspectorView";
import { RealValidationView } from "@/features/RealValidationView";
import { ModelComparisonView } from "@/features/ModelComparisonView";
import { OverviewView } from "@/features/OverviewView";
import { ResearchInsightsView } from "@/features/ResearchInsightsView";
import { SceneFactoryView } from "@/features/SceneFactoryView";
import { SettingsView } from "@/features/SettingsView";
import { DatasetSummary, EvalRunSummary, OverviewData } from "@/types/siteguard";

const VALID_TABS = new Set([
  "overview",
  "factory",
  "explorer",
  "inspector",
  "eval_lab",
  "comparison",
  "validation",
  "human",
  "insights",
  "settings",
]);

function parseHash(): { tab: string; runId: string | null } {
  const raw = window.location.hash.replace(/^#\/?/, "");
  const [tabPart, queryPart] = raw.split("?");
  const tab = VALID_TABS.has(tabPart) ? tabPart : "overview";
  const params = new URLSearchParams(queryPart || "");
  return { tab, runId: params.get("run") };
}

function DashboardWorkspace() {
  const { notify } = useToast();
  const [activeTab, setActiveTab] = useState<string>("overview");
  const [overview, setOverview] = useState<OverviewData | null>(null);
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [runs, setRuns] = useState<EvalRunSummary[]>([]);
  const [apiOnline, setApiOnline] = useState<boolean>(true);
  const [refreshing, setRefreshing] = useState<boolean>(false);
  const [lastSyncedAt, setLastSyncedAt] = useState<string | null>(null);
  const [selectedRunIdForLab, setSelectedRunIdForLab] = useState<string | null>(null);

  const refreshAll = useCallback(async (showToast = false) => {
    setRefreshing(true);
    try {
      const [ov, ds, evs] = await Promise.all([
        api.overview(),
        api.datasets(),
        api.evaluations(true),
      ]);
      setOverview(ov);
      setDatasets(ds);
      setRuns(evs);
      setApiOnline(true);
      const stamp = new Date().toTimeString().slice(0, 8);
      setLastSyncedAt(stamp);
      if (showToast) {
        notify(`Telemetry synced (${ov.total_valid_tasks} verified tasks)`, "success");
      }
    } catch {
      setApiOnline(false);
      if (showToast) {
        notify("Failed to reach the FastAPI backend. Check that it is running on port 8000.", "error");
      }
    } finally {
      setRefreshing(false);
    }
  }, [notify]);

  useEffect(() => {
    refreshAll(false);
  }, [refreshAll]);

  // Keep the active view in the URL so links are shareable and refresh-safe.
  useEffect(() => {
    function applyHash() {
      const { tab, runId } = parseHash();
      setActiveTab(tab);
      if (runId) setSelectedRunIdForLab(runId);
    }
    if (!window.location.hash) {
      window.history.replaceState(null, "", "#/overview");
    }
    applyHash();
    window.addEventListener("hashchange", applyHash);
    return () => window.removeEventListener("hashchange", applyHash);
  }, []);

  function navigate(tab: string, runId?: string | null) {
    setActiveTab(tab);
    if (runId) setSelectedRunIdForLab(runId);
    const query = runId ? `?run=${encodeURIComponent(runId)}` : "";
    const target = `#/${tab}${query}`;
    if (window.location.hash !== target) {
      window.location.hash = target;
    }
  }

  function handleInspectRun(runId: string) {
    navigate("eval_lab", runId);
  }

  return (
    <AppShell
      activeTab={activeTab}
      onSelectTab={(tab) => navigate(tab)}
      apiOnline={apiOnline}
      refreshing={refreshing}
      lastSyncedAt={lastSyncedAt}
      onRefresh={() => refreshAll(true)}
      totalTasks={overview?.total_valid_tasks}
      realRunsCount={overview?.completed_experiments_real}
    >
      {!apiOnline && (
        <div className="mb-6">
          <ErrorBanner
            message={`Cannot reach the FastAPI backend at ${getApiBaseUrl()}. Start it with: uvicorn app.main:app --reload`}
            onRetry={() => refreshAll(true)}
          />
        </div>
      )}

      {activeTab === "overview" && (
        <OverviewView data={overview} onNavigate={(tab) => navigate(tab)} onInspectRun={handleInspectRun} />
      )}
      {activeTab === "factory" && (
        <SceneFactoryView datasets={datasets} onRefresh={() => refreshAll(false)} />
      )}
      {activeTab === "explorer" && (
        <BenchmarkExplorerView datasets={datasets} onNavigate={(tab) => navigate(tab)} />
      )}
      {activeTab === "inspector" && <ImageInspectorView />}
      {activeTab === "eval_lab" && (
        <EvalLabView
          datasets={datasets}
          runs={runs}
          initialRunId={selectedRunIdForLab}
          onRefresh={() => refreshAll(false)}
          onSelectRun={(runId) => navigate("eval_lab", runId)}
        />
      )}
      {activeTab === "comparison" && (
        <ModelComparisonView runs={runs} onInspectRun={handleInspectRun} />
      )}
      {activeTab === "validation" && <RealValidationView onNavigate={(tab) => navigate(tab)} />}
      {activeTab === "human" && (
        <HumanBaselineView
          datasets={datasets}
          runs={runs}
          onRefresh={() => refreshAll(false)}
          onInspectRun={handleInspectRun}
        />
      )}
      {activeTab === "insights" && <ResearchInsightsView />}
      {activeTab === "settings" && <SettingsView />}
    </AppShell>
  );
}

export default function DashboardPage() {
  return (
    <ToastProvider>
      <DashboardWorkspace />
    </ToastProvider>
  );
}
