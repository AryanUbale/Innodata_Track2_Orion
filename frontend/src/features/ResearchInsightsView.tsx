"use client";

import React, { useEffect, useState } from "react";
import { api } from "@/services/api";
import { InsightsData } from "@/types/siteguard";

export function ResearchInsightsView() {
  const [includeMock, setIncludeMock] = useState(false);
  const [insights, setInsights] = useState<InsightsData | null>(null);

  useEffect(() => {
    api.insights(includeMock).then(setInsights).catch(() => {});
  }, [includeMock]);

  if (!insights) {
    return <div className="text-sm text-slate-400">Generating empirical insights...</div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between rounded-xl border border-slate-800 bg-[#0f1623] px-5 py-3 text-xs">
        <span className="font-semibold uppercase tracking-wider text-slate-300">Empirical Research Report</span>
        <label className="flex items-center gap-2 text-slate-400">
          <input type="checkbox" checked={includeMock} onChange={(e) => setIncludeMock(e.target.checked)} />
          Include Mock Demo Runs
        </label>
      </div>

      <section className="rounded-xl border border-slate-800 bg-[#0f1623] p-5 space-y-3">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-sky-400">Observed Findings (Directly From Logged Evaluations)</h3>
        <ul className="list-disc pl-5 space-y-1.5 text-sm text-slate-200">
          {insights.observed_findings.map((f, i) => (
            <li key={i}>{f}</li>
          ))}
        </ul>
      </section>

      {Object.keys(insights.counterfactual_sensitivity).length > 0 && (
        <section className="rounded-xl border border-slate-800 bg-[#0f1623] p-5 space-y-3">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-emerald-400">Counterfactual Minimal-Pair Sensitivity</h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {Object.entries(insights.counterfactual_sensitivity).map(([runId, variants]) => (
              <div key={runId} className="rounded-lg border border-slate-800 bg-slate-900/60 p-4 font-mono text-xs space-y-1.5">
                <div className="text-slate-300 font-semibold mb-2">{runId}</div>
                {Object.entries(variants).map(([variant, acc]) => (
                  <div key={variant} className="flex justify-between">
                    <span className="text-slate-400">{variant}</span>
                    <span className="text-sky-300">{(acc * 100).toFixed(1)}%</span>
                  </div>
                ))}
              </div>
            ))}
          </div>
        </section>
      )}

      <section className="rounded-xl border border-slate-800 bg-[#0f1623] p-5 space-y-3">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-amber-400">Methodological Limitations</h3>
        <ul className="list-disc pl-5 space-y-1.5 text-xs text-slate-300">
          {insights.limitations.map((l, i) => (
            <li key={i}>{l}</li>
          ))}
        </ul>
      </section>

      <section className="rounded-xl border border-slate-800 bg-[#0f1623] p-5 space-y-2">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">Exportable Markdown Summary</h3>
        <pre className="rounded-lg bg-slate-950 border border-slate-800 p-4 text-xs text-slate-300 overflow-x-auto whitespace-pre-wrap">
          {insights.markdown_report}
        </pre>
      </section>
    </div>
  );
}
