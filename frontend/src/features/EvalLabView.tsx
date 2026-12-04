"use client";

import React, { useEffect, useRef, useState } from "react";
import { AlertTriangle, Play } from "lucide-react";
import { BboxOverlayImage } from "@/components/BboxOverlayImage";
import {
  EmptyState,
  ErrorBanner,
  LabCard,
  LoadingSkeleton,
  StatusBadge,
  useToast,
} from "@/components/ui";
import { api, waitForJob } from "@/services/api";
import { DatasetSummary, EvalRunSummary, Job, PredictionRecord } from "@/types/siteguard";

const ALL_CATEGORIES = [
  "object_counting",
  "attribute_recognition",
  "spatial_reasoning",
  "safety_violation_detection",
  "object_relationships",
  "scene_understanding",
  "occlusion_and_visibility",
  "multi_step_reasoning",
];

export function EvalLabView({
  datasets,
  runs,
  initialRunId,
  onRefresh,
  onSelectRun,
}: {
  datasets: DatasetSummary[];
  runs: EvalRunSummary[];
  initialRunId?: string | null;
  onRefresh: () => void;
  onSelectRun?: (runId: string) => void;
}) {
  const { notify } = useToast();
  const [datasetId, setDatasetId] = useState(datasets[0]?.dataset_id || "");
  const [provider, setProvider] = useState("gemini");
  const [modelName, setModelName] = useState("gemini-3.5-flash-lite");
  const [maxTasks, setMaxTasks] = useState(24);
  const [filterCategory, setFilterCategory] = useState<string>("");
  const [filterDifficulty, setFilterDifficulty] = useState<string>("");

  const [running, setRunning] = useState(false);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [activeJob, setActiveJob] = useState<Job | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const pollRef = useRef<AbortController | null>(null);

  useEffect(() => {
    return () => {
      pollRef.current?.abort();
    };
  }, []);

  const [selectedRunId, setSelectedRunId] = useState<string>(initialRunId || runs[0]?.config.run_id || "");
  const [predictions, setPredictions] = useState<PredictionRecord[]>([]);
  const [loadingPreds, setLoadingPreds] = useState(false);
  const [predsError, setPredsError] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState<"all" | "failed" | "passed">("all");
  const [errorCatFilter, setErrorCatFilter] = useState<string>("");

  useEffect(() => {
    if (!datasetId && datasets[0]?.dataset_id) setDatasetId(datasets[0].dataset_id);
  }, [datasets, datasetId]);

  useEffect(() => {
    if (initialRunId) {
      setSelectedRunId(initialRunId);
    }
  }, [initialRunId]);

  useEffect(() => {
    if (!selectedRunId && runs[0]?.config.run_id) {
      setSelectedRunId(runs[0].config.run_id);
    }
  }, [runs, selectedRunId]);

  useEffect(() => {
    if (!running) {
      setElapsedSec(0);
      return;
    }
    const timer = setInterval(() => {
      setElapsedSec((s) => s + 1);
    }, 1000);
    return () => clearInterval(timer);
  }, [running]);

  useEffect(() => {
    if (!selectedRunId) return;
    let cancelled = false;
    setLoadingPreds(true);
    setPredsError(null);
    api
      .evaluationDetail(selectedRunId)
      .then((res) => {
        if (!cancelled) setPredictions(res.predictions);
      })
      .catch((err) => {
        if (!cancelled) setPredsError(err instanceof Error ? err.message : String(err));
      })
      .finally(() => {
        if (!cancelled) setLoadingPreds(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedRunId]);

  function handleProviderChange(val: string) {
    setProvider(val);
    if (val === "gemini") setModelName("gemini-3.5-flash-lite");
    else if (val === "openai") setModelName("gpt-4o-mini");
    else if (val === "anthropic") setModelName("claude-opus-5-5");
    else setModelName("demo-baseline-v1");
  }

  async function handleRun() {
    if (running || !datasetId) return;
    pollRef.current?.abort();
    const controller = new AbortController();
    pollRef.current = controller;

    setRunning(true);
    setErrorMsg(null);
    setActiveJob(null);
    try {
      const queued = await api.runEvaluation({
        dataset_id: datasetId,
        provider,
        model_name: modelName,
        max_tasks: maxTasks,
        categories: filterCategory ? [filterCategory] : null,
        difficulties: filterDifficulty ? [filterDifficulty] : null,
      });
      setActiveJob(queued);
      const finished = await waitForJob(queued.job_id, {
        signal: controller.signal,
        onUpdate: setActiveJob,
      });
      if (finished.status === "failed") {
        throw new Error(finished.error || "The evaluation worker failed.");
      }
      const summary = finished.result?.summary;
      if (!summary) {
        throw new Error("Evaluation completed without a result summary.");
      }
      setSelectedRunId(summary.config.run_id);
      onSelectRun?.(summary.config.run_id);
      notify(
        `Completed ${summary.config.run_id}: ${(summary.overall_accuracy * 100).toFixed(1)}% (${summary.evaluated_tasks}/${summary.total_tasks})`,
        "success"
      );
      onRefresh();
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") return;
      const msg = err instanceof Error ? err.message : String(err);
      setErrorMsg(msg);
      notify("Evaluation run failed", "error");
    } finally {
      if (pollRef.current === controller) pollRef.current = null;
      setRunning(false);
    }
  }

  const activeRun = runs.find((r) => r.config.run_id === selectedRunId) || null;
  const passCount = predictions.filter((p) => p.is_correct).length;
  const failCount = predictions.filter((p) => !p.is_correct).length;
  const errorTypes = Array.from(new Set(predictions.filter((p) => !p.is_correct).map((p) => p.error_category)));

  const visiblePreds = predictions.filter((p) => {
    if (statusFilter === "failed" && p.is_correct) return false;
    if (statusFilter === "passed" && !p.is_correct) return false;
    if (errorCatFilter && p.error_category !== errorCatFilter) return false;
    return true;
  });

  const formatTimer = (sec: number) => {
    const mm = String(Math.floor(sec / 60)).padStart(2, "0");
    const ss = String(sec % 60).padStart(2, "0");
    return `${mm}:${ss}`;
  };

  return (
    <div className="flex flex-col gap-6">
      {/* 1. Experiment Configuration Strip */}
      <LabCard className="rounded-[10px] flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-[12px] font-semibold text-[var(--text-secondary)]">
              Launch Blinded Evaluation Experiment
            </h2>
            <p className="text-xs text-[var(--text-muted)] mt-0.5">
              Models inspect only the PNG image & standardized JSON prompt. Runs are queued as durable background jobs.
            </p>
          </div>
          {provider === "mock_demo" && (
            <StatusBadge variant="warning">Isolated demo mode</StatusBadge>
          )}
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3 items-end text-xs">
          <label className="flex flex-col gap-1.5">
            <span className="text-[11px] font-semibold text-[var(--text-secondary)]">Dataset</span>
            <select
              value={datasetId}
              onChange={(e) => setDatasetId(e.target.value)}
              className="lab-select px-3 py-2 font-mono text-xs"
            >
              {datasets.map((d) => (
                <option key={d.dataset_id} value={d.dataset_id}>
                  {d.dataset_id}
                </option>
              ))}
            </select>
          </label>

          <label className="flex flex-col gap-1.5">
            <span className="text-[11px] font-semibold text-[var(--text-secondary)]">Provider</span>
            <select
              value={provider}
              onChange={(e) => handleProviderChange(e.target.value)}
              className="lab-select px-3 py-2 text-xs"
            >
              <option value="gemini">Google Gemini (AI Studio)</option>
              <option value="openai">OpenAI Vision</option>
              <option value="anthropic">Anthropic Claude Vision</option>
              <option value="mock_demo">Demo Mode (Mock Baseline)</option>
            </select>
          </label>

          <label className="flex flex-col gap-1.5">
            <span className="text-[11px] font-semibold text-[var(--text-secondary)]">Model ID</span>
            <input
              value={modelName}
              onChange={(e) => setModelName(e.target.value)}
              placeholder="gemini-3.5-flash-lite"
              className="lab-input px-3 py-2 font-mono text-xs"
            />
          </label>

          <label className="flex flex-col gap-1.5">
            <span className="text-[11px] font-semibold text-[var(--text-secondary)]">Category Filter</span>
            <select
              value={filterCategory}
              onChange={(e) => setFilterCategory(e.target.value)}
              className="lab-select px-3 py-2 text-xs"
            >
              <option value="">All Categories</option>
              {ALL_CATEGORIES.map((c) => (
                <option key={c} value={c}>
                  {c.replaceAll("_", " ")}
                </option>
              ))}
            </select>
          </label>

          <div className="grid grid-cols-2 gap-2">
            <label className="flex flex-col gap-1.5">
              <span className="text-[11px] font-semibold text-[var(--text-secondary)]">Diff</span>
              <select
                value={filterDifficulty}
                onChange={(e) => setFilterDifficulty(e.target.value)}
                className="lab-select px-2 py-2 text-xs"
              >
                <option value="">All</option>
                <option value="easy">Easy</option>
                <option value="medium">Med</option>
                <option value="hard">Hard</option>
              </select>
            </label>

            <label className="flex flex-col gap-1.5">
              <span className="text-[11px] font-semibold text-[var(--text-secondary)]">Tasks</span>
              <input
                type="number"
                min={1}
                max={300}
                value={maxTasks}
                onChange={(e) => setMaxTasks(Number(e.target.value))}
                className="lab-input px-2.5 py-2 font-mono text-xs tabular-nums"
              />
            </label>
          </div>

          <button
            type="button"
            onClick={handleRun}
            disabled={running || !datasetId}
            className="inline-flex items-center justify-center gap-2 rounded-md bg-[var(--blue)] hover:opacity-90 disabled:opacity-50 px-4 py-2 text-[13px] font-semibold text-white transition-opacity duration-120"
          >
            <Play className="h-3.5 w-3.5 fill-current" />
            <span>{running ? `Running ${formatTimer(elapsedSec)}` : "Run Evaluation"}</span>
          </button>
        </div>

        {provider === "mock_demo" && (
          <div className="flex items-center gap-2 rounded-md border border-[var(--orange)]/30 bg-[var(--orange)]/10 px-3 py-2 text-[12px] font-mono text-[var(--orange-text)]">
            <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-[var(--orange-text)]" />
            Deterministic mock outputs are tagged is_mock=true and never mixed into real empirical research findings.
          </div>
        )}

        {running && (
          <div className="lab-well rounded-md p-3 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-[12px]">
              <span className="text-[var(--blue)]">
                {activeJob?.message ||
                  `Queuing blinded evaluation (${provider}/${modelName}, up to ${maxTasks} tasks)…`}
              </span>
              <span className="text-[var(--text-strong)] tabular-nums">
                {Math.round((activeJob?.progress ?? 0) * 100)}% • {formatTimer(elapsedSec)}
              </span>
            </div>
            <div className="w-full h-1.5 bg-[var(--bg-2)] rounded-full overflow-hidden">
              <div
                className="h-full bg-[var(--blue)] rounded-full transition-all duration-300"
                style={{ width: `${Math.max(4, (activeJob?.progress ?? 0) * 100)}%` }}
              />
            </div>
            <p className="font-mono text-[11px] text-[var(--text-muted)]">
              Job {activeJob?.job_id ?? "pending"} • survives page refreshes; polling automatically reconnects.
            </p>
          </div>
        )}

        {errorMsg && <ErrorBanner message={errorMsg} onRetry={handleRun} />}
      </LabCard>

      {/* 2. Active Run Summary Telemetry Banner */}
      {activeRun && (
        <LabCard padding="sm" className="rounded-[10px] flex flex-col gap-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2.5">
              <StatusBadge variant={activeRun.config.is_mock ? "warning" : "info"}>
                {activeRun.config.run_id}
              </StatusBadge>
              <span className="font-mono text-xs text-[var(--text-primary)] tabular-nums">
                {activeRun.evaluated_tasks} / {activeRun.total_tasks} Tasks Evaluated (
                {(activeRun.overall_accuracy * 100).toFixed(1)}%)
              </span>
              {activeRun.failed_api_calls > 0 && (
                <StatusBadge variant="danger">{activeRun.failed_api_calls} API ERRORS</StatusBadge>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-4 font-mono text-xs tabular-nums">
              <span className="text-[var(--green-text)]">{passCount} PASS</span>
              <span className="text-[var(--red-text)]">{failCount} FAIL</span>
              <span className="text-[var(--text-secondary)]">
                {activeRun.avg_latency_ms.toLocaleString(undefined, { maximumFractionDigits: 0 })} ms avg
              </span>
              <span className="text-[var(--text-secondary)]">
                {activeRun.total_cost_usd != null ? `$${activeRun.total_cost_usd.toFixed(4)} USD` : "Cost N/A"}
              </span>
            </div>
          </div>
          <div className="w-full h-1.5 bg-[var(--bg-1)] rounded-full overflow-hidden">
            <div
              className="h-full bg-[var(--blue)] rounded-full transition-all duration-200"
              style={{ width: `${Math.round(activeRun.overall_accuracy * 100)}%` }}
            />
          </div>
        </LabCard>
      )}

      {/* 3. Prediction Inspector */}
      <LabCard className="rounded-[10px] flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-3">
            <h3 className="text-[12px] font-semibold text-[var(--text-secondary)]">
              Prediction & Evidence Inspector
            </h3>
            <select
              value={selectedRunId}
              onChange={(e) => {
                setSelectedRunId(e.target.value);
                setErrorCatFilter("");
                onSelectRun?.(e.target.value);
              }}
              aria-label="Select evaluation run"
              className="lab-select w-full min-w-0 max-w-full sm:w-auto sm:max-w-xs px-3 py-1.5 font-mono text-xs"
            >
              {runs.length === 0 && <option value="">No evaluation runs yet</option>}
              {runs.map((r) => (
                <option key={r.config.run_id} value={r.config.run_id}>
                  {r.config.run_id} • {r.config.provider}/{r.config.model_name} •{" "}
                  {(r.overall_accuracy * 100).toFixed(1)}%{r.config.is_mock ? " • mock" : ""}
                </option>
              ))}
            </select>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <div className="inline-flex rounded-md bg-[var(--bg-1)] border border-[var(--hairline)] p-0.5 font-mono text-[12px]">
              <button
                type="button"
                onClick={() => setStatusFilter("all")}
                className={`px-2.5 py-1 rounded-md transition ${
                  statusFilter === "all" ? "bg-[var(--bg-3)] text-[var(--text-primary)]" : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                All ({predictions.length})
              </button>
              <button
                type="button"
                onClick={() => setStatusFilter("failed")}
                className={`px-2.5 py-1 rounded-md transition ${
                  statusFilter === "failed" ? "bg-[var(--red)]/20 text-[var(--red-text)]" : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                Failed Only ({failCount})
              </button>
              <button
                type="button"
                onClick={() => setStatusFilter("passed")}
                className={`px-2.5 py-1 rounded-md transition ${
                  statusFilter === "passed" ? "bg-[var(--green)]/20 text-[var(--green-text)]" : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                Passed ({passCount})
              </button>
            </div>

            {errorTypes.length > 0 && (
              <select
                value={errorCatFilter}
                onChange={(e) => setErrorCatFilter(e.target.value)}
                aria-label="Filter by error category"
                className="lab-select px-2.5 py-1.5 font-mono text-[12px]"
              >
                <option value="">All Error Types</option>
                {errorTypes.map((et) => (
                  <option key={et} value={et}>
                    {et}
                  </option>
                ))}
              </select>
            )}
          </div>
        </div>

        {predsError && <ErrorBanner message={predsError} />}

        {loadingPreds ? (
          <LoadingSkeleton rows={4} />
        ) : visiblePreds.length === 0 ? (
          <EmptyState
            title="No predictions to display"
            description={
              runs.length === 0
                ? "Run an evaluation above to inspect blinded model predictions alongside ground truth."
                : "No predictions match your current pass/fail filter."
            }
          />
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {visiblePreds.map((p) => (
              <article
                key={p.task_id}
                className="rounded-[10px] border border-[var(--hairline)] bg-[var(--bg-1)] p-4 flex flex-col gap-3"
              >
                <header className="flex items-center justify-between gap-2 font-mono text-[12px]">
                  <span className="text-[var(--text-secondary)] truncate">
                    {p.category.replaceAll("_", " ")} • {p.difficulty.toUpperCase()}
                  </span>
                  <div className="flex items-center gap-2 shrink-0">
                    <span className="text-[var(--text-muted)] tabular-nums">{p.latency_ms.toFixed(0)}ms</span>
                    <StatusBadge variant={p.is_correct ? "success" : "danger"}>
                      {p.is_correct ? "Pass" : p.error_category}
                    </StatusBadge>
                  </div>
                </header>

                <BboxOverlayImage
                  src={p.image_url}
                  alt={p.task_id}
                  bboxes={p.evidence_bboxes || []}
                  showBoxes={!p.is_correct}
                  lightboxTitle={`${p.task_id} — ${p.is_correct ? "Pass" : p.error_category}`}
                />

                <p className="text-xs text-[var(--text-primary)] leading-relaxed">{p.question}</p>

                <div className="grid grid-cols-2 gap-2.5 font-mono text-xs">
                  <div className="rounded-md border border-[var(--hairline)] bg-[var(--bg-2)] p-2.5">
                    <span className="block text-[11px] text-[var(--text-muted)]">Reference</span>
                    <span className="text-[var(--green-text)] font-semibold">{String(p.reference_answer)}</span>
                  </div>
                  <div className="rounded-md border border-[var(--hairline)] bg-[var(--bg-2)] p-2.5">
                    <span className="block text-[11px] text-[var(--text-muted)]">Model prediction</span>
                    <span className={p.is_correct ? "text-[var(--blue)] font-semibold" : "text-[var(--red-text)] font-semibold"}>
                      {String(p.parsed_answer ?? "N/A")}
                    </span>
                  </div>
                </div>

                {p.api_error && (
                  <p className="rounded-md border border-[var(--red)]/30 bg-[var(--red)]/10 p-2 font-mono text-[11px] text-[var(--red-text)] line-clamp-2">
                    {p.api_error}
                  </p>
                )}

                {p.reasoning_summary && (
                  <p className="text-[12px] text-[var(--text-secondary)] italic leading-relaxed">
                    "{p.reasoning_summary}"
                  </p>
                )}
              </article>
            ))}
          </div>
        )}
      </LabCard>
    </div>
  );
}
