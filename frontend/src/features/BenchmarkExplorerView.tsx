"use client";

import React, { useEffect, useState } from "react";
import { BboxOverlayImage } from "@/components/BboxOverlayImage";
import { api } from "@/services/api";
import { BenchmarkTask, DatasetSummary } from "@/types/siteguard";

export function BenchmarkExplorerView({ datasets }: { datasets: DatasetSummary[] }) {
  const [datasetId, setDatasetId] = useState<string>(datasets[0]?.dataset_id || "");
  const [category, setCategory] = useState<string>("");
  const [difficulty, setDifficulty] = useState<string>("");
  const [valStatus, setValStatus] = useState<string>("accepted");
  const [tasks, setTasks] = useState<BenchmarkTask[]>([]);
  const [total, setTotal] = useState(0);
  const [selected, setSelected] = useState<BenchmarkTask | null>(null);
  const [showBbox, setShowBbox] = useState(true);

  useEffect(() => {
    if (!datasetId && datasets[0]?.dataset_id) setDatasetId(datasets[0].dataset_id);
  }, [datasets, datasetId]);

  useEffect(() => {
    const params = new URLSearchParams();
    if (datasetId) params.set("dataset_id", datasetId);
    if (category) params.set("category", category);
    if (difficulty) params.set("difficulty", difficulty);
    if (valStatus) params.set("validation_status", valStatus);
    params.set("limit", "60");
    api.tasks(params).then((res) => {
      setTasks(res.items);
      setTotal(res.total);
      setSelected(res.items[0] || null);
    }).catch(() => {});
  }, [datasetId, category, difficulty, valStatus]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-800 bg-[#0f1623] p-4 text-xs">
        <select value={datasetId} onChange={(e) => setDatasetId(e.target.value)} className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2">
          <option value="">All Datasets</option>
          {datasets.map((d) => (
            <option key={d.dataset_id} value={d.dataset_id}>{d.dataset_id}</option>
          ))}
        </select>
        <select value={category} onChange={(e) => setCategory(e.target.value)} className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2">
          <option value="">All 8 Categories</option>
          <option value="object_counting">Object Counting</option>
          <option value="attribute_recognition">Attribute Recognition</option>
          <option value="spatial_reasoning">Spatial Reasoning</option>
          <option value="safety_violation_detection">Safety Violation Detection</option>
          <option value="object_relationships">Object Relationships</option>
          <option value="scene_understanding">Scene Understanding</option>
          <option value="occlusion_and_visibility">Occlusion & Visibility</option>
          <option value="multi_step_reasoning">Multi-Step Reasoning</option>
        </select>
        <select value={difficulty} onChange={(e) => setDifficulty(e.target.value)} className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2">
          <option value="">All Difficulties</option>
          <option value="easy">EASY</option>
          <option value="medium">MEDIUM</option>
          <option value="hard">HARD</option>
        </select>
        <select value={valStatus} onChange={(e) => setValStatus(e.target.value)} className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2">
          <option value="accepted">Accepted Only</option>
          <option value="rejected">Rejected (Quality Audit)</option>
          <option value="all">All Statuses</option>
        </select>
        <span className="ml-auto font-mono text-slate-400">Showing {tasks.length} of {total} tasks</span>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-5 max-h-[620px] overflow-y-auto space-y-2 pr-1">
          {tasks.map((t) => (
            <button
              key={t.task_id}
              onClick={() => setSelected(t)}
              className={`w-full text-left rounded-xl border p-3.5 transition ${
                selected?.task_id === t.task_id
                  ? "border-sky-500 bg-sky-500/10"
                  : "border-slate-800 bg-[#0f1623] hover:border-slate-700"
              }`}
            >
              <div className="flex items-center justify-between text-[11px] font-mono mb-1">
                <span className="text-sky-400">{t.category.replaceAll("_", " ")}</span>
                <span className={t.validation.status === "accepted" ? "text-emerald-400" : "text-rose-400"}>
                  {t.difficulty.toUpperCase()} • {t.validation.status.toUpperCase()}
                </span>
              </div>
              <p className="text-xs text-slate-200 line-clamp-2">{t.question}</p>
            </button>
          ))}
          {tasks.length === 0 && <p className="text-xs text-slate-500 p-4">No tasks match the current filter.</p>}
        </div>

        <div className="lg:col-span-7 rounded-xl border border-slate-800 bg-[#0f1623] p-5 space-y-4">
          {selected ? (
            <>
              <div className="flex items-center justify-between">
                <span className="font-mono text-xs text-slate-400">{selected.task_id}</span>
                <label className="flex items-center gap-2 text-xs text-slate-300">
                  <input type="checkbox" checked={showBbox} onChange={(e) => setShowBbox(e.target.checked)} />
                  Evidence Bounding Boxes
                </label>
              </div>
              <BboxOverlayImage
                src={selected.image_url}
                alt={selected.task_id}
                bboxes={selected.evidence_bboxes}
                showBoxes={showBbox}
              />
              <div className="space-y-2 text-xs">
                <p className="text-sm font-medium text-slate-100">{selected.question}</p>
                <div className="grid grid-cols-2 gap-3 pt-2">
                  <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                    <span className="text-slate-400 block">Reference Answer</span>
                    <span className="font-mono text-base font-semibold text-emerald-400">{String(selected.reference_answer)}</span>
                  </div>
                  <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                    <span className="text-slate-400 block">Independent Verifier</span>
                    <span className="font-mono text-base font-semibold text-sky-400">{String(selected.validation.independent_answer)}</span>
                  </div>
                </div>
                {selected.validation.rejection_reasons.length > 0 && (
                  <div className="rounded-lg bg-rose-950/40 border border-rose-800/60 p-3 text-rose-300 font-mono">
                    Rejected for: {selected.validation.rejection_reasons.join(", ")}
                  </div>
                )}
              </div>
            </>
          ) : (
            <p className="text-xs text-slate-500">Select a task on the left to inspect evidence regions and validation status.</p>
          )}
        </div>
      </div>
    </div>
  );
}
