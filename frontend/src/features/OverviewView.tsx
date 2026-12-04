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
      label: k.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase()),
      value: v,
      color: "#5B3DF5",
      opacity: Math.max(0.55, 1 - idx * 0.05),
    }));

  const bestRun = data.recent_experiments
    .filter((r) => !r.config.is_mock && !r.config.blind && !r.config.perturbation && r.evaluated_tasks > 0)
    .sort((a, b) => b.overall_accuracy - a.overall_accuracy)[0];

  const easyCount = data.difficulty_distribution["easy"] ?? 0;
  const medCount = data.difficulty_distribution["medium"] ?? 0;
  const hardCount = data.difficulty_distribution["hard"] ?? 0;

  return (
    <div className="flex flex-col gap-6">
      {/* 1. Bento: headline numbers */}
      <section aria-label="Benchmark at a glance" className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-12 gap-4">
        {/* Hero: verified tasks */}
        <article className="ink-surface relative overflow-hidden rounded-[24px] border border-white/[0.08] shadow-[var(--shadow-card)] p-7 sm:col-span-2 lg:col-span-6 lg:row-span-2 flex flex-col justify-between min-h-[300px]">
          <div className="pointer-events-none absolute -right-16 -top-16 h-64 w-64 rounded-full bg-[var(--lime)] opacity-15 blur-3xl" />
          <div className="pointer-events-none absolute -bottom-20 left-24 h-56 w-56 rounded-full bg-[var(--red)] opacity-15 blur-3xl" />
          <div className="relative flex items-center justify-between">
            <span className="eyebrow text-[#d2ff5c]">Verified benchmark</span>
            <div className="h-8 w-8 rounded-xl bg-white/[0.08] border border-white/[0.08] flex items-center justify-center">
              <ShieldCheck className="h-4 w-4 text-[var(--lime)]" />
            </div>
          </div>
          <div className="relative">
            <div className="font-display text-[88px] sm:text-[108px] leading-[0.9] font-extrabold tracking-[-0.05em] text-[#ccff4d] tabular-nums">
              {data.total_valid_tasks.toLocaleString()}
            </div>
            <p className="mt-3 max-w-md text-[16px] leading-snug text-[var(--text-strong)]">
              questions with answers proven by an independent checker, never by the model being tested.
            </p>
          </div>
          <div className="relative flex flex-wrap gap-2">
            <span className="rounded-full bg-white/[0.08] border border-white/[0.08] px-3 py-1 text-[13px] text-[var(--text-primary)]">{yieldPct}% accepted</span>
            <span className="rounded-full bg-white/[0.08] border border-white/[0.08] px-3 py-1 text-[13px] text-[var(--text-primary)]">{totalRejected} rejected</span>
            <span className="rounded-full bg-white/[0.08] border border-white/[0.08] px-3 py-1 text-[13px] text-[var(--text-primary)]">{totalGenerated} generated</span>
          </div>
        </article>

        {/* Soft Lime: scenes */}
        <article
          className="relative overflow-hidden rounded-[24px] border p-6 lg:col-span-3 flex flex-col justify-between min-h-[142px] text-[#111113] shadow-[var(--shadow-card)]"
          style={{
            background: "linear-gradient(145deg, var(--surface-lime-from), var(--surface-lime-to))",
            borderColor: "var(--border-lime)",
          }}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="eyebrow text-[#2b3b09]">Generated scenes</span>
            <span className="h-7 w-7 rounded-lg bg-[var(--lime)] border border-black/[0.08] flex items-center justify-center text-[#111113]">
              <Layers className="h-3.5 w-3.5" />
            </span>
          </div>
          <div>
            <div className="font-display text-[50px] leading-none font-extrabold tracking-[-0.04em] text-[#172104] tabular-nums">
              {data.total_scenes}
            </div>
            <p className="mt-1.5 text-[13px] text-[#3a4a16]">
              across {data.total_datasets} dataset{data.total_datasets === 1 ? "" : "s"}
            </p>
          </div>
        </article>

        {/* Soft Rose: best accuracy */}
        <article
          className="relative overflow-hidden rounded-[24px] border p-6 lg:col-span-3 flex flex-col justify-between min-h-[142px] shadow-[var(--shadow-card)]"
          style={{
            background: "linear-gradient(145deg, var(--surface-pink-from), var(--surface-pink-to))",
            borderColor: "var(--border-pink)",
          }}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="eyebrow text-[#7d1144]">Best model accuracy</span>
            <span className="h-7 w-7 rounded-lg bg-[var(--red)] flex items-center justify-center text-white shadow-xs">
              <Cpu className="h-3.5 w-3.5" />
            </span>
          </div>
          <div>
            <div className="font-display text-[50px] leading-none font-extrabold tracking-[-0.04em] text-[var(--red-text)] tabular-nums">
              {bestRun ? `${(bestRun.overall_accuracy * 100).toFixed(1)}%` : "—"}
            </div>
            <p className="mt-1.5 truncate text-[13px] text-[#6d3250]">
              {bestRun ? bestRun.config.model_name : "No live runs yet"}
            </p>
          </div>
        </article>

        {/* Paper: models */}
        <article className="lab-surface relative overflow-hidden rounded-[24px] p-6 lg:col-span-3 flex flex-col justify-between min-h-[142px]">
          <div className="flex items-center justify-between gap-2">
            <span className="eyebrow text-[var(--text-muted)]">Frontier models</span>
            <span className="h-7 w-7 rounded-lg bg-[var(--blue)]/10 border border-[var(--blue)]/15 flex items-center justify-center">
              <span className="h-2.5 w-2.5 rounded-full bg-[var(--blue)] shadow-[0_0_10px_var(--blue)]" />
            </span>
          </div>
          <div>
            <div className="font-display text-[50px] leading-none font-extrabold tracking-[-0.04em] text-[var(--blue)] tabular-nums">
              {data.evaluated_models_real}
            </div>
            <p className="mt-1.5 text-[13px] text-[var(--text-secondary)]">evaluated blind, live API</p>
          </div>
        </article>

        {/* Warm Paper: experiments */}
        <article className="lab-surface relative overflow-hidden rounded-[24px] p-6 lg:col-span-3 flex flex-col justify-between min-h-[142px]">
          <div className="flex items-center justify-between gap-2">
            <span className="eyebrow text-[var(--text-muted)]">Experiments</span>
            <span className="h-7 w-7 rounded-lg bg-[var(--bg-1)] border border-[var(--hairline)] flex items-center justify-center text-[var(--text-secondary)]">
              <Database className="h-3.5 w-3.5" />
            </span>
          </div>
          <div>
            <div className="font-display text-[50px] leading-none font-extrabold tracking-[-0.04em] text-[var(--text-primary)] tabular-nums">
              {data.completed_experiments_real}
            </div>
            <p className="mt-1.5 text-[13px] text-[var(--text-secondary)]">
              {data.completed_experiments_mock > 0 ? `+ ${data.completed_experiments_mock} demo run(s)` : "image · blind · CCTV"}
            </p>
          </div>
        </article>
      </section>

      {/* 2. Middle Analytics Row (7 / 5 split) */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-stretch">
        <LabCard className="lg:col-span-7 flex flex-col justify-between gap-4">
          <SectionHeader
            title="Task Category Coverage"
            action={
              <button
                type="button"
                onClick={() => onNavigate("explorer")}
                className="inline-flex items-center gap-1 font-mono text-[12px] font-medium text-[var(--blue)] hover:underline"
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

        <LabCard className="lg:col-span-5 flex flex-col justify-between gap-5">
          <SectionHeader title="Difficulty & Validation Audit" />

          {/* Difficulty Stratification */}
          <div className="flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <span className="text-[13px] font-medium text-[var(--text-primary)]">Difficulty Stratification</span>
              <span className="font-mono text-[12px] text-[var(--text-muted)] tabular-nums">
                {data.total_valid_tasks} Tasks
              </span>
            </div>

            <SegmentedProportionBar
              ariaLabel="Difficulty stratification proportion bar"
              segments={[
                { label: "Easy", value: easyCount, color: "#22D36B" },
                { label: "Medium", value: medCount, color: "#FF7A1A" },
                { label: "Hard", value: hardCount, color: "#FF2E88" },
              ]}
            />

            <div className="grid grid-cols-3 gap-2.5 pt-1">
              <div className="lab-well rounded-[12px] p-3 flex flex-col gap-0.5">
                <div className="flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full bg-[var(--green)]" />
                  <span className="font-mono text-[11px] text-[var(--text-secondary)]">Easy</span>
                </div>
                <span className="font-mono text-[15px] font-semibold text-[var(--green-text)] tabular-nums">
                  {easyCount}
                </span>
              </div>
              <div className="lab-well rounded-[12px] p-3 flex flex-col gap-0.5">
                <div className="flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full bg-[var(--orange)]" />
                  <span className="font-mono text-[11px] text-[var(--text-secondary)]">Medium</span>
                </div>
                <span className="font-mono text-[15px] font-semibold text-[var(--orange-text)] tabular-nums">
                  {medCount}
                </span>
              </div>
              <div className="lab-well rounded-[12px] p-3 flex flex-col gap-0.5">
                <div className="flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full bg-[var(--red)]" />
                  <span className="font-mono text-[11px] text-[var(--text-secondary)]">Hard</span>
                </div>
                <span className="font-mono text-[15px] font-semibold text-[var(--red-text)] tabular-nums">
                  {hardCount}
                </span>
              </div>
            </div>
          </div>

          {/* Validation Funnel */}
          <div className="pt-4 border-t border-[var(--hairline)] flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <span className="text-[13px] font-medium text-[var(--text-primary)]">Validation Funnel</span>
              <span className="font-mono text-[12px] text-[var(--text-muted)] tabular-nums">{yieldPct}% Yield</span>
            </div>

            <SegmentedProportionBar
              ariaLabel="Validation funnel accepted vs rejected bar"
              segments={[
                { label: "Accepted", value: totalAccepted, color: "#22D36B" },
                { label: "Rejected", value: totalRejected, color: "#FF2E88" },
              ]}
            />

            <p className="font-mono text-[12px] text-[var(--text-secondary)] tabular-nums lab-well rounded-[12px] px-3.5 py-2.5">
              {totalGenerated} Generated {"-> "}
              <span className="text-[var(--green-text)] font-medium">{totalAccepted} Accepted ({yieldPct}%)</span>
              {" / "}
              <span className="text-[var(--red-text)] font-medium">{totalRejected} Rejected</span>
            </p>
          </div>
        </LabCard>
      </section>

      {/* 3. Recent Evaluation Experiments Table */}
      <LabCard className="flex flex-col gap-4">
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
          <div className="w-full overflow-x-auto rounded-[14px] border border-[var(--hairline)]">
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
