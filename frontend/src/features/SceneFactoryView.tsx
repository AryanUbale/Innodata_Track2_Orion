"use client";

import React, { useEffect, useRef, useState } from "react";
import { Check, Copy, Download, FileJson, Layers, Sparkles } from "lucide-react";
import { BboxOverlayImage } from "@/components/BboxOverlayImage";
import {
  EmptyState,
  ErrorBanner,
  LabCard,
  SectionHeader,
  StatusBadge,
  useToast,
} from "@/components/ui";
import { api, assetUrl, waitForJob } from "@/services/api";
import { DatasetSummary, Job } from "@/types/siteguard";

interface SceneObjectSummary {
  object_id: string;
  object_class: string;
  bbox?: { x1: number; y1: number; x2: number; y2: number };
  region_visibility?: { whole?: number };
}

export function SceneFactoryView({
  datasets,
  onRefresh,
}: {
  datasets: DatasetSummary[];
  onRefresh: () => void;
}) {
  const { notify } = useToast();
  const [seed, setSeed] = useState(42);
  const [difficulty, setDifficulty] = useState("medium");
  const [environment, setEnvironment] = useState("warehouse");
  const [lighting, setLighting] = useState("normal");
  const [showMarked, setShowMarked] = useState(false);
  const [showBoxes, setShowBoxes] = useState(true);
  const [highlightedBox, setHighlightedBox] = useState<number | null>(null);

  const [preview, setPreview] = useState<{
    image_url: string;
    marked_image_url: string;
    scene: Record<string, unknown>;
  } | null>(null);
  const [loadingPreview, setLoadingPreview] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);

  const [datasetId, setDatasetId] = useState("siteguard_lab_v1");
  const [scenesPerDiff, setScenesPerDiff] = useState(6);
  const [cfGroups, setCfGroups] = useState(3);
  const [building, setBuilding] = useState(false);
  const [buildJob, setBuildJob] = useState<Job | null>(null);
  const [buildError, setBuildError] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [copiedJson, setCopiedJson] = useState(false);
  const buildPollRef = useRef<AbortController | null>(null);

  useEffect(() => {
    return () => {
      buildPollRef.current?.abort();
    };
  }, []);

  async function handlePreview() {
    if (loadingPreview) return;
    setLoadingPreview(true);
    setPreviewError(null);
    try {
      const res = await api.previewScene({ seed, difficulty, environment, lighting });
      setPreview(res);
      setHighlightedBox(null);
      notify(`Rendered ${environment} scene (seed ${seed})`, "success");
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setPreviewError(msg);
      notify("Failed to render scene preview", "error");
    } finally {
      setLoadingPreview(false);
    }
  }

  async function handleBuildDataset() {
    if (building) return;
    buildPollRef.current?.abort();
    const controller = new AbortController();
    buildPollRef.current = controller;

    setBuilding(true);
    setBuildError(null);
    setBuildJob(null);
    setStatusMsg("Queuing scene synthesis, 8-category task derivation, and independent validation…");
    try {
      const queued = await api.buildDataset({
        dataset_id: datasetId,
        name: `SiteGuard ${datasetId}`,
        scenes_per_difficulty: scenesPerDiff,
        counterfactual_groups: cfGroups,
        base_seed: seed,
      });
      setBuildJob(queued);
      const finished = await waitForJob(queued.job_id, {
        signal: controller.signal,
        onUpdate: setBuildJob,
      });
      if (finished.status === "failed") {
        throw new Error(finished.error || "The dataset worker failed.");
      }
      const q = finished.result?.quality_report;
      if (!q) {
        throw new Error("Dataset build completed without a quality report.");
      }
      setStatusMsg(
        `Dataset '${datasetId}' built: ${q.total_scenes} scenes, ${q.accepted_tasks}/${q.total_generated_tasks} accepted (${(
          q.acceptance_rate * 100
        ).toFixed(1)}%).`
      );
      notify(`Dataset '${datasetId}' validated (${q.accepted_tasks} tasks)`, "success");
      onRefresh();
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") return;
      const msg = err instanceof Error ? err.message : String(err);
      setBuildError(msg);
      setStatusMsg(null);
      notify("Dataset build failed", "error");
    } finally {
      if (buildPollRef.current === controller) buildPollRef.current = null;
      setBuilding(false);
    }
  }

  async function handleCopyManifest() {
    if (!preview) return;
    try {
      await navigator.clipboard.writeText(JSON.stringify(preview.scene, null, 2));
      setCopiedJson(true);
      notify("Copied scene JSON manifest", "info");
      setTimeout(() => setCopiedJson(false), 1800);
    } catch {
      notify("Clipboard copy unavailable", "error");
    }
  }

  const sceneObjects = ((preview?.scene?.objects as SceneObjectSummary[]) || []).filter((o) => o.bbox);
  const previewBoxes = sceneObjects.map((o) => [o.bbox!.x1, o.bbox!.y1, o.bbox!.x2, o.bbox!.y2]);
  const previewLabels = sceneObjects.map((o) => o.object_id);
  const relationshipsCount = Array.isArray(preview?.scene?.relationships)
    ? preview.scene.relationships.length
    : 0;
  const meta = (preview?.scene?.metadata as Record<string, unknown>) || {};
  const minVisibility = sceneObjects.length
    ? Math.min(...sceneObjects.map((o) => o.region_visibility?.whole ?? 1))
    : 1;

  return (
    <div className="flex flex-col gap-6">
      {/* 1. Procedural Single-Scene Controls Toolbar */}
      <LabCard className="flex flex-col gap-5">
        <SectionHeader
          eyebrow="Scene synthesizer"
          title="Procedural 2.5D Scene Synthesizer"
          subtitle="Deterministic layout rendering with pixel-exact occlusion masks"
          action={
            <label className="inline-flex items-center gap-2 rounded-full border border-[var(--hairline)] bg-[var(--bg-1)] px-3.5 py-1.5 text-[12px] font-medium text-[var(--text-strong)] cursor-pointer select-none hover:bg-[var(--bg-3)] transition-colors">
              <input
                type="checkbox"
                checked={showMarked}
                onChange={(e) => setShowMarked(e.target.checked)}
                className="h-3.5 w-3.5 rounded border-[var(--hairline-strong)]"
              />
              Show worker callout badges [A/B/C]
            </label>
          }
        />

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-12 gap-3.5 items-end">
          <label className="flex flex-col gap-1.5 lg:col-span-2">
            <span className="text-[12px] font-semibold text-[var(--text-secondary)]">
              Random Seed
            </span>
            <input
              type="number"
              value={seed}
              onChange={(e) => setSeed(Number(e.target.value))}
              className="lab-input w-full tabular-nums"
            />
          </label>

          <label className="flex flex-col gap-1.5 lg:col-span-3">
            <span className="text-[12px] font-semibold text-[var(--text-secondary)]">
              Difficulty
            </span>
            <select
              value={difficulty}
              onChange={(e) => setDifficulty(e.target.value)}
              className="lab-select w-full"
            >
              <option value="easy">EASY (Low clutter, clear)</option>
              <option value="medium">MEDIUM (Moderate occlusion)</option>
              <option value="hard">HARD (Dense clutter, occlusion)</option>
            </select>
          </label>

          <label className="flex flex-col gap-1.5 lg:col-span-2">
            <span className="text-[12px] font-semibold text-[var(--text-secondary)]">
              Environment
            </span>
            <select
              value={environment}
              onChange={(e) => setEnvironment(e.target.value)}
              className="lab-select w-full"
            >
              <option value="warehouse">Warehouse Floor</option>
              <option value="loading_dock">Loading Dock</option>
              <option value="assembly_zone">Assembly Zone</option>
            </select>
          </label>

          <label className="flex flex-col gap-1.5 lg:col-span-2">
            <span className="text-[12px] font-semibold text-[var(--text-secondary)]">
              Lighting
            </span>
            <select
              value={lighting}
              onChange={(e) => setLighting(e.target.value)}
              className="lab-select w-full"
            >
              <option value="normal">Normal Industrial</option>
              <option value="dim">Dim Overhead Pools</option>
              <option value="glare">Directional Glare</option>
            </select>
          </label>

          <button
            type="button"
            onClick={handlePreview}
            disabled={loadingPreview}
            className="lg:col-span-3 h-[40px] inline-flex items-center justify-center gap-2 px-4 rounded-[12px] bg-[var(--blue)] text-white text-[13px] font-semibold hover:bg-[var(--blue-hover)] active:scale-[0.99] disabled:opacity-50 transition-all duration-150 shadow-xs"
          >
            <Sparkles className="h-4 w-4 shrink-0" />
            <span className="truncate">{loadingPreview ? "Rendering 2.5D Scene..." : "Render Preview Scene"}</span>
          </button>
        </div>

        {previewError && <ErrorBanner message={previewError} onRetry={handlePreview} />}
      </LabCard>

      {/* 2. Main Split: Visual Stage (8 cols) + Ground-Truth Manifest Well (4 cols) */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
        <LabCard className="lg:col-span-8 flex flex-col gap-4">
          <SectionHeader
            title="Rendered Output & Pixel-Verified Stage"
            action={
              <div className="flex flex-wrap items-center gap-2.5">
                {preview && (
                  <StatusBadge variant="info">
                    {String(meta.environment ?? environment).toUpperCase()} •{" "}
                    {String(meta.difficulty ?? difficulty).toUpperCase()} • SEED {String(meta.seed ?? seed)}
                  </StatusBadge>
                )}
                {preview && (
                  <div className="flex items-center gap-2.5 text-xs">
                    <div className="inline-flex rounded-[10px] bg-[var(--bg-1)] border border-[var(--hairline)] p-0.5 text-[12px]">
                      <button
                        type="button"
                        onClick={() => setShowMarked(false)}
                        className={`px-2.5 py-1 rounded-[8px] font-medium transition ${
                          !showMarked ? "bg-[var(--bg-2)] text-[var(--text-primary)] shadow-xs" : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                        }`}
                      >
                        Clean
                      </button>
                      <button
                        type="button"
                        onClick={() => setShowMarked(true)}
                        className={`px-2.5 py-1 rounded-[8px] font-medium transition ${
                          showMarked ? "bg-[var(--bg-2)] text-[var(--text-primary)] shadow-xs" : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                        }`}
                      >
                        Marked [A/B]
                      </button>
                    </div>

                    <label className="inline-flex items-center gap-1.5 text-[var(--text-strong)] cursor-pointer select-none">
                      <input
                        type="checkbox"
                        checked={showBoxes}
                        onChange={(e) => setShowBoxes(e.target.checked)}
                        className="h-3.5 w-3.5 rounded border-[var(--hairline-strong)]"
                      />
                      Object BBoxes
                    </label>
                  </div>
                )}
              </div>
            }
          />

          <BboxOverlayImage
            src={showMarked ? preview?.marked_image_url : preview?.image_url}
            alt="Synthetic Warehouse Scene"
            bboxes={previewBoxes}
            boxLabels={previewLabels}
            showBoxes={Boolean(preview) && showBoxes}
            highlightedIndex={highlightedBox}
            onHoverBox={setHighlightedBox}
            lightboxTitle={preview ? `Scene Preview — Seed ${String(meta.seed ?? seed)}` : "Scene Preview"}
          />

          {preview ? (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
              <div className="lab-well rounded-[12px] px-3.5 py-2.5">
                <span className="block text-[11px] font-medium text-[var(--text-muted)]">Objects</span>
                <span className="font-mono text-[14px] font-semibold text-[var(--text-primary)] tabular-nums">{sceneObjects.length}</span>
              </div>
              <div className="lab-well rounded-[12px] px-3.5 py-2.5">
                <span className="block text-[11px] font-medium text-[var(--text-muted)]">Relationships</span>
                <span className="font-mono text-[14px] font-semibold text-[var(--text-primary)] tabular-nums">{relationshipsCount}</span>
              </div>
              <div className="lab-well rounded-[12px] px-3.5 py-2.5">
                <span className="block text-[11px] font-medium text-[var(--text-muted)]">Visual dHash</span>
                <span className="font-mono text-[13px] font-medium text-[var(--blue)] truncate block">
                  {String(meta.visual_hash ?? "—")}
                </span>
              </div>
              <div className="lab-well rounded-[12px] px-3.5 py-2.5">
                <span className="block text-[11px] font-medium text-[var(--text-muted)]">Min Object Vis</span>
                <span className="font-mono text-[14px] font-semibold text-[var(--green-text)] tabular-nums">
                  {(minVisibility * 100).toFixed(1)}%
                </span>
              </div>
            </div>
          ) : (
            <p className="text-[13px] text-[var(--text-muted)]">
              Click <span className="text-[var(--text-primary)] font-semibold">Render Preview Scene</span> above to synthesize a 2.5D industrial scene and inspect its pixel-verified annotations.
            </p>
          )}
        </LabCard>

        {/* Ground-Truth Manifest Well */}
        <LabCard className="lg:col-span-4 flex flex-col gap-4">
          <SectionHeader
            title="Ground-Truth Manifest"
            action={
              <div className="flex items-center gap-2">
                <StatusBadge variant="info" className="tabular-nums">1280×720px</StatusBadge>
                {preview && (
                  <button
                    type="button"
                    onClick={handleCopyManifest}
                    className="inline-flex items-center gap-1 rounded-[10px] border border-[var(--hairline)] bg-[var(--bg-1)] px-2.5 py-1 text-[11px] font-medium text-[var(--text-strong)] hover:bg-[var(--bg-3)] transition"
                  >
                    {copiedJson ? <Check className="h-3 w-3 text-[var(--green-text)]" /> : <Copy className="h-3 w-3" />}
                    {copiedJson ? "Copied" : "Copy"}
                  </button>
                )}
              </div>
            }
          />

          {preview ? (
            <div className="flex-1 flex flex-col gap-3 min-h-0">
              <div className="max-h-[260px] overflow-y-auto space-y-1.5 pr-1">
                {sceneObjects.map((obj, idx) => (
                  <div
                    key={obj.object_id}
                    onMouseEnter={() => setHighlightedBox(idx)}
                    onMouseLeave={() => setHighlightedBox(null)}
                    className={`flex items-center justify-between rounded-[10px] px-3 py-2 text-[12px] border transition ${
                      highlightedBox === idx
                        ? "border-[var(--blue)]/50 bg-[var(--blue)]/10 text-[var(--text-primary)]"
                        : "border-[var(--hairline)] bg-[var(--bg-1)] text-[var(--text-secondary)]"
                    }`}
                  >
                    <span className="truncate font-medium">{obj.object_id}</span>
                    <span className="text-[var(--text-secondary)] tabular-nums">
                      vis {((obj.region_visibility?.whole ?? 1) * 100).toFixed(0)}%
                    </span>
                  </div>
                ))}
              </div>

              <details className="lab-well rounded-[12px] p-3 mt-auto">
                <summary className="cursor-pointer text-[12px] font-semibold text-[var(--blue)]">
                  Inspect Raw Scene JSON ({sceneObjects.length} objects)
                </summary>
                <pre className="mt-2 max-h-56 overflow-auto font-mono text-[11px] text-[var(--text-secondary)] leading-relaxed">
                  {JSON.stringify(preview.scene, null, 2)}
                </pre>
              </details>
            </div>
          ) : (
            <div className="flex-1 rounded-[14px] border border-dashed border-[var(--hairline-strong)] bg-[var(--bg-1)]/75 p-6 flex flex-col items-center justify-center text-center gap-2.5">
              <div className="h-10 w-10 rounded-xl bg-[var(--bg-2)] border border-[var(--hairline)] shadow-xs flex items-center justify-center text-[var(--text-muted)]">
                <FileJson className="h-4.5 w-4.5" />
              </div>
              <div>
                <p className="text-[13px] font-medium text-[var(--text-secondary)]">Awaiting scene synthesis</p>
                <p className="mt-1 text-[12px] text-[var(--text-muted)] max-w-[230px]">
                  Manifest JSON and per-object pixel visibility ratios appear after rendering a scene.
                </p>
              </div>
            </div>
          )}
        </LabCard>
      </section>

      {/* 3. Batch Dataset Factory + Registry */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
        <LabCard className="lg:col-span-5 flex flex-col justify-between gap-5">
          <div className="space-y-4">
            <SectionHeader
              eyebrow="Dataset builder"
              title="Batch Dataset Factory"
              subtitle="Generate stratified scenes + counterfactual triplets + quality audit"
            />

            <div className="space-y-3.5">
              <label className="flex flex-col gap-1.5">
                <span className="text-[12px] font-semibold text-[var(--text-secondary)]">
                  Dataset ID
                </span>
                <input
                  value={datasetId}
                  onChange={(e) => setDatasetId(e.target.value)}
                  className="lab-input w-full"
                />
              </label>
              <div className="grid grid-cols-2 gap-3">
                <label className="flex flex-col gap-1.5">
                  <span className="text-[12px] font-semibold text-[var(--text-secondary)]">
                    Scenes / Difficulty
                  </span>
                  <input
                    type="number"
                    min={1}
                    max={40}
                    value={scenesPerDiff}
                    onChange={(e) => setScenesPerDiff(Number(e.target.value))}
                    className="lab-input w-full tabular-nums"
                  />
                </label>
                <label className="flex flex-col gap-1.5">
                  <span className="text-[12px] font-semibold text-[var(--text-secondary)]">
                    CF Triplets
                  </span>
                  <input
                    type="number"
                    min={0}
                    max={20}
                    value={cfGroups}
                    onChange={(e) => setCfGroups(Number(e.target.value))}
                    className="lab-input w-full tabular-nums"
                  />
                </label>
              </div>
            </div>
          </div>

          <div className="space-y-3">
            <button
              type="button"
              onClick={handleBuildDataset}
              disabled={building || !datasetId.trim()}
              className="w-full h-[42px] inline-flex items-center justify-center gap-2 rounded-[12px] bg-[var(--ink)] text-[var(--lime)] hover:bg-[var(--ink-2)] active:scale-[0.99] disabled:opacity-50 px-4 text-[13px] font-semibold transition-all duration-150 shadow-xs"
            >
              <Layers className="h-4 w-4" />
              <span>{building ? "Building & Validating..." : "Build Validated Dataset"}</span>
            </button>

            {building && (
              <div className="lab-well rounded-[12px] p-3.5 space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2 text-[12px]">
                  <span className="font-medium text-[var(--green-text)]">
                    {buildJob?.message || "Queuing dataset build…"}
                  </span>
                  <span className="text-[var(--text-strong)] font-semibold tabular-nums">
                    {Math.round((buildJob?.progress ?? 0) * 100)}%
                  </span>
                </div>
                <div className="w-full h-1.5 bg-[var(--bg-2)] rounded-full overflow-hidden">
                  <div
                    className="h-full bg-[var(--green)] rounded-full transition-all duration-300"
                    style={{ width: `${Math.max(4, (buildJob?.progress ?? 0) * 100)}%` }}
                  />
                </div>
                <p className="text-[11px] text-[var(--text-muted)]">
                  Job {buildJob?.job_id ?? "pending"} • continues in the background if you leave this page.
                </p>
              </div>
            )}

            {statusMsg && !building && (
              <p className="lab-well rounded-[12px] px-3.5 py-2.5 text-[12px] font-medium text-[var(--blue)]">{statusMsg}</p>
            )}
            {buildError && <ErrorBanner message={buildError} onRetry={handleBuildDataset} />}
          </div>
        </LabCard>

        <LabCard className="lg:col-span-7 flex flex-col gap-4">
          <SectionHeader
            eyebrow="Corpus management"
            title="Generated Datasets Registry"
            subtitle="Validated task bundles ready for blinded model evaluation or ZIP export"
          />

          {datasets.length === 0 ? (
            <EmptyState
              title="No datasets built yet"
              description="Use the Batch Dataset Factory to generate a validated benchmark suite."
            />
          ) : (
            <div className="w-full overflow-x-auto rounded-[14px] border border-[var(--hairline)]">
              <table className="w-full text-left border-collapse">
                <thead className="bg-[var(--bg-1)] border-b border-[var(--hairline)]">
                  <tr>
                    <th className="px-3.5 py-2.5 text-[11px] font-semibold text-[var(--text-secondary)]">Dataset ID</th>
                    <th className="px-3.5 py-2.5 text-[11px] font-semibold text-[var(--text-secondary)] text-right">Scenes</th>
                    <th className="px-3.5 py-2.5 text-[11px] font-semibold text-[var(--text-secondary)] text-right">Accepted</th>
                    <th className="px-3.5 py-2.5 text-[11px] font-semibold text-[var(--text-secondary)]">Yield</th>
                    <th className="px-3.5 py-2.5 text-[11px] font-semibold text-[var(--text-secondary)] text-right">Export</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--hairline)]">
                  {datasets.map((ds) => {
                    const pct = (ds.acceptance_rate * 100).toFixed(1);
                    return (
                      <tr key={ds.dataset_id} className="hover:bg-[var(--bg-1)]/80 transition-colors duration-120">
                        <td className="px-3.5 py-3 text-[13px] font-semibold text-[var(--text-primary)]">{ds.dataset_id}</td>
                        <td className="px-3.5 py-3 text-[13px] text-[var(--text-secondary)] text-right tabular-nums">{ds.total_scenes}</td>
                        <td className="px-3.5 py-3 text-[13px] font-medium text-[var(--green-text)] text-right tabular-nums">
                          {ds.accepted_tasks}
                          <span className="text-[var(--text-muted)] font-normal"> / {ds.accepted_tasks + ds.rejected_tasks}</span>
                        </td>
                        <td className="px-3.5 py-3">
                          <div className="flex items-center gap-2">
                            <div className="w-16 h-1.5 bg-[var(--bg-1)] rounded-full overflow-hidden">
                              <div className="h-full bg-[var(--green)] rounded-full" style={{ width: `${pct}%` }} />
                            </div>
                            <span className="text-[12px] font-medium text-[var(--text-primary)] tabular-nums">{pct}%</span>
                          </div>
                        </td>
                        <td className="px-3.5 py-3 text-right">
                          <a
                            href={assetUrl(`/api/datasets/${ds.dataset_id}/export`)}
                            className="inline-flex items-center gap-1.5 rounded-[10px] border border-[var(--hairline)] bg-[var(--bg-1)] hover:bg-[var(--bg-3)] px-3 py-1.5 text-[12px] font-medium text-[var(--blue)] transition"
                          >
                            <Download className="h-3.5 w-3.5" />
                            Download ZIP
                          </a>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </LabCard>
      </section>
    </div>
  );
}
