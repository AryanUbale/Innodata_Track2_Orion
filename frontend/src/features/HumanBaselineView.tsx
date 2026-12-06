"use client";

import React, { useMemo, useState } from "react";
import { ArrowLeft, ArrowRight, Send, UserCheck } from "lucide-react";
import { BboxOverlayImage } from "@/components/BboxOverlayImage";
import { ErrorBanner, LabCard, SectionHeader, StatusBadge, useToast } from "@/components/ui";
import { humanApi } from "@/services/api";
import type { DatasetSummary, EvalRunSummary, HumanTask } from "@/types/siteguard";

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

export function HumanBaselineView({
  datasets,
  runs,
  onRefresh,
  onInspectRun,
}: {
  datasets: DatasetSummary[];
  runs: EvalRunSummary[];
  onRefresh: () => void;
  onInspectRun: (runId: string) => void;
}) {
  const { notify } = useToast();
  const [datasetId, setDatasetId] = useState(datasets[0]?.dataset_id ?? "");
  const [annotator, setAnnotator] = useState("");
  const [count, setCount] = useState(30);
  const [tasks, setTasks] = useState<HumanTask[]>([]);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [index, setIndex] = useState(0);
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<EvalRunSummary | null>(null);

  const effectiveDataset = datasetId || datasets[0]?.dataset_id || "";
  const task = tasks[index];
  const answered = useMemo(() => tasks.filter((t) => (answers[t.task_id] ?? "") !== "").length, [tasks, answers]);

  const bestModel = useMemo(() => {
    const real = runs.filter(
      (r) =>
        r.config.dataset_id === effectiveDataset &&
        !r.config.is_mock &&
        r.config.provider !== "human" &&
        !r.config.blind &&
        !r.config.perturbation
    );
    return real.sort((a, b) => b.overall_accuracy - a.overall_accuracy)[0] ?? null;
  }, [runs, effectiveDataset]);

  async function start() {
    if (!annotator.trim()) {
      notify("Enter your name first.", "error");
      return;
    }
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const res = await humanApi.tasks(effectiveDataset, count);
      setTasks(res.items);
      setAnswers({});
      setIndex(0);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load tasks.");
    } finally {
      setLoading(false);
    }
  }

  async function submit() {
    setSubmitting(true);
    setError(null);
    try {
      const payload = tasks
        .filter((t) => (answers[t.task_id] ?? "") !== "")
        .map((t) => ({ task_id: t.task_id, answer: answers[t.task_id] }));
      const summary = await humanApi.submit({ dataset_id: effectiveDataset, annotator: annotator.trim(), answers: payload });
      setResult(summary);
      setTasks([]);
      onRefresh();
      notify(`Scored: ${Math.round(summary.overall_accuracy * 100)}% on ${summary.evaluated_tasks} tasks`, "success");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not submit answers.");
    } finally {
      setSubmitting(false);
    }
  }

  function setAnswer(value: string) {
    if (!task) return;
    setAnswers((a) => ({ ...a, [task.task_id]: value }));
  }

  return (
    <div className="flex flex-col gap-6">
      <LabCard className="flex flex-col gap-4">
        <SectionHeader
          eyebrow="Human reference"
          title="Human Baseline"
          subtitle="Answer the same blinded tasks the models get. Your score is saved as a run, so Model Comparison shows humans vs models."
          action={<UserCheck className="h-5 w-5 text-[var(--text-muted)]" />}
        />
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-3.5 items-end">
          <label className="flex flex-col gap-1.5 lg:col-span-4">
            <span className="text-[12px] font-semibold text-[var(--text-secondary)]">Your name</span>
            <input value={annotator} onChange={(e) => setAnnotator(e.target.value)} className="lab-input" placeholder="e.g. Rayyan" maxLength={40} />
          </label>
          <label className="flex flex-col gap-1.5 lg:col-span-3">
            <span className="text-[12px] font-semibold text-[var(--text-secondary)]">Dataset</span>
            <select value={effectiveDataset} onChange={(e) => setDatasetId(e.target.value)} className="lab-select">
              {datasets.map((d) => (
                <option key={d.dataset_id} value={d.dataset_id}>
                  {d.dataset_id}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1.5 lg:col-span-2">
            <span className="text-[12px] font-semibold text-[var(--text-secondary)]">Questions</span>
            <select value={count} onChange={(e) => setCount(Number(e.target.value))} className="lab-select">
              {[16, 30, 50, 100].map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
          </label>
          <button
            type="button"
            onClick={start}
            disabled={loading || !effectiveDataset}
            className="lg:col-span-3 h-[40px] rounded-[12px] bg-[var(--blue)] text-white text-[13px] font-semibold disabled:opacity-50"
          >
            {loading ? "Loading…" : tasks.length ? "Restart with new questions" : "Start answering"}
          </button>
        </div>
        <p className="text-[12px] text-[var(--text-muted)]">
          Tip: get 2–3 teammates to do this. Answer from the image only; pick “Cannot be determined” when a detail
          is truly hidden. {bestModel && `Best model on this dataset so far: ${bestModel.config.model_name} at ${Math.round(bestModel.overall_accuracy * 100)}%.`}
        </p>
        {error && <ErrorBanner message={error} />}
      </LabCard>

      {task && (
        <LabCard className="flex flex-col gap-4">
          <SectionHeader
            title={`Question ${index + 1} of ${tasks.length}`}
            subtitle={`${answered} answered`}
            action={<StatusBadge variant="neutral">{CATEGORY_LABELS[task.category] ?? task.category}</StatusBadge>}
          />
          <div className="h-1.5 w-full rounded-full bg-[var(--fill)] overflow-hidden">
            <div className="h-full bg-[var(--blue)]" style={{ width: `${(answered / tasks.length) * 100}%` }} />
          </div>
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
            <div className="lg:col-span-8">
              <BboxOverlayImage src={task.image_url} alt="Benchmark scene" lightboxTitle={task.question} />
            </div>
            <div className="lg:col-span-4 flex flex-col gap-3">
              <p className="text-[15px] font-semibold leading-snug">{task.question}</p>
              {task.choices && task.choices.length > 0 ? (
                <div className="flex flex-col gap-2">
                  {task.choices.map((c) => (
                    <button
                      key={c}
                      type="button"
                      onClick={() => setAnswer(c)}
                      className={`text-left rounded-[12px] border px-3.5 py-2.5 text-[13px] font-medium transition ${
                        answers[task.task_id] === c
                          ? "border-[var(--blue)] bg-[var(--blue)]/10 text-[var(--blue)]"
                          : "border-[var(--hairline)] bg-[var(--bg-1)] hover:bg-[var(--bg-3)]"
                      }`}
                    >
                      {c}
                    </button>
                  ))}
                </div>
              ) : (
                <input
                  type={task.answer_type === "integer" ? "number" : "text"}
                  min={0}
                  value={answers[task.task_id] ?? ""}
                  onChange={(e) => setAnswer(e.target.value)}
                  className="lab-input"
                  placeholder={task.answer_type === "integer" ? "A whole number" : "Short answer"}
                  autoFocus
                />
              )}
              <div className="flex items-center gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setIndex((i) => Math.max(0, i - 1))}
                  disabled={index === 0}
                  className="h-[38px] w-[42px] rounded-[12px] border border-[var(--hairline)] bg-[var(--bg-1)] flex items-center justify-center disabled:opacity-40"
                  aria-label="Previous question"
                >
                  <ArrowLeft className="h-4 w-4" />
                </button>
                {index < tasks.length - 1 ? (
                  <button
                    type="button"
                    onClick={() => setIndex((i) => i + 1)}
                    className="flex-1 h-[38px] rounded-[12px] bg-[var(--ink)] text-[var(--lime)] text-[13px] font-semibold inline-flex items-center justify-center gap-2"
                  >
                    Next <ArrowRight className="h-4 w-4" />
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={submit}
                    disabled={submitting || answered === 0}
                    className="flex-1 h-[38px] rounded-[12px] bg-[var(--blue)] text-white text-[13px] font-semibold inline-flex items-center justify-center gap-2 disabled:opacity-50"
                  >
                    <Send className="h-4 w-4" /> {submitting ? "Scoring…" : `Submit ${answered} answers`}
                  </button>
                )}
              </div>
            </div>
          </div>
        </LabCard>
      )}

      {result && (
        <LabCard className="flex flex-col gap-4">
          <SectionHeader
            title={`${result.config.model_name}: ${Math.round(result.overall_accuracy * 100)}%`}
            subtitle={`${result.evaluated_tasks} tasks scored with the same scorer as the models`}
            action={
              <button
                type="button"
                onClick={() => onInspectRun(result.config.run_id)}
                className="rounded-full border border-[var(--hairline-strong)] bg-[var(--bg-1)] px-3 py-1 text-[12px] font-medium hover:bg-[var(--bg-3)]"
              >
                Inspect answers
              </button>
            }
          />
          <div className="grid grid-cols-2 md:grid-cols-4 gap-2.5">
            {Object.entries(result.category_accuracy).map(([c, acc]) => {
              const model = bestModel?.category_accuracy[c];
              return (
                <div key={c} className="lab-well rounded-[12px] px-3.5 py-2.5">
                  <span className="block text-[11px] text-[var(--text-muted)]">{CATEGORY_LABELS[c] ?? c}</span>
                  <span className="font-mono text-[15px] font-semibold tabular-nums">{Math.round(acc * 100)}%</span>
                  {model != null && (
                    <span className="block text-[11px] text-[var(--text-muted)]">model {Math.round(model * 100)}%</span>
                  )}
                </div>
              );
            })}
          </div>
        </LabCard>
      )}
    </div>
  );
}
