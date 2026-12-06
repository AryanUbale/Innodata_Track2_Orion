"use client";

import React, { useCallback, useEffect, useState } from "react";
import { ArrowRight, ChevronLeft, ChevronRight, Search } from "lucide-react";
import { BboxOverlayImage } from "@/components/BboxOverlayImage";
import {
  EmptyState,
  ErrorBanner,
  LabCard,
  LoadingSkeleton,
  StatusBadge,
} from "@/components/ui";
import { api } from "@/services/api";
import { BenchmarkTask, DatasetSummary } from "@/types/siteguard";

const PAGE_SIZE = 24;

const CATEGORY_TABS = [
  { id: "", label: "All Categories" },
  { id: "object_counting", label: "Counting" },
  { id: "attribute_recognition", label: "Attributes" },
  { id: "spatial_reasoning", label: "Spatial" },
  { id: "safety_violation_detection", label: "Safety" },
  { id: "object_relationships", label: "Relationships" },
  { id: "scene_understanding", label: "Scene" },
  { id: "occlusion_and_visibility", label: "Occlusion" },
  { id: "multi_step_reasoning", label: "Multi-Step" },
];

export function BenchmarkExplorerView({
  datasets,
  onNavigate,
}: {
  datasets: DatasetSummary[];
  onNavigate?: (tab: string) => void;
}) {
  const [datasetId, setDatasetId] = useState<string>(datasets[0]?.dataset_id || "");
  const [category, setCategory] = useState<string>("");
  const [difficulty, setDifficulty] = useState<string>("");
  const [valStatus, setValStatus] = useState<string>("accepted");
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [offset, setOffset] = useState<number>(0);

  const [tasks, setTasks] = useState<BenchmarkTask[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<BenchmarkTask | null>(null);
  const [showBbox, setShowBbox] = useState(true);
  const [hoveredBox, setHoveredBox] = useState<number | null>(null);

  useEffect(() => {
    if (!datasetId && datasets[0]?.dataset_id) {
      setDatasetId(datasets[0].dataset_id);
    }
  }, [datasets, datasetId]);

  const fetchTasks = useCallback(async () => {
    setLoading(true);
    setError(null);
    const params = new URLSearchParams();
    if (datasetId) params.set("dataset_id", datasetId);
    if (category) params.set("category", category);
    if (difficulty) params.set("difficulty", difficulty);
    if (valStatus) params.set("validation_status", valStatus);
    params.set("limit", String(PAGE_SIZE));
    params.set("offset", String(offset));

    try {
      const res = await api.tasks(params);
      setTasks(res.items);
      setTotal(res.total);
      setSelected((prev) =>
        prev && res.items.some((i) => i.task_id === prev.task_id) ? prev : res.items[0] || null
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, [datasetId, category, difficulty, valStatus, offset]);

  useEffect(() => {
    fetchTasks();
  }, [fetchTasks]);

  function handleFilterChange(setter: (val: string) => void, val: string) {
    setOffset(0);
    setter(val);
  }

  const q = searchQuery.trim().toLowerCase();
  const visibleTasks = q
    ? tasks.filter(
        (t) =>
          t.task_id.toLowerCase().includes(q) ||
          t.question.toLowerCase().includes(q) ||
          t.scene_id.toLowerCase().includes(q)
      )
    : tasks;

  const pageStart = total === 0 ? 0 : offset + 1;
  const pageEnd = Math.min(total, offset + tasks.length);
  const hasPrev = offset > 0;
  const hasNext = offset + PAGE_SIZE < total;

  return (
    <div className="flex flex-col gap-5">
      {/* 1. Horizontal Category Tabs + Filter Toolbar */}
      <LabCard padding="sm" className="flex flex-col gap-3">
        <div className="flex items-center gap-1 overflow-x-auto pb-0.5">
          <div
            role="tablist"
            aria-label="Benchmark categories"
            className="inline-flex items-center gap-1 p-1 rounded-[12px] bg-[var(--bg-1)] border border-[var(--hairline)]"
          >
            {CATEGORY_TABS.map((tab) => {
              const active = category === tab.id;
              return (
                <button
                  key={tab.id || "all"}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => handleFilterChange(setCategory, tab.id)}
                  className={`px-3 py-1.5 rounded-[9px] text-[12px] font-medium whitespace-nowrap transition-all duration-120 ${
                    active
                      ? "bg-[var(--bg-2)] text-[var(--text-primary)] shadow-xs border border-[var(--hairline)]"
                      : "text-[var(--text-secondary)] hover:text-[var(--text-primary)] border border-transparent"
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 text-xs">
          <select
            value={datasetId}
            onChange={(e) => handleFilterChange(setDatasetId, e.target.value)}
            aria-label="Filter by dataset"
            className="lab-select lab-select-sm"
          >
            <option value="">All Datasets</option>
            {datasets.map((d) => (
              <option key={d.dataset_id} value={d.dataset_id}>
                {d.dataset_id}
              </option>
            ))}
          </select>

          <select
            value={difficulty}
            onChange={(e) => handleFilterChange(setDifficulty, e.target.value)}
            aria-label="Filter by difficulty"
            className="lab-select lab-select-sm"
          >
            <option value="">All Difficulties</option>
            <option value="easy">Easy</option>
            <option value="medium">Medium</option>
            <option value="hard">Hard</option>
          </select>

          <select
            value={valStatus}
            onChange={(e) => handleFilterChange(setValStatus, e.target.value)}
            aria-label="Filter by validation status"
            className="lab-select lab-select-sm"
          >
            <option value="accepted">Accepted Only</option>
            <option value="rejected">Rejected (Quality Audit)</option>
            <option value="all">All Statuses</option>
          </select>

          <div className="relative flex-1 min-w-[200px]">
            <Search className="h-3.5 w-3.5 text-[var(--text-muted)] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search current page by Task ID, scene, or question..."
              className="lab-input lab-input-sm w-full pl-8"
            />
          </div>

          <div className="ml-auto flex items-center gap-2 text-[12px] text-[var(--text-secondary)] tabular-nums">
            <span>
              {pageStart}–{pageEnd} of {total}
            </span>
            <button
              type="button"
              onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
              disabled={!hasPrev || loading}
              aria-label="Previous page"
              className="h-[34px] w-[34px] inline-flex items-center justify-center rounded-[10px] border border-[var(--hairline)] bg-[var(--bg-1)] hover:bg-[var(--bg-3)] disabled:opacity-40 transition"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={() => setOffset(offset + PAGE_SIZE)}
              disabled={!hasNext || loading}
              aria-label="Next page"
              className="h-[34px] w-[34px] inline-flex items-center justify-center rounded-[10px] border border-[var(--hairline)] bg-[var(--bg-1)] hover:bg-[var(--bg-3)] disabled:opacity-40 transition"
            >
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </LabCard>

      {error && <ErrorBanner message={error} onRetry={fetchTasks} />}

      {/* 2. Split Corpus Table (7 cols) + Sticky Evidence Inspector (5 cols) */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <div className="lg:col-span-7">
          {loading ? (
            <LoadingSkeleton rows={6} />
          ) : visibleTasks.length === 0 ? (
            <EmptyState
              title="No tasks match the current filter"
              description="Try switching validation status or clearing the search filter."
            />
          ) : (
            <div className="w-full overflow-x-auto rounded-[22px] border border-[var(--hairline)] bg-[var(--bg-2)] shadow-[var(--shadow-card)]">
              <table className="w-full text-left border-collapse">
                <thead className="bg-[var(--bg-1)] border-b border-[var(--hairline)]">
                  <tr>
                    <th className="px-4 py-3 text-[11px] font-semibold text-[var(--text-secondary)]">Task ID</th>
                    <th className="px-3 py-3 text-[11px] font-semibold text-[var(--text-secondary)]">Category</th>
                    <th className="px-3 py-3 text-[11px] font-semibold text-[var(--text-secondary)]">Tier</th>
                    <th className="px-3 py-3 text-[11px] font-semibold text-[var(--text-secondary)] text-right">Evidence</th>
                    <th className="px-4 py-3 text-[11px] font-semibold text-[var(--text-secondary)] text-right">Audit</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--hairline)]">
                  {visibleTasks.map((t) => {
                    const isSelected = selected?.task_id === t.task_id;
                    const diffVariant =
                      t.difficulty === "hard" ? "danger" : t.difficulty === "medium" ? "warning" : "success";
                    return (
                      <tr
                        key={t.task_id}
                        onClick={() => {
                          setSelected(t);
                          setHoveredBox(null);
                        }}
                        className={`cursor-pointer transition-colors duration-120 ${
                          isSelected ? "bg-[var(--blue)]/[0.07]" : "hover:bg-[var(--bg-1)]/80"
                        }`}
                      >
                        <td className="px-4 py-3 text-[12px] tabular-nums">
                          <div className={isSelected ? "text-[var(--blue)] font-semibold" : "text-[var(--text-primary)] font-medium"}>
                            {t.task_id}
                          </div>
                          <div className="text-[12px] text-[var(--text-muted)] line-clamp-1 mt-0.5">
                            {t.question}
                          </div>
                        </td>
                        <td className="px-3 py-3 text-xs text-[var(--text-strong)] whitespace-nowrap">
                          {t.category.replaceAll("_", " ")}
                        </td>
                        <td className="px-3 py-3 whitespace-nowrap">
                          <div className="flex items-center gap-1">
                            <StatusBadge variant={diffVariant}>{t.difficulty.toUpperCase()}</StatusBadge>
                            {t.is_counterfactual && (
                              <StatusBadge variant="violet">
                                {t.counterfactual_variant || "CF"}
                              </StatusBadge>
                            )}
                          </div>
                        </td>
                        <td className="px-3 py-3 text-[12px] text-[var(--text-secondary)] text-right tabular-nums">
                          {t.evidence_bboxes.length} box{t.evidence_bboxes.length === 1 ? "" : "es"}
                        </td>
                        <td className="px-4 py-3 text-right whitespace-nowrap">
                          <StatusBadge variant={t.validation.status === "accepted" ? "success" : "danger"}>
                            {t.validation.status.toUpperCase()}
                          </StatusBadge>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Sticky Evidence Inspector */}
        <LabCard className="lg:col-span-5 lg:sticky lg:top-24 flex flex-col gap-4">
          {selected ? (
            <>
              <header className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <h2 className="font-display text-[17px] font-bold text-[var(--text-primary)] truncate">
                    {selected.task_id}
                  </h2>
                  <p className="text-xs text-[var(--text-muted)] mt-0.5">
                    {selected.scene_id} • {selected.difficulty.toUpperCase()}
                  </p>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  {selected.is_counterfactual && (
                    <StatusBadge variant="violet">{selected.counterfactual_variant || "CF"}</StatusBadge>
                  )}
                  <label className="inline-flex items-center gap-1.5 text-[12px] font-medium text-[var(--text-strong)] cursor-pointer select-none ml-1">
                    <input
                      type="checkbox"
                      checked={showBbox}
                      onChange={(e) => setShowBbox(e.target.checked)}
                      className="h-3.5 w-3.5 rounded border-[var(--hairline-strong)]"
                    />
                    Evidence Boxes
                  </label>
                </div>
              </header>

              <BboxOverlayImage
                src={selected.image_url}
                alt={selected.task_id}
                bboxes={selected.evidence_bboxes}
                boxLabels={selected.evidence_object_ids.map((id, i) => `EV #${i + 1}: ${id}`)}
                showBoxes={showBbox}
                highlightedIndex={hoveredBox}
                onHoverBox={setHoveredBox}
                lightboxTitle={`${selected.task_id} — Evidence Overlay`}
              />

              <div className="space-y-1.5">
                <span className="text-[12px] font-semibold text-[var(--text-secondary)]">
                  Evaluation Prompt
                </span>
                <p className="lab-well rounded-[12px] p-3.5 text-[13px] text-[var(--text-primary)] leading-relaxed">
                  {selected.question}
                </p>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="lab-well rounded-[12px] p-3.5">
                  <span className="text-[11px] font-medium text-[var(--text-muted)] block">Reference Answer</span>
                  <span className="mt-1 block font-display text-[20px] font-bold text-[var(--green-text)]">
                    {String(selected.reference_answer)}
                  </span>
                </div>
                <div className="lab-well rounded-[12px] p-3.5">
                  <span className="text-[11px] font-medium text-[var(--text-muted)] block">Independent Verifier</span>
                  <span className="mt-1 block font-display text-[20px] font-bold text-[var(--blue)]">
                    {String(selected.validation.independent_answer ?? "—")}
                  </span>
                </div>
              </div>

              {selected.evidence_object_ids.length > 0 && (
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-[11px] font-medium text-[var(--text-muted)] mr-1">Evidence:</span>
                  {selected.evidence_object_ids.map((oid, idx) => (
                    <button
                      key={oid}
                      type="button"
                      onMouseEnter={() => setHoveredBox(idx)}
                      onMouseLeave={() => setHoveredBox(null)}
                      className={`rounded-[8px] px-2.5 py-1 text-[11px] font-medium border transition ${
                        hoveredBox === idx
                          ? "border-[var(--blue)] bg-[var(--blue)]/15 text-[var(--blue)]"
                          : "border-[var(--hairline)] bg-[var(--bg-1)] text-[var(--text-secondary)]"
                      }`}
                    >
                      EV #{idx + 1}: {oid}
                    </button>
                  ))}
                </div>
              )}

              {selected.validation.checks_passed.length > 0 && (
                <div className="flex flex-wrap gap-1 pt-1">
                  {selected.validation.checks_passed.map((chk) => (
                    <StatusBadge key={chk} variant="success">
                      ✓ {chk}
                    </StatusBadge>
                  ))}
                </div>
              )}

              {selected.validation.rejection_reasons.length > 0 && (
                <div className="rounded-[12px] border border-[var(--red)]/35 bg-[var(--red)]/10 p-3 text-[12px] text-[var(--red-text)]">
                  Rejected for: {selected.validation.rejection_reasons.join(", ")}
                </div>
              )}

              {onNavigate && (
                <div className="flex items-center justify-between pt-3 border-t border-[var(--hairline)] text-[12px]">
                  <span className="text-[var(--text-muted)]">Answer type: {selected.answer_type}</span>
                  <button
                    type="button"
                    onClick={() => onNavigate("eval_lab")}
                    className="inline-flex items-center gap-1 font-semibold text-[var(--blue)] hover:underline"
                  >
                    Run in Eval Lab <ArrowRight className="h-3 w-3" />
                  </button>
                </div>
              )}
            </>
          ) : (
            <EmptyState
              title="Select a benchmark task"
              description="Click any row in the corpus table to inspect its image, evidence bounding boxes, and independent verification audit."
            />
          )}
        </LabCard>
      </section>
    </div>
  );
}
