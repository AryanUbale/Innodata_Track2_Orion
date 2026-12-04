"use client";

import React, { useEffect, useState } from "react";
import { ArrowRight } from "lucide-react";
import {
  EmptyState,
  GroupedAccuracySvgChart,
  HorizontalSvgBarChart,
  LabCard,
  LatencyAccuracyScatterChart,
  SectionHeader,
  StatusBadge,
} from "@/components/ui";
import { EvalRunSummary } from "@/types/siteguard";

const MODEL_COLORS = ["#22D36B", "#5B3DF5", "#A35CFF", "#FF7A1A"];

export function ModelComparisonView({
  runs,
  onInspectRun,
}: {
  runs: EvalRunSummary[];
  onInspectRun?: (runId: string) => void;
}) {
  const [showMock, setShowMock] = useState(false);
  const filtered = showMock ? runs : runs.filter((r) => !r.config.is_mock);
  const [selectedRunId, setSelectedRunId] = useState<string>(filtered[0]?.config.run_id || "");

  useEffect(() => {
    if (!filtered.some((r) => r.config.run_id === selectedRunId)) {
      setSelectedRunId(filtered[0]?.config.run_id || "");
    }
  }, [filtered, selectedRunId]);

  const evaluated = filtered.filter((r) => r.evaluated_tasks > 0);
  const activeRun = evaluated.find((r) => r.config.run_id === selectedRunId) || evaluated[0] || null;

  const allCategories = Array.from(
    new Set(evaluated.flatMap((r) => Object.keys(r.category_accuracy)))
  ).sort();

  const groupedSeries = evaluated.slice(0, 4).map((r, idx) => ({
    name: `${r.config.model_name} (${r.config.run_id.slice(-6)})`,
    color: MODEL_COLORS[idx % MODEL_COLORS.length],
    values: r.category_accuracy,
  }));

  const scatterPoints = evaluated.map((r, idx) => ({
    id: r.config.run_id,
    label: r.config.model_name,
    latencyMs: r.avg_latency_ms,
    accuracy: r.overall_accuracy,
    color: MODEL_COLORS[idx % MODEL_COLORS.length],
  }));

  return (
    <div className="flex flex-col gap-6">
      {/* 1. Control Strip */}
      <LabCard padding="sm" className="rounded-[10px] flex flex-wrap items-center justify-between gap-3 text-xs">
        <div>
          <span className="text-[12px] font-semibold text-[var(--text-secondary)]">
            Model Performance Matrix
          </span>
          <p className="text-[12px] text-[var(--text-muted)]">
            Comparing {evaluated.length} completed evaluation run{evaluated.length === 1 ? "" : "s"} (mock runs isolated by default)
          </p>
        </div>
        <label className="inline-flex items-center gap-2 text-[var(--text-strong)] cursor-pointer select-none">
          <input
            type="checkbox"
            checked={showMock}
            onChange={(e) => setShowMock(e.target.checked)}
            className="rounded-md border-[var(--hairline-strong)] bg-[var(--bg-1)] text-[var(--blue)] focus:ring-0"
          />
          Include clearly tagged Demo Mock runs
        </label>
      </LabCard>

      {evaluated.length === 0 ? (
        <EmptyState
          title="Not evaluated yet"
          description="Run at least one live model evaluation in Model Eval Lab to unlock multi-model comparison charts and confidence intervals."
        />
      ) : (
        <>
          {/* 2. Flat SVG Comparison Charts */}
          <section className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-stretch">
            <LabCard className="rounded-[10px] flex flex-col justify-between gap-4">
              <SectionHeader
                title="Category-Wise Accuracy Profile"
                subtitle="Grouped accuracy across evaluated visual task categories"
                action={
                  <div className="flex flex-wrap items-center gap-2.5 font-mono text-[11px]">
                    {groupedSeries.map((s) => (
                      <span key={s.name} className="inline-flex items-center gap-1.5 text-[var(--text-primary)]">
                        <span className="w-2 h-2 rounded-xs" style={{ backgroundColor: s.color }} />
                        {s.name}
                      </span>
                    ))}
                  </div>
                }
              />
              <GroupedAccuracySvgChart categories={allCategories} series={groupedSeries} />
            </LabCard>

            <LabCard className="rounded-[10px] flex flex-col justify-between gap-4">
              <SectionHeader
                title="Accuracy vs. Inference Latency"
                subtitle="Higher accuracy and lower latency (top-left) is optimal"
              />
              <LatencyAccuracyScatterChart points={scatterPoints} />
            </LabCard>
          </section>

          {/* 3. Leaderboard Matrix Table */}
          <LabCard className="rounded-[10px] flex flex-col gap-4">
            <SectionHeader
              title="Benchmark Leaderboard Matrix"
              subtitle="Click any model row to inspect its stratified occlusion, object-count, and error-taxonomy breakdown below"
            />
            <div className="w-full overflow-x-auto rounded-[10px] border border-[var(--hairline)]">
              <table className="w-full text-left border-collapse">
                <thead className="bg-[var(--bg-1)] border-b border-[var(--hairline)]">
                  <tr>
                    <th className="px-3 py-3 text-[11px] font-semibold text-[var(--text-secondary)]">Model / Run</th>
                    <th className="px-3 py-3 text-[11px] font-semibold text-[var(--text-secondary)]">Dataset</th>
                    <th className="px-3 py-3 text-[11px] font-semibold text-[var(--text-secondary)] text-right">Tasks</th>
                    <th className="px-3 py-3 text-[11px] font-semibold text-[var(--text-secondary)] text-right">Accuracy</th>
                    <th className="px-3 py-3 text-[11px] font-semibold text-[var(--text-secondary)]">95% Bootstrap CI</th>
                    <th className="px-3 py-3 text-[11px] font-semibold text-[var(--text-secondary)] text-right">Binary F1</th>
                    <th className="px-3 py-3 text-[11px] font-semibold text-[var(--text-secondary)] text-right">Avg Latency</th>
                    <th className="px-3 py-3 text-[11px] font-semibold text-[var(--text-secondary)] text-right">Cost</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--hairline)]">
                  {evaluated.map((r) => {
                    const isActive = activeRun?.config.run_id === r.config.run_id;
                    const ciLow = r.ci_95_low != null ? r.ci_95_low * 100 : null;
                    const ciHigh = r.ci_95_high != null ? r.ci_95_high * 100 : null;
                    return (
                      <tr
                        key={r.config.run_id}
                        onClick={() => setSelectedRunId(r.config.run_id)}
                        className={`cursor-pointer transition-colors duration-120 ${
                          isActive ? "bg-[var(--blue)]/[0.08]" : "hover:bg-[var(--bg-3)]"
                        }`}
                      >
                        <td className="px-3 py-3">
                          <div className="flex items-center gap-2 font-mono text-xs text-[var(--text-primary)]">
                            <span>{r.config.provider}/{r.config.model_name}</span>
                            {r.config.is_mock && <StatusBadge variant="warning">Mock</StatusBadge>}
                          </div>
                          <div className="font-mono text-[11px] text-[var(--text-muted)]">{r.config.run_id}</div>
                        </td>
                        <td className="px-3 py-3 font-mono text-xs text-[var(--text-secondary)]">{r.config.dataset_id}</td>
                        <td className="px-3 py-3 font-mono text-xs text-[var(--text-primary)] text-right tabular-nums">
                          {r.evaluated_tasks}/{r.total_tasks}
                        </td>
                        <td className="px-3 py-3 font-mono text-sm font-semibold text-[var(--green-text)] text-right tabular-nums">
                          {(r.overall_accuracy * 100).toFixed(1)}%
                        </td>
                        <td className="px-3 py-3">
                          {ciLow != null && ciHigh != null ? (
                            <div className="flex items-center gap-2">
                              <div className="relative w-24 h-2 rounded-full bg-[var(--bg-1)] border border-[var(--hairline)]">
                                <div
                                  className="absolute top-0.5 bottom-0.5 rounded-full bg-[var(--blue)]/60"
                                  style={{ left: `${ciLow}%`, width: `${Math.max(4, ciHigh - ciLow)}%` }}
                                />
                                <div
                                  className="absolute top-0 bottom-0 w-0.5 bg-[var(--text-primary)]"
                                  style={{ left: `${r.overall_accuracy * 100}%` }}
                                />
                              </div>
                              <span className="font-mono text-[11px] text-[var(--text-secondary)] tabular-nums whitespace-nowrap">
                                [{ciLow.toFixed(0)}–{ciHigh.toFixed(0)}%]
                              </span>
                            </div>
                          ) : (
                            <span className="font-mono text-[12px] text-[var(--text-muted)]">N &lt; 15</span>
                          )}
                        </td>
                        <td className="px-3 py-3 font-mono text-xs text-[var(--text-primary)] text-right tabular-nums">
                          {r.f1_binary != null ? r.f1_binary.toFixed(3) : "—"}
                        </td>
                        <td className="px-3 py-3 font-mono text-xs text-[var(--text-secondary)] text-right tabular-nums whitespace-nowrap">
                          {r.avg_latency_ms.toLocaleString(undefined, { maximumFractionDigits: 0 })} ms
                        </td>
                        <td className="px-3 py-3 font-mono text-xs text-[var(--text-secondary)] text-right tabular-nums">
                          {r.total_cost_usd != null ? `$${r.total_cost_usd.toFixed(4)}` : "N/A"}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </LabCard>

          {/* 4. Focused Run Stress-Test & Error Breakdown */}
          {activeRun && (
            <section className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <LabCard className="rounded-[10px] flex flex-col gap-5">
                <SectionHeader
                  title={`Stress-Test Breakdown — ${activeRun.config.model_name}`}
                  subtitle={`Run ${activeRun.config.run_id} • Difficulty, Occlusion & Object Clutter`}
                  action={
                    onInspectRun && (
                      <button
                        type="button"
                        onClick={() => onInspectRun(activeRun.config.run_id)}
                        className="inline-flex items-center gap-1 font-mono text-[12px] text-[var(--blue)] hover:underline"
                      >
                        Inspect Predictions <ArrowRight className="h-3 w-3" />
                      </button>
                    )
                  }
                />

                <div className="space-y-4">
                  <div>
                    <h4 className="font-mono text-[11px] text-[var(--text-muted)] mb-1">Difficulty Scaling</h4>
                    <HorizontalSvgBarChart
                      maxValue={1}
                      ariaLabel="Accuracy by difficulty"
                      rows={Object.entries(activeRun.difficulty_accuracy).map(([k, v]) => ({
                        label: k.toUpperCase(),
                        value: v,
                        displayValue: `${(v * 100).toFixed(1)}%`,
                        color: k === "hard" ? "#FF2E88" : k === "medium" ? "#FF7A1A" : "#22D36B",
                      }))}
                    />
                  </div>

                  <div className="pt-3 border-t border-[var(--hairline)]">
                    <h4 className="font-mono text-[11px] text-[var(--text-muted)] mb-1">Occlusion Impact</h4>
                    <HorizontalSvgBarChart
                      maxValue={1}
                      ariaLabel="Accuracy by occlusion"
                      rows={Object.entries(activeRun.accuracy_by_occlusion).map(([k, v]) => ({
                        label: k,
                        value: v,
                        displayValue: `${(v * 100).toFixed(1)}%`,
                        color: k.includes("clear") ? "#22D36B" : "#FF7A1A",
                      }))}
                    />
                  </div>

                  <div className="pt-3 border-t border-[var(--hairline)]">
                    <h4 className="font-mono text-[11px] text-[var(--text-muted)] mb-1">Scene Object Clutter</h4>
                    <HorizontalSvgBarChart
                      maxValue={1}
                      ariaLabel="Accuracy by object count"
                      rows={Object.entries(activeRun.accuracy_by_object_count).map(([k, v]) => ({
                        label: k,
                        value: v,
                        displayValue: `${(v * 100).toFixed(1)}%`,
                        color: "#5B3DF5",
                      }))}
                    />
                  </div>
                </div>
              </LabCard>

              <LabCard className="rounded-[10px] flex flex-col gap-4">
                <SectionHeader
                  title="Error Taxonomy Distribution"
                  subtitle="Exact failure count classification across evaluated tasks"
                />
                <HorizontalSvgBarChart
                  ariaLabel="Error distribution chart"
                  emptyText="Zero errors recorded in this evaluation run!"
                  rows={Object.entries(activeRun.error_distribution)
                    .sort((a, b) => b[1] - a[1])
                    .map(([k, v]) => ({
                      label: k,
                      value: v,
                      color: k === "api_error" ? "#FF7A1A" : "#FF2E88",
                    }))}
                />
              </LabCard>
            </section>
          )}
        </>
      )}
    </div>
  );
}
