"""Tests for answer-prior balancing and the human validation kit."""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.evaluators.baselines import compute_baselines, load_accepted_tasks
from app.evaluators.human_eval import _cohen_kappa, export_human_sheet, score_human_answers
from app.schemas.scene import DifficultyLevel
from app.schemas.task import AnswerType, BenchmarkTask, TaskCategory, ValidationStatus
from app.services.answer_balance import (
    BALANCE_REJECTION_REASON,
    balance_answer_priors,
    question_family,
    target_share,
)
from app.services.dataset_factory import build_dataset


def _task(task_id: str, ref, question="Is the exit obstructed?", cf=False, diff=DifficultyLevel.EASY) -> BenchmarkTask:
    t = BenchmarkTask(
        task_id=task_id,
        scene_id=task_id.split("__")[0],
        image_filename="x.png",
        category=TaskCategory.SAFETY_VIOLATION_DETECTION,
        difficulty=diff,
        question=question,
        answer_type=AnswerType.BOOLEAN,
        choices=["Yes", "No"],
        reference_answer=ref,
        is_counterfactual=cf,
    )
    t.validation.status = ValidationStatus.ACCEPTED
    return t


def _accepted(tasks):
    return [t for t in tasks if t.validation.status == ValidationStatus.ACCEPTED]


def test_question_family_ignores_marker_labels() -> None:
    a = _task("s1__x", "Yes", question="Is worker [A] wearing a helmet?")
    b = _task("s2__x", "No", question="Is worker [C] wearing  a helmet?")
    assert question_family(a) == question_family(b)
    assert question_family(a) != question_family(_task("s3__x", "No", question="Is worker [A] wearing a vest?"))


def test_target_share_by_answer_count() -> None:
    assert target_share(2) == 0.55
    assert abs(target_share(3) - (1 / 3 + 0.15)) < 1e-9
    assert target_share(4) == 0.40


def test_balancing_caps_majority_and_logs_reason() -> None:
    tasks = [_task(f"s{i}__exit", "Yes") for i in range(17)] + [_task(f"n{i}__exit", "No") for i in range(4)]
    audit = balance_answer_priors(tasks, seed=1)
    kept = Counter(t.reference_answer for t in _accepted(tasks))
    assert kept["No"] == 4  # minority never dropped
    assert kept["Yes"] / sum(kept.values()) <= 0.55 + 1e-9
    dropped = [t for t in tasks if t.validation.status == ValidationStatus.REJECTED]
    assert dropped and all(BALANCE_REJECTION_REASON in t.validation.rejection_reasons for t in dropped)
    fam = audit[question_family(tasks[0])]
    assert fam["dropped"] == len(dropped) and fam["majority_share_before"] > 0.8


def test_balancing_never_drops_counterfactual_tasks() -> None:
    tasks = [_task(f"cf{i}__exit", "Yes", cf=True) for i in range(6)] + [_task(f"s{i}__exit", "Yes") for i in range(10)]
    tasks += [_task(f"n{i}__exit", "No") for i in range(3)]
    balance_answer_priors(tasks, seed=1)
    assert all(t.validation.status == ValidationStatus.ACCEPTED for t in tasks if t.is_counterfactual)


def test_balancing_is_deterministic_and_skips_single_answer_families() -> None:
    def run():
        ts = [_task(f"s{i:02d}__exit", "Yes" if i % 5 else "No") for i in range(30)]
        balance_answer_priors(ts, seed=42)
        return sorted(t.task_id for t in _accepted(ts))

    assert run() == run()
    same = [_task(f"s{i}__exit", "Yes", question="Only yes?") for i in range(5)]
    audit = balance_answer_priors(same)
    assert all(t.validation.status == ValidationStatus.ACCEPTED for t in same)
    assert audit[question_family(same[0])]["degenerate_single_answer"] is True


def test_balanced_dataset_lowers_majority_baseline(tmp_path: Path, monkeypatch) -> None:
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "db_path", tmp_path / "test.db")
    monkeypatch.setattr(settings, "data_dir", tmp_path / "datasets")
    monkeypatch.setattr(settings, "experiments_dir", tmp_path / "experiments")
    settings.ensure_directories()

    kwargs = dict(name="t", scenes_per_difficulty=8, counterfactual_groups=1, base_seed=99)
    _, q_raw = build_dataset(dataset_id="raw", balance_answers=False, **kwargs)
    _, q_bal = build_dataset(dataset_id="bal", balance_answers=True, **kwargs)
    assert q_raw.balance_downsampled == 0
    assert q_bal.balance_downsampled > 0
    assert q_bal.rejection_reasons.get(BALANCE_REJECTION_REASON) == q_bal.balance_downsampled
    maj_raw = compute_baselines(load_accepted_tasks("raw"))["majority"]["overall"]
    maj_bal = compute_baselines(load_accepted_tasks("bal"))["majority"]["overall"]
    assert maj_bal < maj_raw

    # ---- human validation kit on the balanced dataset ----
    out = export_human_sheet("bal", n=12, seed=3)
    sample_ids = json.loads((out / "sample.json").read_text())["task_ids"]
    assert len(sample_ids) == 12 and (out / "index.html").exists()
    page = (out / "index.html").read_text()
    tasks = {t.task_id: t for t in load_accepted_tasks("bal")}
    assert all(f'data-task="{tid}"' in page for tid in sample_ids)

    def write(name: str, answer_for) -> Path:
        p = out / f"answers_{name}.csv"
        with p.open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["task_id", "answer"])
            for i, tid in enumerate(sample_ids):
                w.writerow([tid, answer_for(i, tasks[tid])])
        return p

    def flip(t: BenchmarkTask):
        ref = t.reference_answer
        if isinstance(ref, int):
            return ref + 1
        return next(c for c in t.choices if c != ref)

    perfect = write("perfect", lambda i, t: t.reference_answer)
    mostly = write("mostly", lambda i, t: t.reference_answer if i else flip(t))
    wrong_same = write("echo", lambda i, t: t.reference_answer if i else flip(t))
    r = score_human_answers("bal", [perfect, mostly, wrong_same])
    assert r["per_annotator"]["perfect"]["accuracy"] == 1.0
    assert r["per_annotator"]["mostly"]["accuracy"] < 1.0
    # Two of three annotators agree on the same wrong answer for task 0 -> flagged as suspect.
    assert [s["task_id"] for s in r["suspect_reference_answers"]] == [sample_ids[0]]
    assert (out / "human_scores.json").exists()


def test_cohen_kappa_edges() -> None:
    assert _cohen_kappa(["a", "b", "a", "b"], ["a", "b", "a", "b"]) == 1.0
    assert _cohen_kappa(["a", "a"], ["a", "a"]) == 1.0
    k = _cohen_kappa(["a", "b", "a", "b"], ["b", "a", "b", "a"])
    assert k is not None and k < 0


def test_anthropic_adapter_handles_thinking_and_refusal(tmp_path: Path, monkeypatch) -> None:
    import app.model_adapters.openai_anthropic as mod

    sent: list[dict] = []
    replies: list[dict] = []

    class FakeResp:
        def __init__(self, data):
            self._data = data

        def raise_for_status(self):
            return None

        def json(self):
            return self._data

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, url, headers=None, json=None):
            sent.append(json)
            return FakeResp(replies.pop(0))

    monkeypatch.setattr(mod.httpx, "Client", FakeClient)
    img = tmp_path / "x.png"
    img.write_bytes(b"\x89PNG")
    adapter = mod.AnthropicVisionAdapter(api_key="test-key")
    assert adapter.model_name == "claude-opus-5-5"

    replies.append({
        "stop_reason": "end_turn",
        "content": [{"type": "thinking", "thinking": ""}, {"type": "text", "text": '{"answer": "Yes"}'}],
        "usage": {"input_tokens": 10, "output_tokens": 5},
    })
    ok = adapter.predict(img, "Q?")
    assert ok.error is None and ok.raw_text == '{"answer": "Yes"}'
    assert "temperature" not in sent[-1]  # rejected by current Claude models
    assert sent[-1]["messages"][0]["content"][0]["type"] == "image"

    replies.append({"stop_reason": "refusal", "stop_details": {"category": "cyber"}, "content": [], "usage": {}})
    refused = adapter.predict(None, "Q?")
    assert refused.error == "refusal: cyber"
    assert all(b["type"] == "text" for b in sent[-1]["messages"][0]["content"])  # blind: no image block
