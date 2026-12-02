"use client";

import React from "react";
import { MetricBarList } from "@/components/MetricBar";
import { OverviewData } from "@/types/siteguard";

export function OverviewView({ data, onNavigate }: { data: OverviewData | null; onNavigate: (tab: string) => void }) {
  if (!data) {
    return <div className="text-sm text-slate-400">Loading benchmark telemetry...</div>;
  }

  const maxCat = Math.max(1, ...Object.values(data.category_distribution));
  const maxDiff = Math.max(1, ...Object.values(data.difficulty_distribution));

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard label="Generated Scenes" value={String(data.total_scenes)} sub={`${data.total_datasets} dataset(s)`} />
        <StatCard label="Verified Benchmark Tasks" value={String(data.total_valid_tasks)} sub="Passed independent checks" accent="text-emerald-400" />
        <StatCard
          label="Evaluated Frontier Models"
          value={data.evaluated_models_real > 0 ? String(data.evaluated_models_real) : "Not evaluated"}
          sub="Live API evaluations"
          accent="text-sky-400"
        />
        <StatCard
          label="Completed Experiments"
          value={String(data.completed_experiments_real)}
          sub={data.completed_experiments_mock > 0 ? `+ ${data.completed_experiments_mock} demo run(s)` : "No demo runs mixed"}
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <section className="rounded-xl border border-slate-800 bg-[#0f1623] p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold tracking-wide uppercase text-slate-300">Task Category Coverage</h2>
            <button onClick={() => onNavigate("explorer")} className="text-xs text-sky-400 hover:underline">
              Open Explorer
            </button>
          </div>
          <MetricBarList
            items={Object.entries(data.category_distribution).map(([k, v]) => ({
              label: k.replaceAll("_", " "),
              value: v,
              max: maxCat,
              colorClass: "bg-sky-500",
            }))}
          />
        </section>

        <section className="rounded-xl border border-slate-800 bg-[#0f1623] p-5 space-y-4">
          <h2 className="text-sm font-semibold tracking-wide uppercase text-slate-300">Difficulty Stratification</h2>
          <MetricBarList
            items={Object.entries(data.difficulty_distribution).map(([k, v]) => ({
              label: k.toUpperCase(),
              value: v,
              max: maxDiff,
              colorClass: k === "hard" ? "bg-rose-500" : k === "medium" ? "bg-amber-500" : "bg-emerald-500",
            }))}
          />
          <div className="pt-2 border-t border-slate-800/80">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">Recent Runs</h3>
            {data.recent_experiments.length === 0 ? (
              <p className="text-xs text-slate-500">Not evaluated yet. Launch an experiment in Model Evaluation Lab.</p>
            ) : (
              <div className="space-y-2">
                {data.recent_experiments.slice(0, 4).map((run) => (
                  <div key={run.config.run_id} className="flex items-center justify-between rounded-lg bg-slate-900/70 px-3 py-2 text-xs border border-slate-800">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-slate-200">{run.config.provider}/{run.config.model_name}</span>
                      {run.config.is_mock && (
                        <span className="rounded bg-amber-500/20 text-amber-300 px-1.5 py-0.5 text-[10px] font-mono">DEMO MOCK</span>
                      )}
                    </div>
                    <span className="font-mono text-emerald-400">{(run.overall_accuracy * 100).toFixed(1)}% ({run.evaluated_tasks})</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}

function StatCard({ label, value, sub, accent = "text-slate-100" }: { label: string; value: string; sub: string; accent?: string }) {
  return (
    <div className="rounded-xl border border-slate-800 bg-[#0f1623] p-5">
      <p className="text-xs uppercase tracking-wider text-slate-400">{label}</p>
      <p className={`mt-2 text-2xl font-semibold font-mono ${accent}`}>{value}</p>
      <p className="mt-1 text-xs text-slate-500">{sub}</p>
    </div>
  );
}
