"""Blinded evaluation runner, resilient answer parser, and statistical metrics."""

from __future__ import annotations

import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Callable

from app.core.config import get_settings
from app.core.logging import get_logger
from app.database.db import get_conn, init_db
from app.evaluators.baselines import compute_baselines
from app.model_adapters.base import VisionModelAdapter, build_blind_prompt, build_blinded_prompt
from app.renderers.perturbations import PERTURBATIONS, perturbed_image_path
from app.model_adapters.gemini_adapter import GeminiVisionAdapter
from app.model_adapters.mock_adapter import MockDemoVisionAdapter
from app.model_adapters.openai_anthropic import AnthropicVisionAdapter, OpenAIVisionAdapter
from app.schemas.evaluation import (
    ErrorCategory,
    EvalRunConfig,
    EvalRunSummary,
    TaskPredictionRecord,
)
from app.schemas.scene import DifficultyLevel, SceneRepresentation
from app.schemas.task import AnswerType, BenchmarkTask, TaskCategory, ValidationStatus

logger = get_logger(__name__)

WORD_NUMBERS = {
    "zero": 0, "none": 0, "no": 0, "one": 1, "two": 2, "three": 3,
    "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}


def get_adapter(provider: str, model_name: str | None = None) -> VisionModelAdapter:
    """Instantiate a provider-independent model adapter."""
    p = provider.lower().strip()
    if p == "gemini":
        return GeminiVisionAdapter(model_name=model_name or get_settings().default_gemini_model)
    if p == "openai":
        return OpenAIVisionAdapter(model_name=model_name or "gpt-4o-mini")
    if p == "anthropic":
        return AnthropicVisionAdapter(model_name=model_name or "claude-opus-5-5")
    if p in ("mock", "mock_demo", "demo"):
        return MockDemoVisionAdapter(model_name=model_name or "demo-baseline-v1")
    raise ValueError(f"Unsupported provider: {provider}")


def parse_model_output(raw_text: str, task: BenchmarkTask) -> tuple[Any, str | None]:
    """Extract normalized answer and reasoning summary from model output."""
    if not raw_text or not raw_text.strip():
        return None, None

    cleaned = raw_text.strip()
    # Strip markdown JSON fences if present
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1)

    ans_raw: Any = None
    reasoning: str | None = None
    try:
        parsed_json = json.loads(cleaned)
        if isinstance(parsed_json, dict):
            ans_raw = parsed_json.get("answer")
            reasoning = parsed_json.get("reasoning")
    except json.JSONDecodeError:
        # Fallback regex for JSON-like or plain text output
        m = re.search(r'"answer"\s*:\s*"?([^",\n}]+)"?', cleaned, flags=re.IGNORECASE)
        ans_raw = m.group(1).strip() if m else cleaned.splitlines()[0].strip()

    if ans_raw is None:
        return None, reasoning

    ans_str = str(ans_raw).strip().strip('"').strip("'")

    if task.answer_type == AnswerType.INTEGER:
        if re.fullmatch(r"-?\d+", ans_str):
            return int(ans_str), reasoning
        low = ans_str.lower()
        if low in WORD_NUMBERS:
            return WORD_NUMBERS[low], reasoning
        digit_m = re.search(r"\b(\d+)\b", ans_str)
        if digit_m:
            return int(digit_m.group(1)), reasoning
        return None, reasoning

    if task.answer_type == AnswerType.BOOLEAN:
        low = ans_str.lower().rstrip(".")
        if low in ("yes", "true", "obstructed", "present"):
            return "Yes", reasoning
        if low in ("no", "false", "unobstructed", "not obstructed"):
            return "No", reasoning
        return ans_str, reasoning

    if task.choices:
        low = ans_str.lower().strip("[]() ")
        low_no_prefix = re.sub(r"^worker\s+", "", low).strip("[] ")
        for c in task.choices:
            if low == c.lower() or low_no_prefix == c.lower():
                return c, reasoning
        return ans_str, reasoning

    return ans_str, reasoning


def score_prediction(parsed_answer: Any, task: BenchmarkTask) -> tuple[bool, float]:
    """Compare normalized prediction with ground-truth reference answer."""
    if parsed_answer is None:
        return False, 0.0
    if task.answer_type == AnswerType.INTEGER:
        try:
            correct = int(parsed_answer) == int(task.reference_answer)
            return correct, (1.0 if correct else 0.0)
        except (ValueError, TypeError):
            return False, 0.0
    correct = str(parsed_answer).strip().lower() == str(task.reference_answer).strip().lower()
    if not correct and task.accepted_variants:
        correct = str(parsed_answer).strip().lower() in [v.lower() for v in task.accepted_variants]
    return correct, (1.0 if correct else 0.0)


def classify_error(
    task: BenchmarkTask,
    parsed_answer: Any,
    is_correct: bool,
    api_error: str | None,
    min_evidence_vis: float,
) -> ErrorCategory:
    """Categorize prediction outcome into research error taxonomy."""
    if api_error:
        return ErrorCategory.API_ERROR
    if is_correct:
        return ErrorCategory.CORRECT
    if parsed_answer is None:
        return ErrorCategory.MALFORMED_OR_UNCERTAIN

    if task.category == TaskCategory.OBJECT_COUNTING:
        try:
            pred_i = int(parsed_answer)
            ref_i = int(task.reference_answer)
            if pred_i < ref_i:
                return ErrorCategory.MISSED_OBJECT
            return ErrorCategory.COUNTING_ERROR
        except (ValueError, TypeError):
            return ErrorCategory.MALFORMED_OR_UNCERTAIN

    if task.category == TaskCategory.ATTRIBUTE_RECOGNITION:
        return ErrorCategory.INCORRECT_ATTRIBUTE
    if task.category in (TaskCategory.SPATIAL_REASONING, TaskCategory.OBJECT_RELATIONSHIPS):
        return ErrorCategory.SPATIAL_FAILURE
    if task.category == TaskCategory.SAFETY_VIOLATION_DETECTION:
        return ErrorCategory.SAFETY_MISCLASSIFICATION
    if task.category == TaskCategory.OCCLUSION_AND_VISIBILITY:
        return ErrorCategory.OCCLUSION_ERROR
    if task.category == TaskCategory.MULTI_STEP_REASONING:
        return ErrorCategory.MULTI_STEP_FAILURE
    if min_evidence_vis < 0.70:
        return ErrorCategory.OCCLUSION_ERROR
    return ErrorCategory.FALSE_OBJECT_ID


def bootstrap_accuracy_ci(scores: list[float], n_resamples: int = 1000, seed: int = 42) -> tuple[float | None, float | None]:
    """Compute 95% bootstrap confidence interval when sample size >= 15."""
    if len(scores) < 15:
        return None, None
    rng = random.Random(seed)
    n = len(scores)
    means: list[float] = []
    for _ in range(n_resamples):
        sample = [scores[rng.randrange(n)] for _ in range(n)]
        means.append(sum(sample) / n)
    means.sort()
    low = means[int(0.025 * n_resamples)]
    high = means[int(0.975 * n_resamples)]
    return round(low, 4), round(high, 4)


def run_evaluation(
    run_id: str,
    dataset_id: str,
    provider: str,
    model_name: str | None = None,
    categories: list[TaskCategory] | None = None,
    difficulties: list[DifficultyLevel] | None = None,
    max_tasks: int | None = None,
    temperature: float = 0.0,
    progress_callback: Callable[[float, str], None] | None = None,
    blind: bool = False,
    perturbation: str | None = None,
    task_ids: list[str] | None = None,
    adapter: VisionModelAdapter | None = None,
) -> EvalRunSummary:
    """Execute a blinded evaluation run against verified benchmark tasks.

    With ``blind=True`` the model gets the question but no image. Comparing a
    blind run with an image run of the same model shows how much of the score
    really depends on seeing the image.
    """
    init_db()
    settings = get_settings()
    if perturbation is not None and perturbation not in PERTURBATIONS:
        raise ValueError(f"Unknown perturbation '{perturbation}'. Choose from: {', '.join(PERTURBATIONS)}")
    if blind and perturbation:
        raise ValueError("A blind run sends no image, so it cannot also use an image perturbation.")
    if adapter is None:
        adapter = get_adapter(provider, model_name)

    with get_conn() as conn:
        task_rows = conn.execute(
            "SELECT task_json FROM tasks WHERE dataset_id = ? AND validation_status = ?",
            (dataset_id, ValidationStatus.ACCEPTED.value),
        ).fetchall()
        scene_rows = conn.execute(
            "SELECT scene_id, scene_json FROM scenes WHERE dataset_id = ?",
            (dataset_id,),
        ).fetchall()

    if not task_rows:
        raise ValueError(f"No validated accepted tasks found for dataset '{dataset_id}'.")

    scene_map: dict[str, SceneRepresentation] = {
        r["scene_id"]: SceneRepresentation.model_validate_json(r["scene_json"])
        for r in scene_rows
    }

    tasks = [BenchmarkTask.model_validate_json(r["task_json"]) for r in task_rows]
    baseline_pool = list(tasks)
    if categories:
        cat_set = set(categories)
        tasks = [t for t in tasks if t.category in cat_set]
    if difficulties:
        diff_set = set(difficulties)
        tasks = [t for t in tasks if t.difficulty in diff_set]
    if task_ids is not None:
        wanted = set(task_ids)
        tasks = [t for t in tasks if t.task_id in wanted]

    # Deterministic round-robin stratification across (category, difficulty)
    tasks.sort(key=lambda t: t.task_id)
    if max_tasks is not None and max_tasks > 0 and max_tasks < len(tasks):
        buckets: dict[tuple[str, str], list[BenchmarkTask]] = defaultdict(list)
        for t in tasks:
            buckets[(t.category.value, t.difficulty.value)].append(t)
        keys = sorted(buckets.keys())
        stratified: list[BenchmarkTask] = []
        while len(stratified) < max_tasks:
            progressed = False
            for k in keys:
                if buckets[k]:
                    stratified.append(buckets[k].pop(0))
                    progressed = True
                    if len(stratified) >= max_tasks:
                        break
            if not progressed:
                break
        tasks = stratified

    config = EvalRunConfig(
        run_id=run_id,
        dataset_id=dataset_id,
        provider=adapter.provider_name,
        model_name=adapter.model_name,
        is_mock=adapter.is_mock,
        categories=categories,
        difficulties=difficulties,
        max_tasks=max_tasks,
        temperature=temperature,
        blind=blind,
        perturbation=perturbation,
    )

    images_dir = settings.data_dir / "generated" / dataset_id / "images"
    perturbed_dir = settings.data_dir / "generated" / dataset_id / "perturbed"
    predictions: list[TaskPredictionRecord] = []
    total_tasks = len(tasks)

    def report(processed: int, message: str) -> None:
        if progress_callback is not None:
            progress_callback(0.03 + 0.92 * (processed / max(1, total_tasks)), message)

    mode = "BLIND (no image)" if blind else (f"image, {perturbation}" if perturbation else "image")
    report(0, f"Evaluating {total_tasks} verified tasks with {adapter.model_name} [{mode}]…")

    for idx, task in enumerate(tasks, start=1):
        img_path = None if blind else images_dir / task.image_filename
        if img_path is not None and perturbation:
            img_path = perturbed_image_path(img_path, perturbation, perturbed_dir)
        prompt = build_blind_prompt(task) if blind else build_blinded_prompt(task)
        resp = adapter.predict(img_path, prompt, temperature=temperature)

        scene = scene_map.get(task.scene_id)
        min_vis = 1.0
        obj_cnt = len(scene.objects) if scene else 0
        if scene and task.evidence_object_ids:
            vis_vals = [
                scene.get_object(oid).region_visibility.whole
                for oid in task.evidence_object_ids
                if scene.get_object(oid) is not None
            ]
            if vis_vals:
                min_vis = min(vis_vals)
        confusers: set[str] = set()
        if scene:
            for oid in task.evidence_object_ids:
                obj = scene.get_object(oid)
                if obj is None:
                    continue
                if obj.attributes.get("headwear") == "cap":
                    confusers.add("cap")
                if obj.attributes.get("hivis_lookalike_shirt"):
                    confusers.add("hivis_shirt")

        if resp.error:
            parsed, reasoning = None, None
            is_correct, score = False, 0.0
        else:
            parsed, reasoning = parse_model_output(resp.raw_text, task)
            is_correct, score = score_prediction(parsed, task)

        err_cat = classify_error(task, parsed, is_correct, resp.error, min_vis)

        rec = TaskPredictionRecord(
            run_id=run_id,
            task_id=task.task_id,
            scene_id=task.scene_id,
            category=task.category,
            difficulty=task.difficulty,
            question=task.question,
            reference_answer=task.reference_answer,
            raw_response=resp.raw_text,
            parsed_answer=parsed,
            reasoning_summary=reasoning,
            is_correct=is_correct,
            score=score,
            error_category=err_cat,
            latency_ms=resp.latency_ms,
            input_tokens=resp.input_tokens,
            output_tokens=resp.output_tokens,
            estimated_cost_usd=resp.estimated_cost_usd,
            api_error=resp.error,
            min_evidence_visibility=min_vis,
            object_count_in_scene=obj_cnt,
            visual_confusers=sorted(confusers),
        )
        predictions.append(rec)
        if idx % 10 == 0 or idx == len(tasks):
            logger.info(f"[{run_id}] Evaluated {idx}/{len(tasks)} tasks ({adapter.model_name})")
        report(idx, f"Evaluated {idx}/{total_tasks} tasks ({adapter.model_name})")

    if progress_callback is not None:
        progress_callback(0.97, "Computing stratified metrics and confidence intervals…")
    summary = compute_run_summary(config, predictions)
    attach_baselines(summary, baseline_pool, predictions)
    _persist_eval_run(summary, predictions)
    return summary


def attach_baselines(
    summary: EvalRunSummary,
    pool: list[BenchmarkTask],
    predictions: list[TaskPredictionRecord],
) -> None:
    """Score random/majority baselines on exactly the tasks the model answered."""
    scored_ids = [p.task_id for p in predictions if p.api_error is None]
    if not scored_ids:
        return
    base = compute_baselines(pool, scored_ids)
    summary.baselines = base
    summary.lift_over_majority = round(summary.overall_accuracy - base["majority"]["overall"], 4)
    summary.lift_over_random = round(summary.overall_accuracy - base["random"]["overall"], 4)


VISIBILITY_BINS = [(0.0, 0.4, "<40%"), (0.4, 0.6, "40-60%"), (0.6, 0.8, "60-80%"), (0.8, 0.95, "80-95%"), (0.95, 1.01, ">=95%")]
OBJECT_COUNT_BINS = [(0, 12, "<=11"), (12, 17, "12-16"), (17, 20, "17-19"), (20, 23, "20-22"), (23, 10_000, "23+")]
CONFUSER_CATEGORIES = {
    TaskCategory.ATTRIBUTE_RECOGNITION,
    TaskCategory.SAFETY_VIOLATION_DETECTION,
    TaskCategory.MULTI_STEP_REASONING,
}


def compute_difficulty_curves(predictions: list[TaskPredictionRecord]) -> dict[str, list[dict[str, Any]]]:
    """Accuracy as a function of controlled difficulty variables.

    Because scenes are generated, these variables are known exactly per task,
    so we can show *how* accuracy degrades rather than one aggregate number.
    """
    valid = [p for p in predictions if p.api_error is None]

    def binned(value_of, bins) -> list[dict[str, Any]]:
        rows = []
        for lo, hi, label in bins:
            scores = [p.score for p in valid if lo <= value_of(p) < hi]
            rows.append({
                "bin": label,
                "n": len(scores),
                "accuracy": round(sum(scores) / len(scores), 4) if scores else None,
            })
        return rows

    curves = {
        "evidence_visibility": binned(lambda p: p.min_evidence_visibility, VISIBILITY_BINS),
        "objects_in_scene": binned(lambda p: p.object_count_in_scene, OBJECT_COUNT_BINS),
    }
    ppe = [p for p in valid if p.category in CONFUSER_CATEGORIES]
    conf_rows = []
    for label, pick in (("no look-alike", lambda p: not p.visual_confusers), ("look-alike PPE present", lambda p: bool(p.visual_confusers))):
        scores = [p.score for p in ppe if pick(p)]
        conf_rows.append({"bin": label, "n": len(scores), "accuracy": round(sum(scores) / len(scores), 4) if scores else None})
    curves["ppe_lookalikes"] = conf_rows
    return curves


def compute_run_summary(config: EvalRunConfig, predictions: list[TaskPredictionRecord]) -> EvalRunSummary:
    """Compute exact aggregate & stratified evaluation metrics from predictions."""
    total = len(predictions)
    valid_preds = [p for p in predictions if p.api_error is None]
    failed = total - len(valid_preds)

    scores = [p.score for p in valid_preds]
    overall_acc = round(sum(scores) / len(scores), 4) if scores else 0.0
    ci_low, ci_high = bootstrap_accuracy_ci(scores)

    cat_groups: dict[str, list[float]] = defaultdict(list)
    diff_groups: dict[str, list[float]] = defaultdict(list)
    occ_groups: dict[str, list[float]] = defaultdict(list)
    cnt_groups: dict[str, list[float]] = defaultdict(list)

    tp = fp = fn = 0
    for p in valid_preds:
        cat_groups[p.category.value].append(p.score)
        diff_groups[p.difficulty.value].append(p.score)

        occ_bucket = "clear (>=0.85)" if p.min_evidence_visibility >= 0.85 else "occluded (<0.85)"
        occ_groups[occ_bucket].append(p.score)

        if p.object_count_in_scene <= 10:
            cnt_bucket = "low (<=10 objects)"
        elif p.object_count_in_scene <= 14:
            cnt_bucket = "medium (11-14 objects)"
        else:
            cnt_bucket = "high (15+ objects)"
        cnt_groups[cnt_bucket].append(p.score)

        # Binary Yes/No metrics
        if str(p.reference_answer) in ("Yes", "No"):
            ref_pos = str(p.reference_answer) == "Yes"
            pred_pos = str(p.parsed_answer) == "Yes"
            if ref_pos and pred_pos:
                tp += 1
            elif (not ref_pos) and pred_pos:
                fp += 1
            elif ref_pos and (not pred_pos):
                fn += 1

    precision = round(tp / (tp + fp), 4) if (tp + fp) > 0 else None
    recall = round(tp / (tp + fn), 4) if (tp + fn) > 0 else None
    f1 = (
        round(2 * precision * recall / (precision + recall), 4)
        if precision is not None and recall is not None and (precision + recall) > 0
        else None
    )

    err_counts = Counter(p.error_category.value for p in predictions if not p.is_correct)
    latencies = [p.latency_ms for p in valid_preds if p.latency_ms > 0]
    avg_lat = round(sum(latencies) / len(latencies), 2) if latencies else 0.0

    costs = [p.estimated_cost_usd for p in valid_preds if p.estimated_cost_usd is not None]
    total_cost = round(sum(costs), 6) if costs else None

    curves = compute_difficulty_curves(predictions)

    return EvalRunSummary(
        difficulty_curves=curves,
        config=config,
        status="completed",
        total_tasks=total,
        evaluated_tasks=len(valid_preds),
        failed_api_calls=failed,
        overall_accuracy=overall_acc,
        ci_95_low=ci_low,
        ci_95_high=ci_high,
        category_accuracy={k: round(sum(v) / len(v), 4) for k, v in sorted(cat_groups.items())},
        difficulty_accuracy={k: round(sum(v) / len(v), 4) for k, v in sorted(diff_groups.items())},
        accuracy_by_occlusion={k: round(sum(v) / len(v), 4) for k, v in sorted(occ_groups.items())},
        accuracy_by_object_count={k: round(sum(v) / len(v), 4) for k, v in sorted(cnt_groups.items())},
        error_distribution=dict(err_counts),
        avg_latency_ms=avg_lat,
        total_cost_usd=total_cost,
        precision_binary=precision,
        recall_binary=recall,
        f1_binary=f1,
    )


def _persist_eval_run(summary: EvalRunSummary, predictions: list[TaskPredictionRecord]) -> None:
    settings = get_settings()
    run_dir = settings.experiments_dir / summary.config.run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "summary.json").write_text(summary.model_dump_json(indent=2), encoding="utf-8")
    with (run_dir / "predictions.jsonl").open("w", encoding="utf-8") as f:
        for p in predictions:
            f.write(p.model_dump_json() + "\n")

    with get_conn() as conn:
        conn.execute("DELETE FROM predictions WHERE run_id = ?", (summary.config.run_id,))
        conn.execute("DELETE FROM eval_runs WHERE run_id = ?", (summary.config.run_id,))
        conn.execute(
            """
            INSERT INTO eval_runs (
                run_id, dataset_id, provider, model_name, is_mock, status,
                total_tasks, evaluated_tasks, overall_accuracy, avg_latency_ms,
                total_cost_usd, summary_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                summary.config.run_id,
                summary.config.dataset_id,
                summary.config.provider,
                summary.config.model_name,
                1 if summary.config.is_mock else 0,
                summary.status,
                summary.total_tasks,
                summary.evaluated_tasks,
                summary.overall_accuracy,
                summary.avg_latency_ms,
                summary.total_cost_usd,
                summary.model_dump_json(),
                summary.config.created_at,
            ),
        )
        conn.executemany(
            """
            INSERT INTO predictions (
                run_id, task_id, scene_id, category, difficulty,
                is_correct, score, error_category, latency_ms, prediction_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    p.run_id,
                    p.task_id,
                    p.scene_id,
                    p.category.value,
                    p.difficulty.value,
                    1 if p.is_correct else 0,
                    p.score,
                    p.error_category.value,
                    p.latency_ms,
                    p.model_dump_json(),
                )
                for p in predictions
            ],
        )
