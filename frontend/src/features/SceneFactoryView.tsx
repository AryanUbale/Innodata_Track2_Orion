"use client";

import React, { useState } from "react";
import { BboxOverlayImage } from "@/components/BboxOverlayImage";
import { api, assetUrl } from "@/services/api";
import { DatasetSummary } from "@/types/siteguard";

export function SceneFactoryView({
  datasets,
  onRefresh,
}: {
  datasets: DatasetSummary[];
  onRefresh: () => void;
}) {
  const [seed, setSeed] = useState(42);
  const [difficulty, setDifficulty] = useState("medium");
  const [environment, setEnvironment] = useState("warehouse");
  const [lighting, setLighting] = useState("normal");
  const [showMarked, setShowMarked] = useState(false);
  const [preview, setPreview] = useState<{ image_url: string; marked_image_url: string; scene: Record<string, unknown> } | null>(null);
  const [loadingPreview, setLoadingPreview] = useState(false);

  const [datasetId, setDatasetId] = useState("siteguard_lab_v1");
  const [scenesPerDiff, setScenesPerDiff] = useState(6);
  const [cfGroups, setCfGroups] = useState(3);
  const [building, setBuilding] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  async function handlePreview() {
    setLoadingPreview(true);
    try {
      const res = await api.previewScene({ seed, difficulty, environment, lighting });
      setPreview(res);
    } finally {
      setLoadingPreview(false);
    }
  }

  async function handleBuildDataset() {
    setBuilding(true);
    setStatusMsg("Generating scenes, deriving tasks, and running independent validation...");
    try {
      await api.buildDataset({
        dataset_id: datasetId,
        name: `SiteGuard ${datasetId}`,
        scenes_per_difficulty: scenesPerDiff,
        counterfactual_groups: cfGroups,
        base_seed: seed,
      });
      setStatusMsg(`Dataset '${datasetId}' generated and validated.`);
      onRefresh();
    } catch (err) {
      setStatusMsg(`Build failed: ${String(err)}`);
    } finally {
      setBuilding(false);
    }
  }

  const sceneObjects = (preview?.scene?.objects as Array<{ bbox?: { x1: number; y1: number; x2: number; y2: number } }>) || [];
  const previewBoxes = sceneObjects
    .filter((o) => o.bbox)
    .map((o) => [o.bbox!.x1, o.bbox!.y1, o.bbox!.x2, o.bbox!.y2]);

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-4 rounded-xl border border-slate-800 bg-[#0f1623] p-5 space-y-4">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-300">Single Scene Synthesizer</h2>
          <div className="space-y-3 text-xs">
            <label className="block">
              <span className="text-slate-400">Random Seed</span>
              <input
                type="number"
                value={seed}
                onChange={(e) => setSeed(Number(e.target.value))}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 font-mono text-slate-100"
              />
            </label>
            <label className="block">
              <span className="text-slate-400">Difficulty</span>
              <select
                value={difficulty}
                onChange={(e) => setDifficulty(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-slate-100"
              >
                <option value="easy">EASY (Low clutter, clear visibility)</option>
                <option value="medium">MEDIUM (Moderate clutter & occlusion)</option>
                <option value="hard">HARD (Dense scene, partial occlusion)</option>
              </select>
            </label>
            <label className="block">
              <span className="text-slate-400">Environment</span>
              <select
                value={environment}
                onChange={(e) => setEnvironment(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-slate-100"
              >
                <option value="warehouse">Warehouse Floor</option>
                <option value="loading_dock">Loading Dock</option>
                <option value="assembly_zone">Assembly Zone</option>
              </select>
            </label>
            <label className="block">
              <span className="text-slate-400">Lighting</span>
              <select
                value={lighting}
                onChange={(e) => setLighting(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-slate-100"
              >
                <option value="normal">Normal Industrial</option>
                <option value="dim">Dim Overhead Pools</option>
                <option value="glare">Directional Glare</option>
              </select>
            </label>
            <label className="flex items-center gap-2 pt-1 text-slate-300">
              <input type="checkbox" checked={showMarked} onChange={(e) => setShowMarked(e.target.checked)} />
              Show worker callout badges [A/B/C]
            </label>
          </div>
          <button
            onClick={handlePreview}
            disabled={loadingPreview}
            className="w-full rounded-lg bg-sky-500 hover:bg-sky-400 disabled:opacity-50 px-4 py-2 text-xs font-semibold text-slate-950 transition"
          >
            {loadingPreview ? "Rendering 2.5D Scene..." : "Render Preview Scene"}
          </button>

          <div className="pt-4 border-t border-slate-800 space-y-3">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">Batch Dataset Factory</h3>
            <label className="block text-xs">
              <span className="text-slate-400">Dataset ID</span>
              <input
                value={datasetId}
                onChange={(e) => setDatasetId(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 font-mono text-slate-100"
              />
            </label>
            <div className="grid grid-cols-2 gap-2 text-xs">
              <label>
                <span className="text-slate-400">Scenes / Diff</span>
                <input
                  type="number"
                  min={1}
                  max={40}
                  value={scenesPerDiff}
                  onChange={(e) => setScenesPerDiff(Number(e.target.value))}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 font-mono"
                />
              </label>
              <label>
                <span className="text-slate-400">CF Triplets</span>
                <input
                  type="number"
                  min={0}
                  max={20}
                  value={cfGroups}
                  onChange={(e) => setCfGroups(Number(e.target.value))}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 font-mono"
                />
              </label>
            </div>
            <button
              onClick={handleBuildDataset}
              disabled={building}
              className="w-full rounded-lg bg-emerald-500 hover:bg-emerald-400 disabled:opacity-50 px-4 py-2 text-xs font-semibold text-slate-950 transition"
            >
              {building ? "Building & Validating..." : "Build Validated Dataset"}
            </button>
            {statusMsg && <p className="text-[11px] font-mono text-sky-300">{statusMsg}</p>}
          </div>
        </div>

        <div className="lg:col-span-8 space-y-4">
          <div className="rounded-xl border border-slate-800 bg-[#0f1623] p-5 space-y-3">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-300">Rendered Output & Pixel-Verified Annotations</h2>
            <BboxOverlayImage
              src={showMarked ? preview?.marked_image_url : preview?.image_url}
              alt="Synthetic Warehouse Scene"
              bboxes={previewBoxes}
              showBoxes={false}
              label={preview ? `${environment.toUpperCase()} • ${difficulty.toUpperCase()} • SEED ${seed}` : undefined}
            />
            {preview && (
              <details className="rounded-lg border border-slate-800 bg-slate-950 p-3">
                <summary className="cursor-pointer text-xs font-mono text-sky-400">
                  Inspect Structured Scene JSON ({sceneObjects.length} objects)
                </summary>
                <pre className="mt-2 max-h-64 overflow-auto text-[11px] text-slate-300">
                  {JSON.stringify(preview.scene, null, 2)}
                </pre>
              </details>
            )}
          </div>

          <div className="rounded-xl border border-slate-800 bg-[#0f1623] p-5">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300 mb-3">Generated Datasets Registry</h3>
            <div className="space-y-2">
              {datasets.map((ds) => (
                <div key={ds.dataset_id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-800 bg-slate-900/60 px-4 py-2.5 text-xs">
                  <div>
                    <span className="font-mono font-semibold text-slate-100">{ds.dataset_id}</span>
                    <span className="ml-3 text-slate-400">{ds.total_scenes} scenes • {ds.accepted_tasks} valid tasks ({(ds.acceptance_rate * 100).toFixed(1)}% acceptance)</span>
                  </div>
                  <a
                    href={assetUrl(`/api/datasets/${ds.dataset_id}/export`)}
                    className="rounded border border-slate-700 px-2.5 py-1 font-mono text-[11px] text-sky-300 hover:bg-slate-800"
                  >
                    Download ZIP
                  </a>
                </div>
              ))}
              {datasets.length === 0 && <p className="text-xs text-slate-500">No datasets built yet.</p>}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
