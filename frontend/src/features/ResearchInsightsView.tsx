"use client";

import React, { useEffect, useState } from "react";
import { Check, Copy, Download } from "lucide-react";
import {
  CounterfactualSlopeSvgChart,
  EmptyState,
  ErrorBanner,
  HorizontalSvgBarChart,
  LabCard,
  LoadingSkeleton,
  SectionHeader,
  StatusBadge,
  useToast,
} from "@/components/ui";
import { api } from "@/services/api";
import { InsightsData } from "@/types/siteguard";

const SLOPE_COLORS = ["#38bdf8", "#a78bfa", "#34d399", "#fbbf24"];

export function ResearchInsightsView() {
  const { notify } = useToast();
  const [includeMock, setIncludeMock] = useState(false);
  const [insights, setInsights] = useState<InsightsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  async function loadInsights(mockFlag: boolean) {
    setLoading(true);
    setError(null);
    try {
      const res = await api.insights(mockFlag);
      setInsights(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadInsights(includeMock);
  }, [includeMock]);

  async function handleCopyMarkdown() {
    if (!insights?.markdown_report) return;
    try {
      await navigator.clipboard.writeText(insights.markdown_report);
      setCopied(true);
      notify("Copied Markdown research report", "success");
      setTimeout(() => setCopied(false), 1800);
    } catch {
      notify("Clipboard copy unavailable", "error");
    }
  }

  function handleDownloadMarkdown() {
    if (!insights?.markdown_report) return;
    const blob = new Blob([insights.markdown_report], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "SITEGUARD_RESEARCH_REPORT.md";
    a.click();
    URL.revokeObjectURL(url);
    notify("Downloaded SITEGUARD_RESEARCH_REPORT.md", "success");
  }

  if (loading && !insights) {
    return <LoadingSkeleton rows={5} />;
  }

  if (error) {
    return <ErrorBanner message={error} onRetry={() => loadInsights(includeMock)} />;
  }

  if (!insights) {
    return <EmptyState title="No insights available" />;
  }

  // Aggregate real error counts across active evaluated runs (excluding api_error for reasoning taxonomy)
  const aggregatedErrors: Record<string, number> = {};
  let totalErrors = 0;
  for (const run of insights.evaluated_runs) {
    for (const [errCat, count] of Object.entries(run.error_distribution)) {
      if (errCat === "api_error") continue;
      aggregatedErrors[errCat] = (aggregatedErrors[errCat] || 0) + count;
      totalErrors += count;
    }
  }
  const topErrors = Object.entries(aggregatedErrors)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 3);

  const cfSeries = Object.entries(insights.counterfactual_sensitivity)
    .filter(([, v]) => v.base !== undefined && v.occluded !== undefined)
    .map(([runId, v], idx) => ({
      runId,
      base: v.base,
      ppeFlipped: v.ppe_flipped,
      occluded: v.occluded,
      color: SLOPE_COLORS[idx % SLOPE_COLORS.length],
    }));

  const primaryQuality = insights.dataset_statistics[0];
  const rejectionRows = primaryQuality
    ? Object.entries(primaryQuality.rejection_reasons)
        .sort((a, b) => b[1] - a[1])
        .map(([k, v]) => ({
          label: k,
          value: v,
          color: "#fb7185",
        }))
    : [];

  return (
    <div className="flex flex-col gap-6">
      {/* 1. Top Toolbar */}
      <LabCard padding="sm" className="rounded-md flex flex-wrap items-center justify-between gap-3 text-xs">
        <div>
          <span className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#a1a1aa]">
            Empirical Research Report
          </span>
          <p className="text-[11px] text-[#8b8b96]">
            Synthesized strictly from {insights.evaluated_runs.length} logged evaluation run(s) in SQLite
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <label className="inline-flex items-center gap-2 text-zinc-300 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={includeMock}
              onChange={(e) => setIncludeMock(e.target.checked)}
              className="rounded border-white/20 bg-[#0d0f14] text-[#38bdf8] focus:ring-0"
            />
            Include Mock Demo Runs
          </label>
          <button
            type="button"
            onClick={handleCopyMarkdown}
            className="inline-flex items-center gap-1.5 rounded border border-white/10 bg-[#0d0f14] hover:bg-[#181c26] px-3 py-1.5 font-mono text-[11px] text-zinc-200 transition"
          >
            {copied ? <Check className="h-3.5 w-3.5 text-[#34d399]" /> : <Copy className="h-3.5 w-3.5" />}
            {copied ? "Copied" : "Copy Markdown"}
          </button>
          <button
            type="button"
            onClick={handleDownloadMarkdown}
            className="inline-flex items-center gap-1.5 rounded bg-[#38bdf8] hover:opacity-90 px-3 py-1.5 font-mono text-[11px] font-semibold text-[#09090b] transition"
          >
            <Download className="h-3.5 w-3.5" />
            Download .md
          </button>
        </div>
      </LabCard>

      {/* 2. Top Failure Taxonomy Summary Cards (Real Logged Counts) */}
      {topErrors.length > 0 && (
        <section className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {topErrors.map(([errName, cnt], idx) => {
            const share = totalErrors > 0 ? ((cnt / totalErrors) * 100).toFixed(1) : "0.0";
            return (
              <article key={errName} className="lab-surface rounded-md p-4 flex flex-col justify-between gap-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-[#a1a1aa] truncate">
                    {errName.replaceAll("_", " ")}
                  </span>
                  <StatusBadge variant={idx === 0 ? "danger" : idx === 1 ? "violet" : "warning"}>
                    {idx === 0 ? "PRIMARY" : `#${idx + 1}`}
                  </StatusBadge>
                </div>
                <div className="flex items-baseline gap-2">
                  <span className="font-mono text-[26px] font-semibold text-zinc-100 tabular-nums">
                    {share}%
                  </span>
                  <span className="font-mono text-xs text-[#8b8b96] tabular-nums">
                    ({cnt} of {totalErrors} errors)
                  </span>
                </div>
              </article>
            );
          })}
        </section>
      )}

      {/* 3. Counterfactual Slope + Dataset Rejection Audit */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
        <LabCard className="lg:col-span-7 rounded-md flex flex-col justify-between gap-4">
          <SectionHeader
            title="Counterfactual Degradation Slope (Base -> CF-Occluded)"
            subtitle="Controlled accuracy delta across identical layouts with foreground cargo occlusion"
          />
          <CounterfactualSlopeSvgChart series={cfSeries} />
          {Object.keys(insights.counterfactual_sensitivity).length > 0 && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2 border-t border-white/[0.06]">
              {Object.entries(insights.counterfactual_sensitivity).map(([runId, variants]) => (
                <div key={runId} className="lab-well rounded p-3 font-mono text-[11px] space-y-1">
                  <div className="text-zinc-200 font-semibold mb-1.5 truncate">{runId}</div>
                  {Object.entries(variants).map(([variant, acc]) => (
                    <div key={variant} className="flex justify-between">
                      <span className="text-[#a1a1aa]">{variant}</span>
                      <span className="text-[#38bdf8] tabular-nums">{(acc * 100).toFixed(1)}%</span>
                    </div>
                  ))}
                </div>
              ))}
            </div>
          )}
        </LabCard>

        <LabCard className="lg:col-span-5 rounded-md flex flex-col justify-between gap-4">
          <SectionHeader
            title={`Validation Rejection Audit (${primaryQuality?.dataset_id || "Dataset"})`}
            subtitle={
              primaryQuality
                ? `${primaryQuality.rejected_tasks} ambiguous candidate tasks filtered out of ${primaryQuality.total_generated_tasks}`
                : "No dataset statistics available"
            }
          />
          <HorizontalSvgBarChart
            rows={rejectionRows}
            ariaLabel="Validation rejection reasons breakdown"
            emptyText="No rejected tasks recorded."
          />
        </LabCard>
      </section>

      {/* 4. Observed Findings & Limitations */}
      <section className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <LabCard className="rounded-md space-y-3">
          <SectionHeader title="Observed Empirical Findings" />
          <ul className="space-y-2 text-xs text-zinc-200 leading-relaxed">
            {insights.observed_findings.map((f, i) => (
              <li key={i} className="lab-well rounded px-3 py-2 flex items-start gap-2">
                <span className="font-mono text-[#38bdf8] shrink-0">[{i + 1}]</span>
                <span>{f}</span>
              </li>
            ))}
          </ul>
        </LabCard>

        <LabCard className="rounded-md space-y-3">
          <SectionHeader title="Methodological Limitations" />
          <ul className="space-y-2 text-xs text-[#a1a1aa] leading-relaxed">
            {insights.limitations.map((l, i) => (
              <li key={i} className="rounded border border-amber-500/20 bg-amber-950/15 px-3 py-2">
                {l}
              </li>
            ))}
          </ul>
        </LabCard>
      </section>

      {/* 5. Exportable Markdown Preview */}
      <LabCard className="rounded-md space-y-3">
        <SectionHeader title="Exportable Markdown Report Preview" />
        <pre className="lab-well rounded p-4 font-mono text-[11px] text-[#a1a1aa] overflow-x-auto whitespace-pre-wrap leading-relaxed">
          {insights.markdown_report}
        </pre>
      </LabCard>
    </div>
  );
}
