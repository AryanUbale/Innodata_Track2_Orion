"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Download, RefreshCw } from "lucide-react";
import { EmptyState, ErrorBanner, LabCard, SectionHeader, StatusBadge, useToast } from "@/components/ui";
import { validationApi } from "@/services/api";
import type { RealValidationSummary } from "@/types/siteguard";

const CATEGORY_LABELS: Record<string, string> = {
  object_counting: "Object counting",
  attribute_recognition: "PPE attributes",
  safety_violation_detection: "Safety violations",
};

function pct(v: number | null | undefined): string {
  return v == null ? "—" : `${Math.round(v * 100)}%`;
}

function Bar({ value, color }: { value: number | null; color: string }) {
  return (
    <div className="h-2 w-full rounded-full bg-[var(--fill)] overflow-hidden">
      {value != null && <div className="h-full rounded-full" style={{ width: `${Math.round(value * 100)}%`, background: color }} />}
    </div>
  );
}

export function RealValidationView({ onNavigate }: { onNavigate: (tab: string) => void }) {
  const { notify } = useToast();
  const [data, setData] = useState<RealValidationSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await validationApi.summary());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load validation results.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function download() {
    try {
      const rows = await validationApi.exportSet();
      const blob = new Blob([JSON.stringify(rows, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "siteguard_real_validation.json";
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      notify("Export failed.", "error");
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <LabCard className="flex flex-col gap-3">
        <SectionHeader
          eyebrow="Sim-to-real"
          title="Does the Synthetic Benchmark Predict Real Photos?"
          subtitle="Each model's accuracy on labeled real photos next to its accuracy on the synthetic benchmark, per category"
          action={
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={load}
                disabled={loading}
                className="inline-flex items-center gap-1.5 rounded-full border border-[var(--hairline-strong)] bg-[var(--bg-1)] px-3 py-1 text-[12px] font-medium hover:bg-[var(--bg-3)]"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
              </button>
              <button
                type="button"
                onClick={download}
                disabled={!data?.photos.length}
                className="inline-flex items-center gap-1.5 rounded-full border border-[var(--hairline-strong)] bg-[var(--bg-1)] px-3 py-1 text-[12px] font-medium hover:bg-[var(--bg-3)] disabled:opacity-50"
              >
                <Download className="h-3.5 w-3.5" /> Export labeled set
              </button>
            </div>
          }
        />
        <p className="text-[13px] text-[var(--text-secondary)]">
          How to add photos: open <b>Image Inspector</b>, run a real model on a photo, then fill in{" "}
          <b>Enter the True Answers</b> under the results. Aim for 30–50 photos with openly licensed or self-taken
          images. Synthetic accuracy comes from the latest clean-image run of the same model in Model Eval Lab.
        </p>
        {error && <ErrorBanner message={error} onRetry={load} />}
      </LabCard>

      {data && data.models.length === 0 && (
        <EmptyState
          title="No labeled real photos yet"
          description="Inspect a photo with a real model, then enter its true answers."
          action={
            <button
              type="button"
              onClick={() => onNavigate("inspector")}
              className="rounded-[12px] bg-[var(--blue)] px-4 py-2 text-[13px] font-semibold text-white"
            >
              Open Image Inspector
            </button>
          }
        />
      )}

      {data?.models.map((m) => (
        <LabCard key={m.model_name} className="flex flex-col gap-4">
          <SectionHeader
            title={m.model_name}
            subtitle={`${m.photos} labeled photo${m.photos === 1 ? "" : "s"} · ${m.false_positive_workers} false workers · ${m.missed_workers} missed workers`}
            action={
              <div className="flex flex-wrap gap-2">
                <StatusBadge variant="info">Real {pct(m.real_overall)}</StatusBadge>
                <StatusBadge variant="violet">
                  Synthetic {m.synthetic_overall == null ? "— (run Eval Lab)" : pct(m.synthetic_overall)}
                </StatusBadge>
              </div>
            }
          />
          <div className="flex flex-col gap-3">
            {m.categories.map((c) => (
              <div key={c.category} className="grid grid-cols-12 gap-3 items-center">
                <div className="col-span-12 sm:col-span-3 text-[13px] font-medium">
                  {CATEGORY_LABELS[c.category] ?? c.category}
                  <span className="block text-[11px] text-[var(--text-muted)]">
                    {c.real_correct}/{c.real_total} real items
                  </span>
                </div>
                <div className="col-span-9 sm:col-span-7 flex flex-col gap-1.5">
                  <div className="flex items-center gap-2 text-[11px]">
                    <span className="w-16 text-[var(--text-muted)]">Real</span>
                    <Bar value={c.real_accuracy} color="var(--blue)" />
                    <span className="w-10 text-right tabular-nums">{pct(c.real_accuracy)}</span>
                  </div>
                  <div className="flex items-center gap-2 text-[11px]">
                    <span className="w-16 text-[var(--text-muted)]">Synthetic</span>
                    <Bar value={c.synthetic_accuracy} color="var(--purple, #8b5cf6)" />
                    <span className="w-10 text-right tabular-nums">{pct(c.synthetic_accuracy)}</span>
                  </div>
                </div>
                <div className="col-span-3 sm:col-span-2 text-right">
                  {c.gap != null && (
                    <StatusBadge variant={Math.abs(c.gap) <= 0.1 ? "success" : "warning"}>
                      {c.gap > 0 ? "+" : ""}
                      {Math.round(c.gap * 100)} pts
                    </StatusBadge>
                  )}
                </div>
              </div>
            ))}
          </div>
          <p className="text-[12px] text-[var(--text-muted)]">
            A small gap means the synthetic benchmark is a good predictor of real-world performance for that skill.
          </p>
        </LabCard>
      ))}

      {data && data.photos.length > 0 && (
        <LabCard className="flex flex-col gap-3">
          <SectionHeader title="Labeled Photos" subtitle={`${data.photos.length} total`} />
          <div className="overflow-x-auto">
            <table className="w-full text-[12px]">
              <thead>
                <tr className="text-left text-[var(--text-muted)]">
                  <th className="py-1.5 pr-2 font-medium">Inspection</th>
                  <th className="py-1.5 pr-2 font-medium">Model</th>
                  {Object.keys(CATEGORY_LABELS).map((c) => (
                    <th key={c} className="py-1.5 pr-2 font-medium">{CATEGORY_LABELS[c]}</th>
                  ))}
                  <th className="py-1.5 font-medium">Labeled</th>
                </tr>
              </thead>
              <tbody>
                {data.photos.map((p) => (
                  <tr key={p.inspection_id} className="border-t border-[var(--hairline)]">
                    <td className="py-2 pr-2 font-mono">{p.inspection_id}</td>
                    <td className="py-2 pr-2">{p.model_name}</td>
                    {Object.keys(CATEGORY_LABELS).map((c) => (
                      <td key={c} className="py-2 pr-2 tabular-nums">
                        {p.category_total[c] ? `${p.category_correct[c] ?? 0}/${p.category_total[c]}` : "—"}
                      </td>
                    ))}
                    <td className="py-2 text-[var(--text-muted)]">{new Date(p.created_at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </LabCard>
      )}
    </div>
  );
}
