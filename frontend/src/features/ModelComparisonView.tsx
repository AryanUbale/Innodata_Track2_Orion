"use client";

import React, { useState } from "react";
import { MetricBarList } from "@/components/MetricBar";
import { EvalRunSummary } from "@/types/siteguard";

export function ModelComparisonView({ runs }: { runs: EvalRunSummary[] }) {
  const [showMock, setShowMock] = useState(false);
  const filtered = showMock ? runs : runs.filter((r) => !r.config.is_mock);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between rounded-xl border border-slate-800 bg-[#0f1623] px-5 py-3 text-xs">
        <span className="text-slate-300 font-semibold uppercase tracking-wider">Model Performance Matrix</span>
        <label className="flex items-center gap-2 text-slate-400">
          <input type="checkbox" checked={showMock} onChange={(e) => setShowMock(e.target.checked)} />
          Include clearly tagged Demo Mock runs
        </label>
      </div>

      {filtered.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-[#0f1623] p-8 text-center text-sm text-slate-400">
          Not evaluated yet. Run a live model evaluation in the Model Evaluation Lab to compare real model metrics.
        </div>
      ) : (
        <>
          <div className="overflow-x-auto rounded-xl border border-slate-800 bg-[#0f1623]">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 bg-slate-900/60 text-slate-400 uppercase font-mono">
                <tr>
                  <th className="px-4 py-3">Model</th>
                  <th className="px-4 py-3">Dataset</th>
                  <th className="px-4 py-3">Tasks</th>
                  <th className="px-4 py-3">Accuracy (95% CI)</th>
                  <th className="px-4 py-3">Binary F1</th>
                  <th className="px-4 py-3">Avg Latency</th>
                  <th className="px-4 py-3">Cost (USD)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70 font-mono">
                {filtered.map((r) => (
                  <tr key={r.config.run_id} className="hover:bg-slate-900/40">
                    <td className="px-4 py-3 text-slate-100">
                      {r.config.provider}/{r.config.model_name}
                      {r.config.is_mock && (
                        <span className="ml-2 rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] text-amber-300">MOCK</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-slate-400">{r.config.dataset_id}</td>
                    <td className="px-4 py-3">{r.evaluated_tasks}</td>
                    <td className="px-4 py-3 text-emerald-400">
                      {(r.overall_accuracy * 100).toFixed(1)}%
                      {r.ci_95_low != null && r.ci_95_high != null && (
                        <span className="text-slate-500 ml-1">[{(r.ci_95_low * 100).toFixed(0)}–{(r.ci_95_high * 100).toFixed(0)}%]</span>
                      )}
                    </td>
                    <td className="px-4 py-3">{r.f1_binary != null ? r.f1_binary.toFixed(3) : "—"}</td>
                    <td className="px-4 py-3">{r.avg_latency_ms.toFixed(0)} ms</td>
                    <td className="px-4 py-3">{r.total_cost_usd != null ? `$${r.total_cost_usd.toFixed(4)}` : "N/A"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {filtered.slice(0, 4).map((r) => (
              <div key={r.config.run_id} className="rounded-xl border border-slate-800 bg-[#0f1623] p-5 space-y-5">
                <div className="flex items-center justify-between border-b border-slate-800 pb-2">
                  <span className="font-mono text-xs font-semibold text-sky-400">
                    {r.config.provider}/{r.config.model_name}
                  </span>
                  <span className="font-mono text-xs text-slate-400">{r.config.run_id}</span>
                </div>

                <div>
                  <h4 className="text-[11px] uppercase tracking-wider text-slate-400 mb-2">Category Accuracy</h4>
                  <MetricBarList
                    items={Object.entries(r.category_accuracy).map(([k, v]) => ({
                      label: k.replaceAll("_", " "),
                      value: v,
                      suffix: "%",
                      colorClass: v >= 0.75 ? "bg-emerald-500" : v >= 0.5 ? "bg-sky-500" : "bg-rose-500",
                    }))}
                  />
                </div>

                <div className="grid grid-cols-2 gap-4 pt-2 border-t border-slate-800/80">
                  <div>
                    <h4 className="text-[11px] uppercase tracking-wider text-slate-400 mb-2">By Difficulty</h4>
                    <MetricBarList
                      items={Object.entries(r.difficulty_accuracy).map(([k, v]) => ({
                        label: k.toUpperCase(),
                        value: v,
                        suffix: "%",
                        colorClass: "bg-indigo-500",
                      }))}
                    />
                  </div>
                  <div>
                    <h4 className="text-[11px] uppercase tracking-wider text-slate-400 mb-2">By Occlusion</h4>
                    <MetricBarList
                      items={Object.entries(r.accuracy_by_occlusion).map(([k, v]) => ({
                        label: k,
                        value: v,
                        suffix: "%",
                        colorClass: "bg-amber-500",
                      }))}
                    />
                  </div>
                </div>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
