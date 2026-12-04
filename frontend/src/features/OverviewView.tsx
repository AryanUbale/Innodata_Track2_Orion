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
      color: "#0071E3",
      opacity: Math.max(0.55, 1 - idx * 0.05),
    }));

  const easyCount = data.difficulty_distribution["easy"] ?? 0;
  const medCount = data.difficulty_distribution["medium"] ?? 0;
  const hardCount = data.difficulty_distribution["hard"] ?? 0;

  return (
    <div className="flex flex-col gap-6">
      {/* 1. Executive KPI Strip */}
      <section aria-label="Executive benchmark telemetry" className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <article className="lab-surface rounded-[18px] p-6 flex flex-col justify-between gap-3">
          <div className="flex items-center justify-between">
            <span className="text-[12px] font-semibold text-[var(--text-secondary)]">
              Generated scenes
            </span>
            <Layers className="h-4 w-4 text-[var(--text-muted)]" />
          </div>
          <span className="text-[40px] leading-[44px] font-semibold tracking-[-0.03em] text-[var(--text-primary)] tabular-nums">
            {data.total_scenes}
          </span>
          <p className="text-xs text-[var(--text-muted)]">
            {data.total_datasets} dataset{data.total_datasets === 1 ? "" : "s"} in SQLite registry
          </p>
        </article>

        <article className="lab-surface rounded-[18px] p-6 flex flex-col justify-between gap-3">
          <div className="flex items-center justify-between">
            <span className="text-[12px] font-semibold text-[var(--text-secondary)]">
              Verified benchmark tasks
            </span>
            <ShieldCheck className="h-4 w-4 text-[var(--green-text)]" />
          </div>
          <span className="text-[40px] leading-[44px] font-semibold tracking-[-0.03em] text-[var(--green-text)] tabular-nums">
            {data.total_valid_tasks.toLocaleString()}
          </span>
          <p className="text-xs text-[var(--text-muted)]">
            {yieldPct}% accepted • {totalRejected} rejected by validator
          </p>
        </article>

        <article className="lab-surface rounded-[18px] p-6 flex flex-col justify-between gap-3">
          <div className="flex items-center justify-between">
            <span className="text-[12px] font-semibold text-[var(--text-secondary)]">
              Evaluated frontier models
            </span>
            <Cpu className="h-4 w-4 text-[var(--blue)]" />
          </div>
          <span className="text-[40px] leading-[44px] font-semibold tracking-[-0.03em] text-[var(--blue)] tabular-nums">
            {data.evaluated_models_real > 0 ? data.evaluated_models_real : "Not evaluated"}
          </span>
          <p className="text-xs text-[var(--text-muted)]">Live blinded API evaluations</p>
        </article>

        <article className="lab-surface rounded-[18px] p-6 flex flex-col justify-between gap-3">
          <div className="flex items-center justify-between">
            <span className="text-[12px] font-semibold text-[var(--text-secondary)]">
              Completed experiments
            </span>
            <Database className="h-4 w-4 text-[var(--text-muted)]" />
          </div>
          <span className="text-[40px] leading-[44px] font-semibold tracking-[-0.03em] text-[var(--text-primary)] tabular-nums">
            {data.completed_experiments_real}
          </span>
          <p className="text-xs text-[var(--text-muted)]">
            {data.completed_experiments_mock > 0
              ? `+ ${data.completed_experiments_mock} isolated demo run(s)`
              : "No demo runs mixed"}
          </p>
        </article>
      </section>

      {/* 2. Middle Analytics Row (7 / 5 split) */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-stretch">
        <LabCard className="lg:col-span-7 flex flex-col justify-between gap-4 rounded-[10px]">
          <SectionHeader
            title="Task Category Coverage"
            action={
              <button
                type="button"
                onClick={() => onNavigate("explorer")}
                className="inline-flex items-center gap-1 font-mono text-[12px] text-[var(--blue)] hover:underline"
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

        <LabCard className="lg:col-span-5 flex flex-col justify-between gap-5 rounded-[10px]">
          <SectionHeader title="Difficulty & Validation Audit" />

          {/* Difficulty Stratification */}
          <div className="flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-[var(--text-primary)]">Difficulty Stratification</span>
              <span className="font-mono text-[12px] text-[var(--text-muted)] tabular-nums">
                {data.total_valid_tasks} Tasks
              </span>
            </div>

            <SegmentedProportionBar
              ariaLabel="Difficulty stratification proportion bar"
              segments={[
                { label: "Easy", value: easyCount, color: "#34C759" },
                { label: "Medium", value: medCount, color: "#FF9F0A" },
                { label: "Hard", value: hardCount, color: "#FF3B30" },
              ]}
            />

            <div className="grid grid-cols-3 gap-2 pt-1">
              <div className="lab-well rounded-md p-2.5 flex flex-col gap-0.5">
                <div className="flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-xs bg-[var(--green)]" />
                  <span className="font-mono text-[11px] text-[var(--text-secondary)]">Easy</span>
                </div>
                <span className="font-mono text-[13px] font-medium text-[var(--green-text)] tabular-nums">
                  {easyCount}
                </span>
              </div>
              <div className="lab-well rounded-md p-2.5 flex flex-col gap-0.5">
                <div className="flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-xs bg-[var(--orange)]" />
                  <span className="font-mono text-[11px] text-[var(--text-secondary)]">Medium</span>
                </div>
                <span className="font-mono text-[13px] font-medium text-[var(--orange-text)] tabular-nums">
                  {medCount}
                </span>
              </div>
              <div className="lab-well rounded-md p-2.5 flex flex-col gap-0.5">
                <div className="flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-xs bg-[var(--red)]" />
                  <span className="font-mono text-[11px] text-[var(--text-secondary)]">Hard</span>
                </div>
                <span className="font-mono text-[13px] font-medium text-[var(--red-text)] tabular-nums">
                  {hardCount}
                </span>
              </div>
            </div>
          </div>

          {/* Validation Funnel */}
          <div className="pt-4 border-t border-[var(--hairline)] flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-[var(--text-primary)]">Validation Funnel</span>
              <span className="font-mono text-[11px] text-[var(--text-muted)] tabular-nums">{yieldPct}% Yield</span>
            </div>

            <SegmentedProportionBar
              ariaLabel="Validation funnel accepted vs rejected bar"
              segments={[
                { label: "Accepted", value: totalAccepted, color: "#34C759" },
                { label: "Rejected", value: totalRejected, color: "#FF3B30" },
              ]}
            />

            <p className="font-mono text-[12px] text-[var(--text-secondary)] tabular-nums lab-well rounded-md px-3 py-2">
              {totalGenerated} Generated {"-> "}
              <span className="text-[var(--green-text)]">{totalAccepted} Accepted ({yieldPct}%)</span>
              {" / "}
              <span className="text-[var(--red-text)]">{totalRejected} Rejected</span>
            </p>
          </div>
        </LabCard>
      </section>

      {/* 3. Recent Evaluation Experiments Table */}
      <LabCard className="rounded-[10px] flex flex-col gap-4">
        <SectionHeader
          title="Recent Evaluation Experiments"
          subtitle="Click any run row to inspect its structured summary trace"
          action={
            <button
              type="button"
              onClick={() => onNavigate("comparison")}
              className="inline-flex items-center gap-1 font-mono text-[12px] text-[var(--blue)] hover:underline"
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
                className="rounded-md bg-[var(--blue)] px-3.5 py-1.5 text-xs font-semibold text-white hover:opacity-90 transition"
              >
                Open Model Eval Lab
              </button>
            }
          />
        ) : (
          <div className="w-full overflow-x-auto rounded-[10px] border border-[var(--hairline)]">
            <table className="w-full text-left border-collapse">
              <thead className="bg-[var(--bg-1)] border-b border-[var(--hairline)]">
                <tr>
                  <th className="px-3 py-3 text-[11px] font-semibold text-[var(--text-secondary)]">Run ID</th>
                  <th className="px-3 py-3 text-[11px] font-semibold text-[var(--text-secondary)]">Model</th>
                  <th className="px-3 py-3 text-[11px] font-semibold text-[var(--text-secondary)]">Dataset</th>
                  <th className="px-3 py-3 text-[11px] font-semibold text-[var(--text-secondary)] text-right">Evaluated</th>
                  <th className="px-3 py-3 text-[11px] font-semibold text-[var(--text-secondary)]">Overall Accuracy</th>
                  <th className="px-3 py-3 text-[11px] font-semibold text-[var(--text-secondary)] text-right">Avg Latency</th>
                  <th className="px-3 py-3 text-[11px] font-semibold text-[var(--text-secondary)] text-right">Cost (USD)</th>
                  <th className="px-3 py-3 text-[11px] font-semibold text-[var(--text-secondary)] text-right">Mode</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--hairline)]">
                {data.recent_experiments.map((run) => {
                  const pct = (run.overall_accuracy * 100).toFixed(1);
                  const barColor =
                    run.overall_accuracy >= 0.8
                      ? "bg-[var(--green)]"
                      : run.overall_accuracy >= 0.6
                      ? "bg-[var(--blue)]"
                      : "bg-[var(--orange)]";
                  return (
                    <tr
                      key={run.config.run_id}
                      onClick={() => setTraceRun(run)}
                      className="cursor-pointer hover:bg-[var(--bg-3)] transition-colors duration-120"
                    >
                      <td className="px-3 py-3 font-mono text-[12px] text-[var(--text-primary)] tabular-nums whitespace-nowrap">
                        {run.config.run_id}
                      </td>
                      <td className="px-3 py-3 font-mono text-[12px] text-[var(--text-secondary)] whitespace-nowrap">
                        {run.config.provider}/{run.config.model_name}
                      </td>
                      <td className="px-3 py-3 font-mono text-[12px] text-[var(--text-secondary)] whitespace-nowrap">
                        {run.config.dataset_id}
                      </td>
                      <td className="px-3 py-3 font-mono text-[12px] text-[var(--text-primary)] text-right tabular-nums">
                        {run.evaluated_tasks}/{run.total_tasks}
                      </td>
                      <td className="px-3 py-3">
                        <div className="flex items-center gap-2">
                          <div className="w-16 h-1.5 bg-[var(--bg-1)] rounded-full overflow-hidden shrink-0">
                            <div className={`h-full rounded-full ${barColor}`} style={{ width: `${pct}%` }} />
                          </div>
                          <span
                            className={`font-mono text-[13px] font-medium tabular-nums ${
                              run.overall_accuracy >= 0.8 ? "text-[var(--green-text)]" : "text-[var(--text-primary)]"
                            }`}
                          >
                            {pct}%
                          </span>
                        </div>
                      </td>
                      <td className="px-3 py-3 font-mono text-[12px] text-[var(--text-secondary)] text-right tabular-nums whitespace-nowrap">
                        {run.avg_latency_ms.toLocaleString(undefined, { maximumFractionDigits: 0 })} ms
                      </td>
                      <td className="px-3 py-3 font-mono text-[12px] text-[var(--text-secondary)] text-right tabular-nums whitespace-nowrap">
                        {run.total_cost_usd != null ? `$${run.total_cost_usd.toFixed(4)}` : "N/A"}
                      </td>
                      <td className="px-3 py-3 text-right">
                        <StatusBadge variant={run.config.is_mock ? "warning" : "success"}>
                          {run.config.is_mock ? "Mock" : "Live"}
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
                  {traceRun.config.is_mock ? "Demo mock" : "Live evaluation"}
                </StatusBadge>
                <span className="text-[var(--text-strong)]">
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
                  className="inline-flex items-center gap-1.5 rounded-md bg-[var(--blue)] px-3 py-1.5 font-mono text-[12px] font-semibold text-white hover:opacity-90 transition"
                >
                  Inspect Predictions in Eval Lab <ArrowRight className="h-3 w-3" />
                </button>
              )}
            </div>
            <pre className="max-h-96 overflow-auto rounded-md border border-[var(--hairline)] bg-[var(--bg-1)] p-4 font-mono text-[12px] text-[var(--text-secondary)] leading-relaxed">
              {JSON.stringify(traceRun, null, 2)}
            </pre>
          </div>
        )}
      </LightboxModal>
    </div>
  );
}
