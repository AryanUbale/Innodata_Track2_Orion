"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { ErrorBanner, ToastProvider, useToast } from "@/components/ui";
import { api } from "@/services/api";
import { BenchmarkExplorerView } from "@/features/BenchmarkExplorerView";
import { EvalLabView } from "@/features/EvalLabView";
import { ModelComparisonView } from "@/features/ModelComparisonView";
import { OverviewView } from "@/features/OverviewView";
import { ResearchInsightsView } from "@/features/ResearchInsightsView";
import { SceneFactoryView } from "@/features/SceneFactoryView";
import { SettingsView } from "@/features/SettingsView";
import { DatasetSummary, EvalRunSummary, OverviewData } from "@/types/siteguard";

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
        notify("Failed to reach FastAPI backend at http://127.0.0.1:8000", "error");
      }
    } finally {
      setRefreshing(false);
    }
  }, [notify]);

  useEffect(() => {
    refreshAll(false);
  }, [refreshAll]);

  function handleInspectRun(runId: string) {
    setSelectedRunIdForLab(runId);
    setActiveTab("eval_lab");
  }

  return (
    <AppShell
      activeTab={activeTab}
      onSelectTab={setActiveTab}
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
            message="Cannot reach FastAPI backend at http://127.0.0.1:8000. Start it with: uvicorn app.main:app --reload"
            onRetry={() => refreshAll(true)}
          />
        </div>
      )}

      {activeTab === "overview" && (
        <OverviewView data={overview} onNavigate={setActiveTab} onInspectRun={handleInspectRun} />
      )}
      {activeTab === "factory" && (
        <SceneFactoryView datasets={datasets} onRefresh={() => refreshAll(false)} />
      )}
      {activeTab === "explorer" && (
        <BenchmarkExplorerView datasets={datasets} onNavigate={setActiveTab} />
      )}
      {activeTab === "eval_lab" && (
        <EvalLabView
          datasets={datasets}
          runs={runs}
          initialRunId={selectedRunIdForLab}
          onRefresh={() => refreshAll(false)}
        />
      )}
      {activeTab === "comparison" && (
        <ModelComparisonView runs={runs} onInspectRun={handleInspectRun} />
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
