"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { ErrorBanner } from "@/components/ui";
import { api } from "@/services/api";
import { BenchmarkExplorerView } from "@/features/BenchmarkExplorerView";
import { EvalLabView } from "@/features/EvalLabView";
import { ModelComparisonView } from "@/features/ModelComparisonView";
import { OverviewView } from "@/features/OverviewView";
import { ResearchInsightsView } from "@/features/ResearchInsightsView";
import { SceneFactoryView } from "@/features/SceneFactoryView";
import { SettingsView } from "@/features/SettingsView";
import { DatasetSummary, EvalRunSummary, OverviewData } from "@/types/siteguard";

export default function DashboardPage() {
  const [activeTab, setActiveTab] = useState<string>("overview");
  const [overview, setOverview] = useState<OverviewData | null>(null);
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [runs, setRuns] = useState<EvalRunSummary[]>([]);
  const [apiOnline, setApiOnline] = useState<boolean>(true);
  const [refreshing, setRefreshing] = useState<boolean>(false);

  const refreshAll = useCallback(async () => {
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
    } catch {
      setApiOnline(false);
    } finally {
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    refreshAll();
  }, [refreshAll]);

  return (
    <AppShell
      activeTab={activeTab}
      onSelectTab={setActiveTab}
      apiOnline={apiOnline}
      refreshing={refreshing}
      onRefresh={refreshAll}
      totalTasks={overview?.total_valid_tasks}
      realRunsCount={overview?.completed_experiments_real}
    >
      {!apiOnline && (
        <div className="mb-6">
          <ErrorBanner
            message="Cannot reach FastAPI backend at http://127.0.0.1:8000. Start it with: uvicorn app.main:app --reload"
            onRetry={refreshAll}
          />
        </div>
      )}

      {activeTab === "overview" && <OverviewView data={overview} onNavigate={setActiveTab} />}
      {activeTab === "factory" && <SceneFactoryView datasets={datasets} onRefresh={refreshAll} />}
      {activeTab === "explorer" && <BenchmarkExplorerView datasets={datasets} />}
      {activeTab === "eval_lab" && <EvalLabView datasets={datasets} runs={runs} onRefresh={refreshAll} />}
      {activeTab === "comparison" && <ModelComparisonView runs={runs} />}
      {activeTab === "insights" && <ResearchInsightsView />}
      {activeTab === "settings" && <SettingsView />}
    </AppShell>
  );
}
