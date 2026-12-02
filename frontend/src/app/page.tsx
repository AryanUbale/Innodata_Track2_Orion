"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  Cpu,
  Eye,
  Factory,
  FileText,
  Settings,
  ShieldCheck,
} from "lucide-react";
import { api } from "@/services/api";
import { BenchmarkExplorerView } from "@/features/BenchmarkExplorerView";
import { EvalLabView } from "@/features/EvalLabView";
import { ModelComparisonView } from "@/features/ModelComparisonView";
import { OverviewView } from "@/features/OverviewView";
import { ResearchInsightsView } from "@/features/ResearchInsightsView";
import { SceneFactoryView } from "@/features/SceneFactoryView";
import { SettingsView } from "@/features/SettingsView";
import { DatasetSummary, EvalRunSummary, OverviewData } from "@/types/siteguard";

const NAV_ITEMS = [
  { id: "overview", label: "Overview", icon: Activity },
  { id: "factory", label: "Scene Factory", icon: Factory },
  { id: "explorer", label: "Benchmark Explorer", icon: Eye },
  { id: "eval_lab", label: "Model Eval Lab", icon: Cpu },
  { id: "comparison", label: "Model Comparison", icon: BarChart3 },
  { id: "insights", label: "Research Insights", icon: FileText },
  { id: "settings", label: "System Settings", icon: Settings },
] as const;

export default function DashboardPage() {
  const [activeTab, setActiveTab] = useState<string>("overview");
  const [overview, setOverview] = useState<OverviewData | null>(null);
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [runs, setRuns] = useState<EvalRunSummary[]>([]);
  const [apiOnline, setApiOnline] = useState<boolean>(true);

  const refreshAll = useCallback(async () => {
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
    }
  }, []);

  useEffect(() => {
    refreshAll();
  }, [refreshAll]);

  return (
    <div className="min-h-screen flex flex-col md:flex-row bg-[#080c14] text-slate-100">
      <aside className="w-full md:w-64 shrink-0 border-b md:border-b-0 md:border-r border-slate-800/90 bg-[#0b101b] p-4 flex flex-col">
        <div className="flex items-center gap-2.5 px-2 py-3 border-b border-slate-800/80 mb-4">
          <div className="h-8 w-8 rounded-lg bg-sky-500/15 border border-sky-500/40 flex items-center justify-center">
            <ShieldCheck className="h-4 w-4 text-sky-400" />
          </div>
          <div>
            <div className="text-sm font-bold tracking-wide text-slate-100">SITEGUARD AI</div>
            <div className="text-[10px] font-mono text-slate-400">Visual Benchmark Lab</div>
          </div>
        </div>

        <nav className="space-y-1 flex-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setActiveTab(item.id)}
                className={`w-full flex items-center gap-2.5 rounded-lg px-3 py-2.5 text-xs font-medium transition ${
                  active
                    ? "bg-sky-500/15 text-sky-300 border border-sky-500/30"
                    : "text-slate-400 hover:bg-slate-900 hover:text-slate-200 border border-transparent"
                }`}
              >
                <Icon className="h-4 w-4" />
                {item.label}
              </button>
            );
          })}
        </nav>

        <div className="mt-4 pt-3 border-t border-slate-800/80 px-2 text-[11px] font-mono">
          <div className="flex items-center gap-2">
            <span className={`h-2 w-2 rounded-full ${apiOnline ? "bg-emerald-400" : "bg-rose-500"}`} />
            <span className="text-slate-400">{apiOnline ? "FastAPI Connected" : "Backend Offline"}</span>
          </div>
          <p className="mt-1 text-[10px] text-slate-500">Testing What AI Actually Sees.</p>
        </div>
      </aside>

      <main className="flex-1 p-5 md:p-8 overflow-y-auto">
        <header className="mb-6 flex flex-wrap items-center justify-between gap-4 border-b border-slate-800/80 pb-4">
          <div>
            <h1 className="text-lg font-semibold text-slate-100">
              {NAV_ITEMS.find((n) => n.id === activeTab)?.label}
            </h1>
            <p className="text-xs text-slate-400">
              Synthetic Industrial Visual Intelligence Benchmark • InnoData Track 2
            </p>
          </div>
          <button
            onClick={refreshAll}
            className="rounded-lg border border-slate-700 bg-slate-900 hover:bg-slate-800 px-3 py-1.5 text-xs font-mono text-slate-300"
          >
            Refresh Telemetry
          </button>
        </header>

        {!apiOnline && (
          <div className="mb-6 rounded-xl border border-rose-800/70 bg-rose-950/30 p-4 text-xs text-rose-200 font-mono">
            Cannot reach FastAPI backend at http://127.0.0.1:8000. Start it with: uvicorn app.main:app --reload
          </div>
        )}

        {activeTab === "overview" && <OverviewView data={overview} onNavigate={setActiveTab} />}
        {activeTab === "factory" && <SceneFactoryView datasets={datasets} onRefresh={refreshAll} />}
        {activeTab === "explorer" && <BenchmarkExplorerView datasets={datasets} />}
        {activeTab === "eval_lab" && <EvalLabView datasets={datasets} runs={runs} onRefresh={refreshAll} />}
        {activeTab === "comparison" && <ModelComparisonView runs={runs} />}
        {activeTab === "insights" && <ResearchInsightsView />}
        {activeTab === "settings" && <SettingsView />}
      </main>
    </div>
  );
}
