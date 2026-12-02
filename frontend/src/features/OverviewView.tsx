"use client";

import React, { useState } from "react";
import { ArrowRight, Cpu, Database, Layers, ShieldCheck } from "lucide-react";
import {
  EmptyState,
  HorizontalSvgBarChart,
  LabCard,
  LightboxModal,
  LoadingSkeleton,
  SectionHeader,
  SegmentedProportionBar,
  StatusBadge,
} from "@/components/ui";
import { EvalRunSummary, OverviewData } from "@/types/siteguard";

interface OverviewViewProps {
  data: OverviewData | null;
  onNavigate: (tab: string) => void;
  onInspectRun?: (runId: string) => void;
}

export function OverviewView({ data, onNavigate, onInspectRun }: OverviewViewProps) {
  const [traceRun, setTraceRun] = useState<EvalRunSummary | null>(null);

  if (!data) {
    return (
      <div className="space-y-6">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <LoadingSkeleton rows={1} />
          <LoadingSkeleton rows={1} />
          <LoadingSkeleton rows={1} />
          <LoadingSkeleton rows={1} />
        </div>
        <LoadingSkeleton rows={4} />
      </div>
    );
  }

  const totalAccepted = data.datasets.reduce((acc, d) => acc + d.accepted_tasks, 0) || data.total_valid_tasks;
  const totalRejected = data.datasets.reduce((acc, d) => acc + d.rejected_tasks, 0);
  const totalGenerated = totalAccepted + totalRejected;
  const yieldPct = totalGenerated > 0 ? ((totalAccepted / totalGenerated) * 100).toFixed(1) : "0.0";

  const categoryRows = Object.entries(data.category_distribution)
    .sort((a, b) => b[1] - a[1])
    .map(([k, v], idx) => ({
      label: k,
      value: v,
      color: "#38bdf8",
      opacity: Math.max(0.55, 1 - idx * 0.05),
    }));

  const easyCount = data.difficulty_distribution["easy"] ?? 0;
  const medCount = data.difficulty_distribution["medium"] ?? 0;
  const hardCount = data.difficulty_distribution["hard"] ?? 0;

  return (
    <div className="flex flex-col gap-6">
      {/* 1. Executive KPI Strip */}
      <section aria-label="Executive benchmark telemetry" className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <article className="lab-surface rounded-md p-4 flex flex-col justify-between gap-3">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#a1a1aa]">
              GENERATED SCENES
            </span>
            <Layers className="h-4 w-4 text-[#8b8b96]" />
          </div>
          <span className="font-mono text-[28px] leading-[34px] font-semibold tracking-tight text-zinc-100 tabular-nums">
            {data.total_scenes}
          </span>
          <p className="text-xs text-[#8b8b96]">
            {data.total_datasets} dataset{data.total_datasets === 1 ? "" : "s"} in SQLite registry
          </p>
        </article>

        <article className="lab-surface rounded-md p-4 flex flex-col justify-between gap-3">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#a1a1aa]">
              VERIFIED BENCHMARK TASKS
            </span>
            <ShieldCheck className="h-4 w-4 text-[#34d399]" />
          </div>
          <span className="font-mono text-[28px] leading-[34px] font-semibold tracking-tight text-[#34d399] tabular-nums">
            {data.total_valid_tasks}
          </span>
          <p className="text-xs text-[#8b8b96]">
            {yieldPct}% accepted • {totalRejected} rejected by validator
          </p>
        </article>

        <article className="lab-surface rounded-md p-4 flex flex-col justify-between gap-3">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#a1a1aa]">
              EVALUATED FRONTIER MODELS
            </span>
            <Cpu className="h-4 w-4 text-[#38bdf8]" />
          </div>
          <span className="font-mono text-[28px] leading-[34px] font-semibold tracking-tight text-[#38bdf8] tabular-nums">
            {data.evaluated_models_real > 0 ? data.evaluated_models_real : "Not evaluated"}
          </span>
          <p className="text-xs text-[#8b8b96]">Live blinded API evaluations</p>
        </article>

        <article className="lab-surface rounded-md p-4 flex flex-col justify-between gap-3">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#a1a1aa]">
              COMPLETED EXPERIMENTS
            </span>
            <Database className="h-4 w-4 text-[#8b8b96]" />
          </div>
          <span className="font-mono text-[28px] leading-[34px] font-semibold tracking-tight text-zinc-100 tabular-nums">
            {data.completed_experiments_real}
          </span>
          <p className="text-xs text-[#8b8b96]">
            {data.completed_experiments_mock > 0
              ? `+ ${data.completed_experiments_mock} isolated demo run(s)`
              : "No demo runs mixed"}
          </p>
        </article>
      </section>

      {/* 2. Middle Analytics Row (7 / 5 split) */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-stretch">
        <LabCard className="lg:col-span-7 flex flex-col justify-between gap-4 rounded-md">
          <SectionHeader
            title="Task Category Coverage"
            action={
              <button
                type="button"
                onClick={() => onNavigate("explorer")}
                className="inline-flex items-center gap-1 font-mono text-[11px] text-[#38bdf8] hover:underline"
              >
                Open Explorer <ArrowRight className="h-3 w-3" />
              </button>
            }
          />
          <HorizontalSvgBarChart
            rows={categoryRows}
            ariaLabel="Task Category Coverage horizontal bar chart"
            emptyText="No validated tasks generated yet. Build a dataset in Scene Factory."
          />
        </LabCard>

        <LabCard className="lg:col-span-5 flex flex-col justify-between gap-5 rounded-md">
          <SectionHeader title="Difficulty & Validation Audit" />

          {/* Difficulty Stratification */}
          <div className="flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-zinc-100">Difficulty Stratification</span>
              <span className="font-mono text-[11px] text-[#8b8b96] tabular-nums">
                {data.total_valid_tasks} Tasks
              </span>
            </div>

            <SegmentedProportionBar
              ariaLabel="Difficulty stratification proportion bar"
              segments={[
                { label: "EASY", value: easyCount, color: "#34d399" },
                { label: "MEDIUM", value: medCount, color: "#fbbf24" },
                { label: "HARD", value: hardCount, color: "#fb7185" },
              ]}
            />

            <div className="grid grid-cols-3 gap-2 pt-1">
              <div className="lab-well rounded p-2.5 flex flex-col gap-0.5">
                <div className="flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-xs bg-[#34d399]" />
                  <span className="font-mono text-[10px] text-[#a1a1aa]">EASY</span>
                </div>
                <span className="font-mono text-[13px] font-medium text-[#34d399] tabular-nums">
                  {easyCount}
                </span>
              </div>
              <div className="lab-well rounded p-2.5 flex flex-col gap-0.5">
                <div className="flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-xs bg-[#fbbf24]" />
                  <span className="font-mono text-[10px] text-[#a1a1aa]">MEDIUM</span>
                </div>
                <span className="font-mono text-[13px] font-medium text-[#fbbf24] tabular-nums">
                  {medCount}
                </span>
              </div>
              <div className="lab-well rounded p-2.5 flex flex-col gap-0.5">
                <div className="flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-xs bg-[#fb7185]" />
                  <span className="font-mono text-[10px] text-[#a1a1aa]">HARD</span>
                </div>
                <span className="font-mono text-[13px] font-medium text-[#fb7185] tabular-nums">
                  {hardCount}
                </span>
              </div>
            </div>
          </div>

          {/* Validation Funnel */}
          <div className="pt-4 border-t border-white/[0.06] flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-zinc-100">Validation Funnel</span>
              <span className="font-mono text-[10px] text-[#8b8b96] tabular-nums">{yieldPct}% Yield</span>
            </div>

            <SegmentedProportionBar
              ariaLabel="Validation funnel accepted vs rejected bar"
              segments={[
                { label: "Accepted", value: totalAccepted, color: "#34d399" },
                { label: "Rejected", value: totalRejected, color: "#fb7185" },
              ]}
            />

            <p className="font-mono text-[11px] text-[#a1a1aa] tabular-nums lab-well rounded px-3 py-2">
              {totalGenerated} Generated {"-> "}
              <span className="text-[#34d399]">{totalAccepted} Accepted ({yieldPct}%)</span>
              {" / "}
              <span className="text-[#fb7185]">{totalRejected} Rejected</span>
            </p>
          </div>
        </LabCard>
      </section>

      {/* 3. Recent Evaluation Experiments Table */}
      <LabCard className="rounded-md flex flex-col gap-4">
        <SectionHeader
          title="Recent Evaluation Experiments"
          subtitle="Click any run row to inspect its structured summary trace"
          action={
            <button
              type="button"
              onClick={() => onNavigate("comparison")}
              className="inline-flex items-center gap-1 font-mono text-[11px] text-[#38bdf8] hover:underline"
            >
              View Comparison <ArrowRight className="h-3 w-3" />
            </button>
          }
        />

        {data.recent_experiments.length === 0 ? (
          <EmptyState
            title="Not evaluated yet"
            description="Launch a blinded multimodal evaluation run in Model Eval Lab to populate real accuracy telemetry."
            action={
              <button
                type="button"
                onClick={() => onNavigate("eval_lab")}
                className="rounded bg-[#38bdf8] px-3.5 py-1.5 text-xs font-semibold text-[#09090b] hover:opacity-90 transition"
              >
                Open Model Eval Lab
              </button>
            }
          />
        ) : (
          <div className="w-full overflow-x-auto rounded-md border border-white/[0.08]">
            <table className="w-full text-left border-collapse">
              <thead className="bg-[#0d0f14] border-b border-white/[0.08]">
                <tr>
                  <th className="px-3 py-3 text-[10px] font-semibold uppercase tracking-wider text-[#a1a1aa]">Run ID</th>
                  <th className="px-3 py-3 text-[10px] font-semibold uppercase tracking-wider text-[#a1a1aa]">Model</th>
                  <th className="px-3 py-3 text-[10px] font-semibold uppercase tracking-wider text-[#a1a1aa]">Dataset</th>
                  <th className="px-3 py-3 text-[10px] font-semibold uppercase tracking-wider text-[#a1a1aa] text-right">Evaluated</th>
                  <th className="px-3 py-3 text-[10px] font-semibold uppercase tracking-wider text-[#a1a1aa]">Overall Accuracy</th>
                  <th className="px-3 py-3 text-[10px] font-semibold uppercase tracking-wider text-[#a1a1aa] text-right">Avg Latency</th>
                  <th className="px-3 py-3 text-[10px] font-semibold uppercase tracking-wider text-[#a1a1aa] text-right">Cost (USD)</th>
                  <th className="px-3 py-3 text-[10px] font-semibold uppercase tracking-wider text-[#a1a1aa] text-right">Mode</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.06]">
                {data.recent_experiments.map((run) => {
                  const pct = (run.overall_accuracy * 100).toFixed(1);
                  const barColor =
                    run.overall_accuracy >= 0.8
                      ? "bg-[#34d399]"
                      : run.overall_accuracy >= 0.6
                      ? "bg-[#38bdf8]"
                      : "bg-[#fbbf24]";
                  return (
                    <tr
                      key={run.config.run_id}
                      onClick={() => setTraceRun(run)}
                      className="cursor-pointer hover:bg-[#181c26] transition-colors duration-120"
                    >
                      <td className="px-3 py-3 font-mono text-[11px] text-zinc-100 tabular-nums whitespace-nowrap">
                        {run.config.run_id}
                      </td>
                      <td className="px-3 py-3 font-mono text-[11px] text-[#a1a1aa] whitespace-nowrap">
                        {run.config.provider}/{run.config.model_name}
                      </td>
                      <td className="px-3 py-3 font-mono text-[11px] text-[#a1a1aa] whitespace-nowrap">
                        {run.config.dataset_id}
                      </td>
                      <td className="px-3 py-3 font-mono text-[11px] text-zinc-100 text-right tabular-nums">
                        {run.evaluated_tasks}/{run.total_tasks}
                      </td>
                      <td className="px-3 py-3">
                        <div className="flex items-center gap-2">
                          <div className="w-16 h-1.5 bg-[#0d0f14] rounded-full overflow-hidden shrink-0">
                            <div className={`h-full rounded-full ${barColor}`} style={{ width: `${pct}%` }} />
                          </div>
                          <span
                            className={`font-mono text-[13px] font-medium tabular-nums ${
                              run.overall_accuracy >= 0.8 ? "text-[#34d399]" : "text-zinc-100"
                            }`}
                          >
                            {pct}%
                          </span>
                        </div>
                      </td>
                      <td className="px-3 py-3 font-mono text-[11px] text-[#a1a1aa] text-right tabular-nums whitespace-nowrap">
                        {run.avg_latency_ms.toLocaleString(undefined, { maximumFractionDigits: 0 })} ms
                      </td>
                      <td className="px-3 py-3 font-mono text-[11px] text-[#a1a1aa] text-right tabular-nums whitespace-nowrap">
                        {run.total_cost_usd != null ? `$${run.total_cost_usd.toFixed(4)}` : "N/A"}
                      </td>
                      <td className="px-3 py-3 text-right">
                        <StatusBadge variant={run.config.is_mock ? "warning" : "success"}>
                          {run.config.is_mock ? "MOCK" : "LIVE"}
                        </StatusBadge>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </LabCard>

      {/* Experiment Trace Modal */}
      <LightboxModal
        open={Boolean(traceRun)}
        title={traceRun ? `Experiment Trace — ${traceRun.config.run_id}` : ""}
        onClose={() => setTraceRun(null)}
      >
        {traceRun && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <div className="flex items-center gap-2 font-mono">
                <StatusBadge variant={traceRun.config.is_mock ? "warning" : "success"}>
                  {traceRun.config.is_mock ? "DEMO MOCK" : "LIVE EVALUATION"}
                </StatusBadge>
                <span className="text-zinc-300">
                  {traceRun.config.provider}/{traceRun.config.model_name}
                </span>
              </div>
              {onInspectRun && (
                <button
                  type="button"
                  onClick={() => {
                    const id = traceRun.config.run_id;
                    setTraceRun(null);
                    onInspectRun(id);
                  }}
                  className="inline-flex items-center gap-1.5 rounded bg-[#38bdf8] px-3 py-1.5 font-mono text-[11px] font-semibold text-[#09090b] hover:opacity-90 transition"
                >
                  Inspect Predictions in Eval Lab <ArrowRight className="h-3 w-3" />
                </button>
              )}
            </div>
            <pre className="max-h-96 overflow-auto rounded border border-white/[0.08] bg-[#0d0f14] p-4 font-mono text-[11px] text-[#a1a1aa] leading-relaxed">
              {JSON.stringify(traceRun, null, 2)}
            </pre>
          </div>
        )}
      </LightboxModal>
    </div>
  );
}
