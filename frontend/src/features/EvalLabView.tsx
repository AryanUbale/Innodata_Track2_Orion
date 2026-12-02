"use client";

import React, { useEffect, useState } from "react";
import { BboxOverlayImage } from "@/components/BboxOverlayImage";
import { api } from "@/services/api";
import { DatasetSummary, EvalRunSummary, PredictionRecord } from "@/types/siteguard";

export function EvalLabView({
  datasets,
  runs,
  onRefresh,
}: {
  datasets: DatasetSummary[];
  runs: EvalRunSummary[];
  onRefresh: () => void;
}) {
  const [datasetId, setDatasetId] = useState(datasets[0]?.dataset_id || "");
  const [provider, setProvider] = useState("gemini");
  const [modelName, setModelName] = useState("gemini-3.5-flash-lite");
  const [maxTasks, setMaxTasks] = useState(24);
  const [running, setRunning] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [selectedRunId, setSelectedRunId] = useState<string>(runs[0]?.config.run_id || "");
  const [predictions, setPredictions] = useState<PredictionRecord[]>([]);
  const [onlyErrors, setOnlyErrors] = useState(false);

  useEffect(() => {
    if (!datasetId && datasets[0]?.dataset_id) setDatasetId(datasets[0].dataset_id);
  }, [datasets, datasetId]);

  useEffect(() => {
    if (!selectedRunId && runs[0]?.config.run_id) setSelectedRunId(runs[0].config.run_id);
  }, [runs, selectedRunId]);

  useEffect(() => {
    if (!selectedRunId) return;
    api.evaluationDetail(selectedRunId).then((res) => setPredictions(res.predictions)).catch(() => {});
  }, [selectedRunId]);

  function handleProviderChange(val: string) {
    setProvider(val);
    if (val === "gemini") setModelName("gemini-3.5-flash-lite");
    else if (val === "openai") setModelName("gpt-4o-mini");
    else if (val === "anthropic") setModelName("claude-sonnet-4-20250514");
    else setModelName("demo-baseline-v1");
  }

  async function handleRun() {
    setRunning(true);
    setErrorMsg(null);
    try {
      const summary = await api.runEvaluation({
        dataset_id: datasetId,
        provider,
        model_name: modelName,
        max_tasks: maxTasks,
      });
      setSelectedRunId(summary.config.run_id);
      onRefresh();
    } catch (err) {
      setErrorMsg(String(err));
    } finally {
      setRunning(false);
    }
  }

  const visiblePreds = onlyErrors ? predictions.filter((p) => !p.is_correct) : predictions;

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-800 bg-[#0f1623] p-5">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-300 mb-4">Launch Blinded Evaluation Experiment</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 text-xs">
          <select value={datasetId} onChange={(e) => setDatasetId(e.target.value)} className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2">
            {datasets.map((d) => (
              <option key={d.dataset_id} value={d.dataset_id}>{d.dataset_id}</option>
            ))}
          </select>
          <select value={provider} onChange={(e) => handleProviderChange(e.target.value)} className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2">
            <option value="gemini">Google Gemini (AI Studio)</option>
            <option value="openai">OpenAI Vision</option>
            <option value="anthropic">Anthropic Claude Vision</option>
            <option value="mock_demo">Demo Mode (Mock Baseline)</option>
          </select>
          <input
            value={modelName}
            onChange={(e) => setModelName(e.target.value)}
            placeholder="Model identifier"
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 font-mono"
          />
          <input
            type="number"
            min={1}
            max={300}
            value={maxTasks}
            onChange={(e) => setMaxTasks(Number(e.target.value))}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 font-mono"
          />
          <button
            onClick={handleRun}
            disabled={running || !datasetId}
            className="rounded-lg bg-sky-500 hover:bg-sky-400 disabled:opacity-50 px-4 py-2 font-semibold text-slate-950 transition"
          >
            {running ? "Running Blinded Eval..." : "Run Evaluation"}
          </button>
        </div>
        {provider === "mock_demo" && (
          <p className="mt-2 text-[11px] font-mono text-amber-300">
            Demonstration mode selected: deterministic simulated outputs are tagged is_mock=true and excluded from real research findings.
          </p>
        )}
        {errorMsg && <p className="mt-2 text-xs font-mono text-rose-400">{errorMsg}</p>}
      </div>

      <div className="rounded-xl border border-slate-800 bg-[#0f1623] p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-300">Prediction Inspector</h3>
            <select
              value={selectedRunId}
              onChange={(e) => setSelectedRunId(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-mono"
            >
              {runs.map((r) => (
                <option key={r.config.run_id} value={r.config.run_id}>
                  {r.config.run_id} ({r.config.provider}/{r.config.model_name} • {(r.overall_accuracy * 100).toFixed(1)}%{r.config.is_mock ? " • MOCK" : ""})
                </option>
              ))}
            </select>
          </div>
          <label className="flex items-center gap-2 text-xs text-slate-300">
            <input type="checkbox" checked={onlyErrors} onChange={(e) => setOnlyErrors(e.target.checked)} />
            Show Failed Predictions Only
          </label>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 max-h-[600px] overflow-y-auto pr-1">
          {visiblePreds.map((p) => (
            <div key={p.task_id} className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 space-y-3">
              <div className="flex items-center justify-between text-[11px] font-mono">
                <span className="text-slate-400">{p.category.replaceAll("_", " ")} • {p.difficulty}</span>
                <span className={p.is_correct ? "text-emerald-400" : "text-rose-400"}>
                  {p.is_correct ? "PASS" : p.error_category}
                </span>
              </div>
              <BboxOverlayImage src={p.image_url} alt={p.task_id} bboxes={p.evidence_bboxes || []} showBoxes={!p.is_correct} />
              <p className="text-xs text-slate-200">{p.question}</p>
              <div className="grid grid-cols-2 gap-2 text-xs font-mono">
                <div className="rounded bg-slate-900 p-2 border border-slate-800">
                  <span className="text-slate-500 block text-[10px]">REFERENCE</span>
                  <span className="text-emerald-400">{String(p.reference_answer)}</span>
                </div>
                <div className="rounded bg-slate-900 p-2 border border-slate-800">
                  <span className="text-slate-500 block text-[10px]">MODEL PREDICTION</span>
                  <span className={p.is_correct ? "text-sky-300" : "text-rose-400"}>{String(p.parsed_answer ?? "N/A")}</span>
                </div>
              </div>
              {p.reasoning_summary && <p className="text-[11px] text-slate-400 italic">"{p.reasoning_summary}"</p>}
            </div>
          ))}
          {visiblePreds.length === 0 && <p className="text-xs text-slate-500">No predictions to display.</p>}
        </div>
      </div>
    </div>
  );
}
