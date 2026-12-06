"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AlertTriangle, Camera, HardHat, ImageUp, ScanSearch, ShieldAlert, Users, X } from "lucide-react";
import { BboxOverlayImage } from "@/components/BboxOverlayImage";
import { ErrorBanner, LabCard, SectionHeader, StatusBadge, useToast, type BadgeVariant } from "@/components/ui";
import { api, assetUrl, waitForJob } from "@/services/api";
import { ExportReportButton, MODEL_NOTES, MODEL_OPTIONS, OcclusionCard, TruthLabelCard } from "@/features/InspectorExtras";
import type {
  ImageInspection,
  ImageQuality,
  InspectionDetection,
  RiskLevel,
  RobustnessReport,
  SettingsStatus,
  Tristate,
} from "@/types/siteguard";

const MAX_BYTES = 40 * 1024 * 1024;
// The upload goes through the Vercel proxy, which rejects bodies over ~4.5 MB with a 502.
// Photos are shrunk in the browser so the request always stays well under that.
const UPLOAD_LONG_SIDE = 2048;
const UPLOAD_TARGET_BYTES = 3 * 1024 * 1024;
const PROVIDER_LABELS: Record<string, string> = {
  gemini: "Google Gemini",
  openai: "OpenAI",
  anthropic: "Anthropic Claude",
  mock_demo: "Demo mode (no model)",
};
const CATEGORY_LABELS: Record<string, string> = {
  object_counting: "Object counting",
  attribute_recognition: "PPE attributes",
  spatial_reasoning: "Spatial reasoning",
  safety_violation_detection: "Safety violations",
  object_relationships: "Object relationships",
  scene_understanding: "Scene understanding",
  occlusion_and_visibility: "Occlusion & visibility",
  multi_step_reasoning: "Multi-step reasoning",
};
const RISK_BADGE: Record<RiskLevel, BadgeVariant> = { low: "success", medium: "warning", high: "danger" };
const QUALITY_BADGE: Record<ImageQuality["rating"], BadgeVariant> = { good: "success", fair: "warning", poor: "danger" };
const VISIBILITY_TEXT: Record<string, string> = { full: "Full", partial: "Partial", mostly_hidden: "Mostly hidden" };

function itemLabel(item: string): string {
  return CATEGORY_LABELS[item] ?? item;
}

function valueText(v: unknown): string {
  if (v === null || v === undefined || v === "") return "—";
  return String(v);
}

const COLOR_OK = "#16a34a";
const COLOR_BAD = "#e11d74";
const COLOR_UNKNOWN = "#f97316";
const COLOR_EQUIPMENT = "#5B3DF5";

function workerStatus(d: InspectionDetection): "ok" | "bad" | "unknown" {
  if (d.helmet === "no" || d.vest === "no") return "bad";
  if (d.helmet === "yes" && d.vest === "yes") return "ok";
  return "unknown";
}

function boxColor(d: InspectionDetection): string {
  if (d.label !== "worker") return d.label === "hazard" ? COLOR_BAD : COLOR_EQUIPMENT;
  const s = workerStatus(d);
  return s === "ok" ? COLOR_OK : s === "bad" ? COLOR_BAD : COLOR_UNKNOWN;
}

function tristateText(v: Tristate | undefined): string {
  if (v === "yes") return "Yes";
  if (v === "no") return "No";
  return "Unclear";
}

function tristateVariant(v: Tristate | undefined): BadgeVariant {
  if (v === "yes") return "success";
  if (v === "no") return "danger";
  return "warning";
}

function readAsDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error ?? new Error("Could not read the file."));
    reader.readAsDataURL(file);
  });
}

function loadImage(file: File): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      URL.revokeObjectURL(url);
      resolve(img);
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("Could not open that image. Try a JPG or PNG."));
    };
    img.src = url;
  });
}

/** Returns a data URL small enough to pass the proxy: the original if it is already small, else a resized JPEG. */
async function prepareUpload(file: File): Promise<string> {
  const img = await loadImage(file);
  const longSide = Math.max(img.naturalWidth, img.naturalHeight);
  if (file.size <= 1.5 * 1024 * 1024 && longSide <= UPLOAD_LONG_SIDE) return readAsDataUrl(file);
  const scale = Math.min(1, UPLOAD_LONG_SIDE / longSide);
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(img.naturalWidth * scale));
  canvas.height = Math.max(1, Math.round(img.naturalHeight * scale));
  const ctx = canvas.getContext("2d");
  if (!ctx) return readAsDataUrl(file);
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
  let quality = 0.9;
  let out = canvas.toDataURL("image/jpeg", quality);
  while (out.length * 0.75 > UPLOAD_TARGET_BYTES && quality > 0.5) {
    quality -= 0.1;
    out = canvas.toDataURL("image/jpeg", quality);
  }
  return out;
}

export function ImageInspectorView() {
  const { notify } = useToast();
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [settings, setSettings] = useState<SettingsStatus | null>(null);
  const [provider, setProvider] = useState("mock_demo");
  const [file, setFile] = useState<File | null>(null);
  const [localPreview, setLocalPreview] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ImageInspection | null>(null);
  const [showBoxes, setShowBoxes] = useState(true);
  const [highlighted, setHighlighted] = useState<number | null>(null);
  const [robustnessTest, setRobustnessTest] = useState(false);
  const [progressMsg, setProgressMsg] = useState<string | null>(null);
  const [occlusionTest, setOcclusionTest] = useState(false);
  const [modelName, setModelName] = useState<string>("");
  const [samples, setSamples] = useState<{ file: string; label: string }[]>([]);

  useEffect(() => {
    fetch("/samples/samples.json")
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => setSamples(Array.isArray(d?.samples) ? d.samples : []))
      .catch(() => setSamples([]));
  }, []);

  useEffect(() => {
    const configured = settings?.providers[provider]?.default_model;
    const options = MODEL_OPTIONS[provider] ?? [];
    setModelName(configured && options.includes(configured) ? configured : options[0] ?? "");
  }, [provider, settings]);

  async function loadSample(sample: { file: string; label: string }) {
    try {
      const blob = await fetch(`/samples/${sample.file}`).then((r) => {
        if (!r.ok) throw new Error();
        return r.blob();
      });
      pickFile(new File([blob], sample.file, { type: blob.type || "image/png" }));
    } catch {
      notify("Could not load that sample photo.", "error");
    }
  }

  useEffect(() => {
    api
      .settings()
      .then((s) => {
        setSettings(s);
        const live = ["gemini", "openai", "anthropic"].find((p) => s.providers[p]?.configured);
        setProvider(live ?? "mock_demo");
      })
      .catch(() => setSettings(null));
  }, []);

  useEffect(() => {
    if (!file) {
      setLocalPreview(null);
      return;
    }
    const url = URL.createObjectURL(file);
    setLocalPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  const pickFile = useCallback(
    (f: File | undefined | null) => {
      if (!f) return;
      if (!f.type.startsWith("image/")) {
        notify("Please choose an image file (JPG, PNG or WebP).", "error");
        return;
      }
      if (f.size > MAX_BYTES) {
        notify("That image is over 40 MB. Please pick a smaller one.", "error");
        return;
      }
      setFile(f);
      setResult(null);
      setError(null);
    },
    [notify]
  );

  async function runInspection() {
    if (!file) return;
    setRunning(true);
    setError(null);
    try {
      const image_base64 = await prepareUpload(file);
      const job = await api.inspectImage({
        image_base64,
        provider,
        model_name: modelName || undefined,
        robustness_test: robustnessTest,
        occlusion_test: occlusionTest,
      });
      setProgressMsg(job.message ?? "Queued…");
      const done = await waitForJob(job.job_id, {
        intervalMs: 1500,
        timeoutMs: 6 * 60 * 1000,
        onUpdate: (j) => setProgressMsg(j.message ?? null),
      });
      if (done.status === "failed" || !done.result) {
        throw new Error(done.error || "The inspection failed. Try again.");
      }
      const res = done.result as unknown as ImageInspection;
      setResult(res);
      if (res.error) setError(res.error);
      else notify(`Inspection complete: ${res.detections.length} objects found`, "success");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Inspection failed.");
    } finally {
      setRunning(false);
      setProgressMsg(null);
    }
  }

  function clearAll() {
    setFile(null);
    setResult(null);
    setError(null);
    if (inputRef.current) inputRef.current.value = "";
  }

  const boxed = useMemo(
    () => (result?.detections ?? []).map((d, idx) => ({ d, idx })).filter((x) => x.d.box),
    [result]
  );
  const workers = (result?.detections ?? []).filter((d) => d.label === "worker");
  const providerOptions = ["gemini", "openai", "anthropic", "mock_demo"];

  return (
    <div className="flex flex-col gap-6">
      <LabCard className="flex flex-col gap-5">
        <SectionHeader
          eyebrow="Real-world photos"
          title="Inspect Your Own Image"
          subtitle="Upload a site photo and run the same eight safety checks the benchmark tests models on"
        />

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-3.5 items-end">
          <div className="lg:col-span-4 flex flex-col gap-1.5">
            <span className="text-[12px] font-semibold text-[var(--text-secondary)]">Image</span>
            <input
              ref={inputRef}
              type="file"
              accept="image/*"
              className="hidden"
              onChange={(e) => pickFile(e.target.files?.[0])}
            />
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => inputRef.current?.click()}
                className="lab-input flex-1 min-w-0 inline-flex items-center gap-2 text-left"
              >
                <ImageUp className="h-4 w-4 shrink-0 text-[var(--text-muted)]" />
                <span className="truncate">{file ? file.name : "Choose a photo…"}</span>
              </button>
              {file && (
                <button
                  type="button"
                  onClick={clearAll}
                  aria-label="Remove image"
                  className="h-[40px] w-[40px] shrink-0 rounded-[12px] border border-[var(--hairline)] bg-[var(--bg-1)] flex items-center justify-center text-[var(--text-secondary)] hover:bg-[var(--bg-3)]"
                >
                  <X className="h-4 w-4" />
                </button>
              )}
            </div>
          </div>

          <label className="flex flex-col gap-1.5 lg:col-span-3">
            <span className="text-[12px] font-semibold text-[var(--text-secondary)]">Provider</span>
            <select value={provider} onChange={(e) => setProvider(e.target.value)} className="lab-select w-full">
              {providerOptions.map((p) => {
                const info = settings?.providers[p];
                const ready = p === "mock_demo" || info?.configured;
                return (
                  <option key={p} value={p} disabled={!ready}>
                    {PROVIDER_LABELS[p]}
                    {ready ? "" : " (no API key)"}
                  </option>
                );
              })}
            </select>
          </label>

          <label className="flex flex-col gap-1.5 lg:col-span-2">
            <span className="text-[12px] font-semibold text-[var(--text-secondary)]">Model</span>
            <select
              value={modelName}
              onChange={(e) => setModelName(e.target.value)}
              disabled={provider === "mock_demo"}
              className="lab-select w-full"
            >
              {(MODEL_OPTIONS[provider] ?? []).map((m) => (
                <option key={m} value={m}>
                  {m}
                  {MODEL_NOTES[m] ? ` (${MODEL_NOTES[m]})` : ""}
                </option>
              ))}
            </select>
          </label>

          <button
            type="button"
            onClick={runInspection}
            disabled={!file || running}
            className="lg:col-span-3 h-[40px] inline-flex items-center justify-center gap-2 px-4 rounded-[12px] bg-[var(--blue)] text-white text-[13px] font-semibold hover:bg-[var(--blue-hover)] active:scale-[0.99] disabled:opacity-50 transition-all duration-150 shadow-xs"
          >
            <ScanSearch className={`h-4 w-4 shrink-0 ${running ? "animate-pulse" : ""}`} />
            <span className="truncate">{running ? "Inspecting…" : "Run Safety Inspection"}</span>
          </button>
        </div>

        {samples.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 text-[12px]">
            <span className="text-[var(--text-muted)]">Try a sample:</span>
            {samples.map((s) => (
              <button
                key={s.file}
                type="button"
                onClick={() => loadSample(s)}
                className="rounded-full border border-[var(--hairline-strong)] bg-[var(--bg-1)] px-3 py-1 font-medium text-[var(--text-strong)] hover:bg-[var(--bg-3)]"
              >
                {s.label}
              </button>
            ))}
          </div>
        )}

        <div className="flex flex-col gap-2">
        <label className="inline-flex items-start gap-2 text-[12px] text-[var(--text-strong)] cursor-pointer select-none">
          <input
            type="checkbox"
            checked={robustnessTest}
            onChange={(e) => setRobustnessTest(e.target.checked)}
            disabled={provider === "mock_demo"}
            className="mt-0.5 h-3.5 w-3.5 rounded border-[var(--hairline-strong)]"
          />
          <span>
            <span className="font-semibold">CCTV robustness test</span>
            <span className="text-[var(--text-muted)]">
              {" "}— also inspect a degraded copy (blur, low resolution, compression, noise) and show which answers
              change. Uses a second model call.
            </span>
          </span>
        </label>
        <label className="inline-flex items-start gap-2 text-[12px] text-[var(--text-strong)] cursor-pointer select-none">
          <input
            type="checkbox"
            checked={occlusionTest}
            onChange={(e) => setOcclusionTest(e.target.checked)}
            disabled={provider === "mock_demo"}
            className="mt-0.5 h-3.5 w-3.5 rounded border-[var(--hairline-strong)]"
          />
          <span>
            <span className="font-semibold">Occlusion honesty test</span>
            <span className="text-[var(--text-muted)]">
              {" "}— hide the heads of workers the model judged confidently and check it answers “Cannot be
              determined” instead of guessing. Uses one more model call.
            </span>
          </span>
        </label>
        </div>

        {provider === "mock_demo" && (
          <p className="text-[12px] text-[var(--text-muted)]">
            Demo mode does not look at the image. Add <code className="font-mono">GEMINI_API_KEY</code> (or an
            OpenAI / Anthropic key) to the backend <code className="font-mono">.env</code> for real detections.
          </p>
        )}
        {error && <ErrorBanner message={error} onRetry={file ? runInspection : undefined} />}
      </LabCard>

      <section className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
        <LabCard className="lg:col-span-8 flex flex-col gap-4">
          <SectionHeader
            title="Detections"
            subtitle={
              result
                ? `${result.detections.length} objects · ${PROVIDER_LABELS[result.provider] ?? result.provider} · ${result.model_name}`
                : "Boxes: green = PPE ok, pink = missing PPE, orange = unclear, violet = equipment"
            }
            action={
              result && (
                <div className="flex flex-wrap items-center gap-3">
                {!result.is_mock && (
                  <ExportReportButton
                    result={result}
                    colorFor={(i) => boxColor(result.detections[i])}
                    categoryLabels={CATEGORY_LABELS}
                  />
                )}
                <label className="inline-flex items-center gap-1.5 text-[12px] text-[var(--text-strong)] cursor-pointer select-none">
                  <input
                    type="checkbox"
                    checked={showBoxes}
                    onChange={(e) => setShowBoxes(e.target.checked)}
                    className="h-3.5 w-3.5 rounded border-[var(--hairline-strong)]"
                  />
                  Show boxes
                </label>
                </div>
              )
            }
          />

          {result ? (
            <BboxOverlayImage
              src={result.image_url}
              alt="Uploaded site photo"
              bboxes={boxed.map((x) => x.d.box as number[])}
              boxLabels={boxed.map((x) => `${x.d.id} ${x.d.label.replace(/_/g, " ")}`)}
              boxColors={boxed.map((x) => boxColor(x.d))}
              showBoxes={showBoxes}
              highlightedIndex={highlighted}
              onHoverBox={setHighlighted}
              lightboxTitle={`Inspection ${result.inspection_id}`}
            />
          ) : (
            <div
              role="button"
              tabIndex={0}
              onClick={() => inputRef.current?.click()}
              onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && inputRef.current?.click()}
              onDragOver={(e) => {
                e.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragging(false);
                pickFile(e.dataTransfer.files?.[0]);
              }}
              className={`relative aspect-video w-full overflow-hidden rounded-[14px] border border-dashed cursor-pointer transition-colors ${
                dragging ? "border-[var(--blue)] bg-[var(--blue)]/8" : "border-[var(--hairline-strong)] bg-[var(--bg-1)]/75"
              }`}
            >
              {localPreview ? (
                <>
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={localPreview} alt="Selected photo" className="w-full h-full object-contain" />
                  {running && (
                    <div className="absolute inset-0 bg-black/40 flex items-center justify-center">
                      <span className="rounded-full bg-[var(--bg-0)] px-4 py-1.5 text-[12px] font-mono animate-pulse">
                        {progressMsg ?? "Model is inspecting the photo…"}
                      </span>
                    </div>
                  )}
                </>
              ) : (
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-2.5 p-6 text-center">
                  <div className="h-11 w-11 rounded-xl bg-[var(--bg-2)] border border-[var(--hairline)] flex items-center justify-center text-[var(--text-muted)]">
                    <ImageUp className="h-5 w-5" />
                  </div>
                  <p className="text-[13px] font-medium text-[var(--text-secondary)]">
                    Drop a warehouse, factory or construction photo here
                  </p>
                  <p className="text-[12px] text-[var(--text-muted)]">or click to browse · JPG, PNG, WebP up to 40 MB (large photos are resized before upload)</p>
                </div>
              )}
            </div>
          )}

          {result && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
              {[
                ["Workers", result.counts.workers ?? 0],
                ["Forklifts", result.counts.forklifts ?? 0],
                ["Pallets", result.counts.pallets ?? 0],
                ["Extinguishers", result.counts.fire_extinguishers ?? 0],
              ].map(([label, value]) => (
                <div key={String(label)} className="lab-well rounded-[12px] px-3.5 py-2.5">
                  <span className="block text-[11px] font-medium text-[var(--text-muted)]">{label}</span>
                  <span className="font-mono text-[14px] font-semibold text-[var(--text-primary)] tabular-nums">{value}</span>
                </div>
              ))}
            </div>
          )}
        </LabCard>

        <LabCard className="lg:col-span-4 flex flex-col gap-4">
          <SectionHeader
            title="Verdict"
            action={
              result?.overall_risk && (
                <StatusBadge variant={RISK_BADGE[result.overall_risk]}>
                  {result.overall_risk.toUpperCase()} RISK
                </StatusBadge>
              )
            }
          />
          {result ? (
            <>
              {result.summary && <p className="text-[13px] leading-relaxed text-[var(--text-strong)]">{result.summary}</p>}
              <div className="grid grid-cols-3 gap-2">
                <div className="lab-well rounded-[12px] px-3 py-2 min-w-0">
                  <Users className="h-3.5 w-3.5 text-[var(--green-text)]" />
                  <span className="block mt-1 font-mono text-[15px] font-semibold tabular-nums">{result.ppe.compliant}</span>
                  <span className="block truncate text-[11px] text-[var(--text-muted)]">PPE ok</span>
                </div>
                <div className="lab-well rounded-[12px] px-3 py-2 min-w-0">
                  <HardHat className="h-3.5 w-3.5 text-[var(--red-text)]" />
                  <span className="block mt-1 font-mono text-[15px] font-semibold tabular-nums">{result.ppe.missing_ppe}</span>
                  <span className="block truncate text-[11px] text-[var(--text-muted)]">Missing PPE</span>
                </div>
                <div className="lab-well rounded-[12px] px-3 py-2 min-w-0">
                  <AlertTriangle className="h-3.5 w-3.5 text-[var(--orange-text)]" />
                  <span className="block mt-1 font-mono text-[15px] font-semibold tabular-nums">{result.ppe.undetermined}</span>
                  <span className="block truncate text-[11px] text-[var(--text-muted)]">Unclear</span>
                </div>
              </div>
              {(result.ppe.lookalikes > 0 || result.ppe.occluded > 0) && (
                <p className="text-[12px] text-[var(--text-secondary)]">
                  {result.ppe.lookalikes > 0 && `${result.ppe.lookalikes} wearing PPE look-alikes. `}
                  {result.ppe.occluded > 0 && `${result.ppe.occluded} partly hidden.`}
                </p>
              )}
              <p className="text-[11px] text-[var(--text-muted)]">
                {result.is_mock ? "Demo output — no model was called." : "Model opinion, not verified ground truth."}
                {result.latency_ms != null && ` · ${(result.latency_ms / 1000).toFixed(1)}s`}
                {result.estimated_cost_usd != null && ` · $${result.estimated_cost_usd.toFixed(5)}`}
              </p>
            </>
          ) : (
            <p className="text-[13px] text-[var(--text-muted)]">Upload a photo and run the inspection to see results.</p>
          )}
        </LabCard>
      </section>

      {result && (
        <section className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
          <LabCard className="lg:col-span-6 flex flex-col gap-3">
            <SectionHeader title="Workers" subtitle={`${workers.length} detected · hover a row to highlight`} />
            {workers.length === 0 ? (
              <p className="text-[13px] text-[var(--text-muted)]">No workers detected.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-[12px]">
                  <thead>
                    <tr className="text-left text-[var(--text-muted)]">
                      <th className="py-1.5 pr-2 font-medium">ID</th>
                      <th className="py-1.5 pr-2 font-medium">Hard hat</th>
                      <th className="py-1.5 pr-2 font-medium">Hi-vis vest</th>
                      <th className="py-1.5 pr-2 font-medium">Hands</th>
                      <th className="py-1.5 font-medium">Visible</th>
                    </tr>
                  </thead>
                  <tbody>
                    {workers.map((w) => {
                      const boxIdx = boxed.findIndex((x) => x.d === w);
                      return (
                        <tr
                          key={w.id}
                          onMouseEnter={() => boxIdx >= 0 && setHighlighted(boxIdx)}
                          onMouseLeave={() => setHighlighted(null)}
                          className={`border-t border-[var(--hairline)] ${highlighted === boxIdx && boxIdx >= 0 ? "bg-[var(--fill)]" : ""}`}
                          title={w.notes ?? undefined}
                        >
                          <td className="py-2 pr-2 font-mono font-semibold" style={{ color: boxColor(w) }}>{w.id}</td>
                          <td className="py-2 pr-2"><StatusBadge variant={tristateVariant(w.helmet)}>{tristateText(w.helmet)}</StatusBadge></td>
                          <td className="py-2 pr-2"><StatusBadge variant={tristateVariant(w.vest)}>{tristateText(w.vest)}</StatusBadge></td>
                          <td className="py-2 pr-2"><StatusBadge variant={tristateVariant(w.hands_visible)}>{tristateText(w.hands_visible)}</StatusBadge></td>
                          <td className="py-2">
                            <span className="text-[var(--text-secondary)]">{w.visibility ? VISIBILITY_TEXT[w.visibility] : "—"}</span>
                            {w.ppe_lookalike && (
                              <StatusBadge variant="violet" className="ml-1">look-alike</StatusBadge>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </LabCard>

          <LabCard className="lg:col-span-6 flex flex-col gap-3">
            <SectionHeader title="Violations" subtitle={`${result.violations.length} found`} />
            {result.violations.length === 0 && <p className="text-[13px] text-[var(--text-muted)]">No violations reported.</p>}
            <ul className="flex flex-col gap-2.5">
              {result.violations.map((v, i) => (
                <li key={i} className="lab-well rounded-[12px] px-3.5 py-2.5 flex gap-2.5">
                  <ShieldAlert className="h-4 w-4 mt-0.5 shrink-0 text-[var(--red-text)]" />
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="text-[13px] font-semibold">{v.type.replace(/_/g, " ")}</span>
                      <StatusBadge variant={RISK_BADGE[v.severity]}>{v.severity}</StatusBadge>
                      {v.object_ids.map((id) => (
                        <span key={id} className="font-mono text-[11px] text-[var(--text-muted)]">{id}</span>
                      ))}
                    </div>
                    {v.description && <p className="text-[12px] text-[var(--text-secondary)] mt-0.5">{v.description}</p>}
                  </div>
                </li>
              ))}
            </ul>
          </LabCard>
        </section>
      )}

      {result && (
        <section className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
          <LabCard className="lg:col-span-8 flex flex-col gap-3">
            <SectionHeader title="The Eight Benchmark Checks" subtitle="Same capability families as the synthetic benchmark" />
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
              {result.checks.map((c) => (
                <div key={c.category} className="lab-well rounded-[12px] px-3.5 py-3">
                  <div className="eyebrow text-[var(--text-muted)]">{CATEGORY_LABELS[c.category] ?? c.category}</div>
                  <p className="text-[12px] text-[var(--text-secondary)] mt-0.5">{c.question}</p>
                  <p className="text-[14px] font-semibold text-[var(--text-primary)] mt-1">{c.answer ?? "—"}</p>
                  {c.reasoning && <p className="text-[12px] text-[var(--text-muted)] mt-0.5">{c.reasoning}</p>}
                </div>
              ))}
            </div>
          </LabCard>

          <QualityCard quality={result.quality} className="lg:col-span-4" />
        </section>
      )}

      {result?.robustness && <RobustnessCard report={result.robustness} cleanUrl={result.image_url} />}

      {result?.occlusion && <OcclusionCard report={result.occlusion} cleanUrl={result.image_url} />}

      {result && !result.is_mock && !result.error && <TruthLabelCard result={result} />}
    </div>
  );
}

function QualityCard({ quality, className = "" }: { quality: ImageQuality; className?: string }) {
  const stats: [string, string][] = [
    ["Resolution", `${quality.width}×${quality.height}`],
    ["Brightness", `${Math.round((quality.brightness / 255) * 100)}%`],
    ["Contrast", quality.contrast.toFixed(0)],
    ["Sharpness", quality.sharpness.toFixed(0)],
  ];
  return (
    <LabCard className={`flex flex-col gap-3 ${className}`}>
      <SectionHeader
        title="Photo Quality"
        subtitle="Camera conditions that make vision models less reliable"
        action={<StatusBadge variant={QUALITY_BADGE[quality.rating]}>{quality.rating.toUpperCase()} · {quality.score}</StatusBadge>}
      />
      <div className="grid grid-cols-2 gap-2">
        {stats.map(([label, value]) => (
          <div key={label} className="lab-well rounded-[12px] px-3 py-2">
            <span className="block text-[11px] text-[var(--text-muted)]">{label}</span>
            <span className="font-mono text-[13px] font-semibold tabular-nums">{value}</span>
          </div>
        ))}
      </div>
      {quality.warnings.length > 0 ? (
        <ul className="flex flex-col gap-1.5">
          {quality.warnings.map((w) => (
            <li key={w} className="flex gap-2 text-[12px] text-[var(--orange-text)]">
              <AlertTriangle className="h-3.5 w-3.5 mt-0.5 shrink-0" />
              {w}
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-[12px] text-[var(--text-muted)]">No quality problems detected.</p>
      )}
    </LabCard>
  );
}

function RobustnessCard({ report, cleanUrl }: { report: RobustnessReport; cleanUrl: string }) {
  const pct = report.stable_ratio == null ? null : Math.round(report.stable_ratio * 100);
  const variant: BadgeVariant = pct == null ? "neutral" : pct >= 85 ? "success" : pct >= 60 ? "warning" : "danger";
  return (
    <LabCard className="flex flex-col gap-4">
      <SectionHeader
        eyebrow="Camera-realism stress test"
        title="Does the Model Still See It on a CCTV Feed?"
        subtitle="Same photo, degraded like a cheap security camera; answers compared side by side"
        action={
          pct != null && (
            <StatusBadge variant={variant}>
              <Camera className="h-3 w-3" />
              {report.stable}/{report.total} answers unchanged ({pct}%)
            </StatusBadge>
          )
        }
      />
      {report.error && <ErrorBanner message={`Degraded run failed: ${report.error}`} />}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        <div className="lg:col-span-5 grid grid-cols-2 gap-2">
          {[
            ["Original", cleanUrl],
            ["CCTV-degraded", report.image_url],
          ].map(([label, url]) => (
            <figure key={label} className="flex flex-col gap-1">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={assetUrl(url)} alt={label} className="w-full aspect-video object-contain rounded-[10px] border border-[var(--hairline)] bg-[var(--bg-0)]" />
              <figcaption className="text-[11px] text-[var(--text-muted)]">{label}</figcaption>
            </figure>
          ))}
        </div>
        <div className="lg:col-span-7 overflow-x-auto">
          <table className="w-full text-[12px]">
            <thead>
              <tr className="text-left text-[var(--text-muted)]">
                <th className="py-1.5 pr-2 font-medium">Check</th>
                <th className="py-1.5 pr-2 font-medium">Original</th>
                <th className="py-1.5 pr-2 font-medium">CCTV</th>
                <th className="py-1.5 font-medium"></th>
              </tr>
            </thead>
            <tbody>
              {report.items.map((i) => (
                <tr key={i.item} className="border-t border-[var(--hairline)] align-top">
                  <td className="py-2 pr-2 font-medium whitespace-nowrap">{itemLabel(i.item)}</td>
                  <td className="py-2 pr-2 text-[var(--text-secondary)]">{valueText(i.clean)}</td>
                  <td className="py-2 pr-2 text-[var(--text-secondary)]">{valueText(i.degraded)}</td>
                  <td className="py-2">
                    <StatusBadge variant={i.changed ? "danger" : "success"}>{i.changed ? "changed" : "same"}</StatusBadge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </LabCard>
  );
}
