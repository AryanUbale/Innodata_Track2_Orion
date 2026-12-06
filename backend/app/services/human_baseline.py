"""In-browser human baseline: people answer the same blinded tasks the models get.

A teammate opens the Human Baseline page, answers a stratified sample of accepted
tasks (image + question, no reference answer), and submits. The answers are scored
by the exact same parser and scorer as model runs and stored as an ordinary
evaluation run with provider ``human``, so the Model Comparison page shows
"Human vs Gemini" with the same per-category metrics, confidence intervals and
error taxonomy.
"""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Any

from app.evaluators.baselines import load_accepted_tasks
from app.evaluators.human_eval import _stratified_sample
from app.evaluators.runner import run_evaluation
from app.model_adapters.base import AdapterResponse, VisionModelAdapter
from app.schemas.evaluation import EvalRunSummary

_QUESTION_RE = re.compile(r"^Question: (.*)$", re.MULTILINE)


def sample_tasks_for_humans(dataset_id: str, n: int = 30, seed: int = 7) -> list[dict[str, Any]]:
    """A stratified, shuffled sample of accepted tasks with the reference answers removed."""
    tasks = load_accepted_tasks(dataset_id)
    if not tasks:
        raise ValueError(f"No validated accepted tasks found for dataset '{dataset_id}'.")
    return [
        {
            "task_id": t.task_id,
            "category": t.category.value,
            "question": t.question,
            "answer_type": t.answer_type.value,
            "choices": t.choices,
            "image_url": f"/static/datasets/generated/{dataset_id}/images/{t.image_filename}",
        }
        for t in _stratified_sample(tasks, n, seed)
    ]


class HumanAnswerAdapter(VisionModelAdapter):
    """Replays a person's recorded answers through the model-evaluation pipeline.

    The runner calls ``predict(image_path, prompt)`` per task; the (image file, question)
    pair identifies the task, so the recorded answer is returned as the "model" reply.
    """

    provider_name = "human"
    is_mock = False

    def __init__(self, annotator: str, answers_by_key: dict[tuple[str, str], str]) -> None:
        super().__init__(model_name=f"human-{annotator}")
        self._answers = answers_by_key

    def predict(self, image_path: Path | None, prompt: str, temperature: float = 0.0) -> AdapterResponse:
        m = _QUESTION_RE.search(prompt)
        key = (image_path.name if image_path else "", m.group(1).strip() if m else "")
        answer = self._answers.get(key)
        if answer is None:
            return AdapterResponse(raw_text="", latency_ms=0.0, error="No human answer recorded")
        return AdapterResponse(raw_text=json.dumps({"answer": answer}), latency_ms=0.0, estimated_cost_usd=0.0)


def score_human_run(dataset_id: str, annotator: str, answers: list[dict[str, str]]) -> EvalRunSummary:
    """Score one person's answers as an evaluation run and persist it."""
    name = re.sub(r"[^A-Za-z0-9_-]+", "-", annotator.strip()).strip("-")[:32] or "anonymous"
    tasks = {t.task_id: t for t in load_accepted_tasks(dataset_id)}
    keyed: dict[tuple[str, str], str] = {}
    task_ids: list[str] = []
    for a in answers:
        task = tasks.get(str(a.get("task_id")))
        value = str(a.get("answer") or "").strip()
        if task is None or not value:
            continue
        keyed[(task.image_filename, task.question.strip())] = value
        task_ids.append(task.task_id)
    if not task_ids:
        raise ValueError("No answers matched accepted tasks in this dataset.")

    return run_evaluation(
        run_id=f"human_{name}_{uuid.uuid4().hex[:6]}",
        dataset_id=dataset_id,
        provider="human",
        task_ids=task_ids,
        adapter=HumanAnswerAdapter(name, keyed),
    )
