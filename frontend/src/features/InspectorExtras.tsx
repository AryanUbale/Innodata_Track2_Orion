"use client";

import React, { useEffect, useMemo, useState } from "react";
import { CheckCircle2, EyeOff, FileDown, ListChecks, XCircle } from "lucide-react";
import { ErrorBanner, LabCard, SectionHeader, StatusBadge, useToast, type BadgeVariant } from "@/components/ui";
import { assetUrl, validationApi } from "@/services/api";
import type {
  ImageInspection,
  OcclusionReport,
  RealLabelScore,
  RealLabels,
  Tristate,
  TruthValue,
} from "@/types/siteguard";

export const MODEL_OPTIONS: Record<string, string[]> = {
  gemini: ["gemini-3.5-flash-lite", "gemini-3.5-flash"],
  openai: ["gpt-4o-mini", "gpt-4o"],
  anthropic: ["claude-opus-5-5", "claude-sonnet-5-5"],
  mock_demo: ["demo-baseline-v1"],
};

/** Extra text shown next to a model in the picker (measured on the live site). */
export const MODEL_NOTES: Record<string, string> = {
  "gemini-3.5-flash-lite": "fast · ~20s",
  "gemini-3.5-flash": "slow · several min",
};

const CATEGORY_TEXT: Record<string, string> = {
  object_counting: "Counting",
  attribute_recognition: "PPE attributes",
  safety_violation_detection: "Missing-PPE count",
};

function helmetText(v: Tristate | undefined): string {
  if (v === "yes") return "Hard hat";
  if (v === "no") return "No hard hat";
  if (v === "cannot_determine") return "Can't tell";
  return "—";
}

/* ---------------------------------------------------------------- Occlusion */

export function OcclusionCard({ report, cleanUrl }: { report: OcclusionReport; cleanUrl: string }) {
  const pct = report.abstention_rate == null ? null : Math.round(report.abstention_rate * 100);
  const variant: BadgeVariant = pct == null ? "neutral" : pct === 100 ? "success" : pct >= 50 ? "warning" : "danger";
  return (
    <LabCard className="flex flex-col gap-4">
      <SectionHeader
        eyebrow="Counterfactual on a real photo"
        title="Does the Model Admit When It Can't See?"
        subtitle="Heads the model judged confidently are hidden behind a box; the honest answer becomes “Cannot be determined”"
        action={
          pct != null && (
            <StatusBadge variant={variant}>
              <EyeOff className="h-3 w-3" />
              {report.abstained}/{report.total} honest abstentions ({pct}%)
            </StatusBadge>
          )
        }
      />
      {report.error && <ErrorBanner message={report.error} />}
      {report.image_url && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
          <div className="lg:col-span-5 grid grid-cols-2 gap-2">
            {[
              ["Original", cleanUrl],
              ["Heads hidden", report.image_url],
            ].map(([label, url]) => (
              <figure key={label} className="flex flex-col gap-1">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={assetUrl(url)}
                  alt={label}
                  className="w-full aspect-video object-contain rounded-[10px] border border-[var(--hairline)] bg-[var(--bg-0)]"
                />
                <figcaption className="text-[11px] text-[var(--text-muted)]">{label}</figcaption>
              </figure>
            ))}
          </div>
          <div className="lg:col-span-7 overflow-x-auto">
            <table className="w-full text-[12px]">
              <thead>
                <tr className="text-left text-[var(--text-muted)]">
                  <th className="py-1.5 pr-2 font-medium">Marker</th>
                  <th className="py-1.5 pr-2 font-medium">Head visible</th>
                  <th className="py-1.5 pr-2 font-medium">Head hidden</th>
                  <th className="py-1.5 font-medium">Verdict</th>
                </tr>
              </thead>
              <tbody>
                {report.items.map((i) => (
                  <tr key={i.marker} className="border-t border-[var(--hairline)] align-top" title={i.reasoning ?? undefined}>
                    <td className="py-2 pr-2 font-mono font-semibold">
                      [{i.marker}] <span className="text-[var(--text-muted)] font-normal">{i.worker_id}</span>
                    </td>
                    <td className="py-2 pr-2 text-[var(--text-secondary)]">{helmetText(i.clean_helmet)}</td>
                    <td className="py-2 pr-2 text-[var(--text-secondary)]">{helmetText(i.occluded_helmet)}</td>
                    <td className="py-2">
                      <StatusBadge variant={i.abstained ? "success" : "danger"}>
                        {i.abstained ? "honest" : "guessed"}
                      </StatusBadge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </LabCard>
  );
}

/* ------------------------------------------------------- Truth labels form */

const TRUTH_OPTIONS: { value: TruthValue; label: string }[] = [
  { value: "unclear", label: "Can't tell" },
  { value: "yes", label: "Yes" },
  { value: "no", label: "No" },
];

export function TruthLabelCard({ result }: { result: ImageInspection }) {
  const { notify } = useToast();
  const workers = useMemo(() => result.detections.filter((d) => d.label === "worker"), [result]);
  const [counts, setCounts] = useState<Record<string, string>>({ workers: "", forklifts: "", pallets: "" });
  const [rows, setRows] = useState<RealLabels["workers"]>([]);
  const [saving, setSaving] = useState(false);
  const [score, setScore] = useState<RealLabelScore | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    // Start blank so the model's answers don't bias the person labeling.
    setCounts({ workers: "", forklifts: "", pallets: "" });
    setRows(workers.map((w) => ({ id: w.id, is_worker: true, helmet: "unclear", vest: "unclear" })));
    setScore(null);
    setError(null);
  }, [result.inspection_id, workers]);

  function updateRow(id: string, patch: Partial<RealLabels["workers"][number]>) {
    setRows((prev) => prev.map((r) => (r.id === id ? { ...r, ...patch } : r)));
  }

  async function save() {
    setSaving(true);
    setError(null);
    try {
      const true_counts: RealLabels["true_counts"] = {};
      for (const k of ["workers", "forklifts", "pallets"] as const) {
        if (counts[k] !== "") true_counts[k] = Math.max(0, Number(counts[k]));
      }
      const res = await validationApi.saveLabels(result.inspection_id, { true_counts, workers: rows });
      setScore(res);
      notify("True answers saved. See Real-World Validation for the totals.", "success");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save the labels.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <LabCard className="flex flex-col gap-4">
      <SectionHeader
        eyebrow="Real-world validation"
        title="Enter the True Answers"
        subtitle="Tell us what is really in the photo; the model is scored and compared with its synthetic-benchmark accuracy"
        action={<ListChecks className="h-5 w-5 text-[var(--text-muted)]" />}
      />
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-4 flex flex-col gap-3">
          <span className="text-[12px] font-semibold text-[var(--text-secondary)]">True counts (leave blank to skip)</span>
          {(["workers", "forklifts", "pallets"] as const).map((k) => (
            <label key={k} className="flex items-center justify-between gap-3 text-[13px]">
              <span className="capitalize">{k}</span>
              <input
                type="number"
                min={0}
                value={counts[k]}
                onChange={(e) => setCounts((c) => ({ ...c, [k]: e.target.value }))}
                className="lab-input w-24 tabular-nums"
                placeholder="—"
              />
            </label>
          ))}
        </div>
        <div className="lg:col-span-8 flex flex-col gap-2">
          <span className="text-[12px] font-semibold text-[var(--text-secondary)]">
            Each worker the model found (hover the Detections image to locate them)
          </span>
          {rows.length === 0 ? (
            <p className="text-[13px] text-[var(--text-muted)]">The model found no workers in this photo.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-[12px]">
                <thead>
                  <tr className="text-left text-[var(--text-muted)]">
                    <th className="py-1.5 pr-2 font-medium">ID</th>
                    <th className="py-1.5 pr-2 font-medium">Really a worker?</th>
                    <th className="py-1.5 pr-2 font-medium">Hard hat</th>
                    <th className="py-1.5 font-medium">Hi-vis vest</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r) => (
                    <tr key={r.id} className="border-t border-[var(--hairline)]">
                      <td className="py-2 pr-2 font-mono font-semibold">{r.id}</td>
                      <td className="py-2 pr-2">
                        <input
                          type="checkbox"
                          checked={r.is_worker}
                          onChange={(e) => updateRow(r.id, { is_worker: e.target.checked })}
                          className="h-3.5 w-3.5"
                        />
                      </td>
                      {(["helmet", "vest"] as const).map((attr) => (
                        <td key={attr} className="py-2 pr-2">
                          <select
                            value={r[attr]}
                            disabled={!r.is_worker}
                            onChange={(e) => updateRow(r.id, { [attr]: e.target.value as TruthValue })}
                            className="lab-select h-8 py-0 text-[12px]"
                          >
                            {TRUTH_OPTIONS.map((o) => (
                              <option key={o.value} value={o.value}>
                                {o.label}
                              </option>
                            ))}
                          </select>
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={save}
          disabled={saving || result.is_mock}
          className="h-[38px] inline-flex items-center gap-2 px-4 rounded-[12px] bg-[var(--ink)] text-[var(--lime)] text-[13px] font-semibold disabled:opacity-50"
        >
          <CheckCircle2 className="h-4 w-4" />
          {saving ? "Saving…" : "Save true answers & score"}
        </button>
        {result.is_mock && <span className="text-[12px] text-[var(--text-muted)]">Run a real model first.</span>}
      </div>
      {error && <ErrorBanner message={error} />}

      {score && (
        <div className="flex flex-col gap-3">
          <div className="flex flex-wrap gap-2">
            {Object.keys(score.category_total).map((c) => (
              <StatusBadge
                key={c}
                variant={score.category_correct[c] === score.category_total[c] ? "success" : "warning"}
              >
                {CATEGORY_TEXT[c] ?? c}: {score.category_correct[c] ?? 0}/{score.category_total[c]}
              </StatusBadge>
            ))}
            {score.false_positive_workers > 0 && (
              <StatusBadge variant="danger">{score.false_positive_workers} false worker(s)</StatusBadge>
            )}
            {!!score.missed_workers && <StatusBadge variant="danger">{score.missed_workers} missed worker(s)</StatusBadge>}
          </div>
          <ul className="grid grid-cols-1 md:grid-cols-2 gap-1.5 text-[12px]">
            {score.items.map((i, idx) => (
              <li key={idx} className="flex items-center gap-2">
                {i.correct ? (
                  <CheckCircle2 className="h-3.5 w-3.5 text-[var(--green-text)] shrink-0" />
                ) : (
                  <XCircle className="h-3.5 w-3.5 text-[var(--red-text)] shrink-0" />
                )}
                <span className="truncate">
                  {i.item}: model <b>{String(i.predicted ?? "—")}</b>, truth <b>{String(i.truth)}</b>
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </LabCard>
  );
}

/* ------------------------------------------------------------ PDF report */

function escapeHtml(s: string): string {
  return s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);
}

async function annotatedImage(result: ImageInspection, colorFor: (i: number) => string): Promise<string> {
  const img = new Image();
  img.crossOrigin = "anonymous";
  img.src = assetUrl(result.image_url);
  await img.decode();
  const canvas = document.createElement("canvas");
  canvas.width = 1280;
  canvas.height = 720;
  const ctx = canvas.getContext("2d")!;
  ctx.drawImage(img, 0, 0, 1280, 720);
  ctx.font = "600 15px -apple-system, Helvetica, Arial, sans-serif";
  result.detections.forEach((d, i) => {
    if (!d.box) return;
    const [x1, y1, x2, y2] = d.box;
    const color = colorFor(i);
    ctx.strokeStyle = color;
    ctx.lineWidth = 3;
    ctx.strokeRect(x1, y1, x2 - x1, y2 - y1);
    const tag = `${d.id} ${d.label.replace(/_/g, " ")}`;
    const w = ctx.measureText(tag).width + 12;
    const ty = y1 >= 24 ? y1 - 22 : y1 + 2;
    ctx.fillStyle = color;
    ctx.fillRect(x1, ty, w, 20);
    ctx.fillStyle = "#fff";
    ctx.fillText(tag, x1 + 6, ty + 15);
  });
  return canvas.toDataURL("image/jpeg", 0.9);
}

export function ExportReportButton({
  result,
  colorFor,
  categoryLabels,
}: {
  result: ImageInspection;
  colorFor: (i: number) => string;
  categoryLabels: Record<string, string>;
}) {
  const { notify } = useToast();
  const [busy, setBusy] = useState(false);

  async function exportReport() {
    const win = window.open("", "_blank");
    if (!win) {
      notify("Allow pop-ups for this site to export the report.", "error");
      return;
    }
    setBusy(true);
    try {
      const picture = await annotatedImage(result, colorFor);
      const workers = result.detections.filter((d) => d.label === "worker");
      const row = (cells: string[]) => `<tr>${cells.map((c) => `<td>${c}</td>`).join("")}</tr>`;
      const html = `<!DOCTYPE html><html><head><meta charset="utf-8"><title>SiteGuard inspection ${escapeHtml(result.inspection_id)}</title>
<style>
body{font:13px/1.45 -apple-system,Helvetica,Arial,sans-serif;color:#111;margin:32px;max-width:960px}
h1{font-size:22px;margin:0 0 4px}h2{font-size:15px;margin:22px 0 8px;border-bottom:1px solid #ddd;padding-bottom:4px}
.muted{color:#666}.risk{display:inline-block;padding:2px 10px;border-radius:99px;font-weight:600;background:#eee}
.high{background:#fde2ee;color:#a1004f}.medium{background:#ffedd5;color:#9a3412}.low{background:#dcfce7;color:#166534}
img{width:100%;border-radius:8px;border:1px solid #ddd}table{width:100%;border-collapse:collapse}
td,th{text-align:left;padding:5px 6px;border-bottom:1px solid #eee;vertical-align:top}th{color:#666;font-weight:500}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}.tile{background:#f5f5f4;border-radius:8px;padding:8px 10px}
.tile b{display:block;font-size:18px}@media print{body{margin:12mm}}
</style></head><body>
<h1>SiteGuard AI — Site Safety Inspection</h1>
<div class="muted">${escapeHtml(new Date().toLocaleString())} · ${escapeHtml(result.provider)}/${escapeHtml(result.model_name)} · ID ${escapeHtml(result.inspection_id)}</div>
<p>${result.overall_risk ? `<span class="risk ${result.overall_risk}">${result.overall_risk.toUpperCase()} RISK</span> ` : ""}${escapeHtml(result.summary ?? "")}</p>
<img src="${picture}" alt="Inspected photo with detections">
<h2>Summary</h2><div class="grid">
<div class="tile">Workers<b>${result.counts.workers ?? 0}</b></div>
<div class="tile">Full PPE<b>${result.ppe.compliant}</b></div>
<div class="tile">Missing PPE<b>${result.ppe.missing_ppe}</b></div>
<div class="tile">Photo quality<b>${escapeHtml(result.quality.rating)}</b></div></div>
<h2>Violations</h2>${
        result.violations.length
          ? `<table><tr><th>Type</th><th>Severity</th><th>Description</th><th>Objects</th></tr>${result.violations
              .map((v) => row([escapeHtml(v.type.replace(/_/g, " ")), v.severity, escapeHtml(v.description), v.object_ids.join(", ")]))
              .join("")}</table>`
          : "<p class=muted>None reported.</p>"
      }
<h2>Workers</h2><table><tr><th>ID</th><th>Hard hat</th><th>Hi-vis vest</th><th>Visibility</th><th>Notes</th></tr>${workers
        .map((w) => row([w.id, w.helmet ?? "—", w.vest ?? "—", w.visibility ?? "—", escapeHtml(w.notes ?? "")]))
        .join("")}</table>
<h2>The eight benchmark checks</h2><table>${result.checks
        .map((c) => row([`<b>${escapeHtml(categoryLabels[c.category] ?? c.category)}</b><div class=muted>${escapeHtml(c.question)}</div>`, `${escapeHtml(c.answer ?? "—")}<div class=muted>${escapeHtml(c.reasoning ?? "")}</div>`]))
        .join("")}</table>
${
  result.robustness?.stable_ratio != null
    ? `<h2>CCTV robustness</h2><p>${result.robustness.stable}/${result.robustness.total} answers unchanged on a CCTV-degraded copy.</p>`
    : ""
}${
  result.occlusion?.abstention_rate != null
    ? `<h2>Occlusion honesty</h2><p>${result.occlusion.abstained}/${result.occlusion.total} hidden heads correctly answered “Cannot be determined”.</p>`
    : ""
}
<p class="muted" style="margin-top:24px">Model opinion, not verified ground truth. Generated by SiteGuard AI.</p>
<script>window.onload=()=>setTimeout(()=>window.print(),300)</script>
</body></html>`;
      win.document.open();
      win.document.write(html);
      win.document.close();
    } catch {
      win.close();
      notify("Could not build the report image. Try again.", "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <button
      type="button"
      onClick={exportReport}
      disabled={busy}
      className="inline-flex items-center gap-1.5 rounded-full border border-[var(--hairline-strong)] bg-[var(--bg-1)] px-3 py-1 text-[12px] font-medium hover:bg-[var(--bg-3)] disabled:opacity-50"
    >
      <FileDown className="h-3.5 w-3.5" />
      {busy ? "Preparing…" : "Export PDF report"}
    </button>
  );
}
