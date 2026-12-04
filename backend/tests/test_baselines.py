"""Tests for non-visual baselines (random, leave-one-out majority) and blind evaluation mode."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.analytics.report_generator import generate_research_insights
from app.evaluators.baselines import compute_baselines, template_key
from app.evaluators.runner import run_evaluation
from app.model_adapters.base import build_blind_prompt, build_blinded_prompt
from app.model_adapters.mock_adapter import MockDemoVisionAdapter
from app.schemas.scene import DifficultyLevel
from app.schemas.task import AnswerType, BenchmarkTask, TaskCategory
from app.services.dataset_factory import build_dataset


def _task(task_id: str, ans_type: AnswerType, ref, choices=None, cat=TaskCategory.SCENE_UNDERSTANDING) -> BenchmarkTask:
    return BenchmarkTask(
        task_id=task_id,
        scene_id=task_id.split("__")[0],
        image_filename="x.png",
        category=cat,
        difficulty=DifficultyLevel.EASY,
        question="Q?",
        answer_type=ans_type,
        choices=choices,
        reference_answer=ref,
    )


def test_template_key_strips_scene_and_target_index() -> None:
    t = _task("ds_easy_001__attr_helmet_worker_02", AnswerType.BOOLEAN, "Yes")
    assert template_key(t) == "attr_helmet_worker"
    assert template_key(_task("ds_easy_001__cnt_worker", AnswerType.INTEGER, 3)) == "cnt_worker"


def test_random_baseline_uses_answer_space() -> None:
    pool = [
        _task("s1__yn", AnswerType.BOOLEAN, "Yes"),
        _task("s2__mc", AnswerType.CHOICE, "A", choices=["A", "B", "C", "D"]),
        _task("s3__cnt", AnswerType.INTEGER, 1),
        _task("s4__cnt", AnswerType.INTEGER, 4),  # observed range 1..4 -> 4 options
    ]
    b = compute_baselines(pool)
    expected = (0.5 + 0.25 + 0.25 + 0.25) / 4
    assert abs(b["random"]["overall"] - round(expected, 4)) < 1e-9


def test_majority_baseline_is_leave_one_out() -> None:
    # 3 Yes, 1 No. Leave-one-out: each Yes task still sees Yes as majority (correct),
    # the No task sees 3 Yes (wrong) -> 3/4. An in-sample majority would also give 3/4,
    # so add a 1-1 template where in-sample would cheat but LOO must score 0.
    pool = [_task(f"s{i}__yn", AnswerType.BOOLEAN, a) for i, a in enumerate(["Yes", "Yes", "Yes", "No"])]
    assert compute_baselines(pool)["majority"]["overall"] == 0.75

    split = [_task("a__pair", AnswerType.BOOLEAN, "Yes"), _task("b__pair", AnswerType.BOOLEAN, "No")]
    # Each task, with itself removed, sees only the *other* answer -> always wrong.
    assert compute_baselines(split)["majority"]["overall"] == 0.0


def test_baselines_restricted_to_scored_subset() -> None:
    pool = [_task(f"s{i}__yn", AnswerType.BOOLEAN, a) for i, a in enumerate(["Yes", "Yes", "Yes", "No"])]
    b = compute_baselines(pool, scored_task_ids=["s3__yn"])
    assert b["n_tasks"] == 1
    assert b["majority"]["overall"] == 0.0  # the lone 'No' task is guessed 'yes'


def test_blind_prompt_never_mentions_seeing_the_image() -> None:
    t = _task("s1__yn", AnswerType.BOOLEAN, "Yes")
    blind = build_blind_prompt(t)
    assert "NOT available" in blind
    assert '"Yes" or "No"' in blind  # same answer format as the image prompt
    assert "NOT available" not in build_blinded_prompt(t)


def test_mock_adapter_accepts_no_image() -> None:
    resp = MockDemoVisionAdapter().predict(None, build_blind_prompt(_task("s1__yn", AnswerType.BOOLEAN, "Yes")))
    assert resp.error is None and '"answer"' in resp.raw_text


def test_blind_run_attaches_baselines_and_vision_gap(tmp_path: Path, monkeypatch) -> None:
    from app.core.config import get_settings
    import app.model_adapters.mock_adapter as mock_mod

    settings = get_settings()
    monkeypatch.setattr(settings, "db_path", tmp_path / "test.db")
    monkeypatch.setattr(settings, "data_dir", tmp_path / "datasets")
    monkeypatch.setattr(settings, "experiments_dir", tmp_path / "experiments")
    settings.ensure_directories()

    ds_id = "test_ds_baselines"
    build_dataset(dataset_id=ds_id, name="Baselines", scenes_per_difficulty=2, counterfactual_groups=1, base_seed=777)

    # Blind runs must never open an image file.
    seen: list = []
    real_predict = mock_mod.MockDemoVisionAdapter.predict

    def spy(self, image_path, prompt, temperature=0.0):
        seen.append(image_path)
        return real_predict(self, image_path, prompt, temperature)

    monkeypatch.setattr(mock_mod.MockDemoVisionAdapter, "predict", spy)

    img = run_evaluation(run_id="run_img", dataset_id=ds_id, provider="mock_demo", max_tasks=20)
    assert all(p is not None for p in seen)
    seen.clear()
    blind = run_evaluation(run_id="run_blind", dataset_id=ds_id, provider="mock_demo", max_tasks=20, blind=True)
    assert seen and all(p is None for p in seen)

    assert blind.config.blind is True and img.config.blind is False
    for s in (img, blind):
        assert s.baselines is not None
        assert s.baselines["n_tasks"] == s.evaluated_tasks
        assert 0.0 <= s.baselines["random"]["overall"] <= 1.0
        assert s.lift_over_majority == round(s.overall_accuracy - s.baselines["majority"]["overall"], 4)

    insights = generate_research_insights(dataset_id=ds_id, include_mock=True)
    assert {r["run_id"] for r in insights["model_vs_baselines"]} == {"run_img", "run_blind"}
    assert len(insights["vision_gap"]) == 1
    assert "Model vs Non-Visual Baselines" in insights["markdown_report"]

    from app.main import app

    resp = TestClient(app).get(f"/api/datasets/{ds_id}/baselines")
    assert resp.status_code == 200
    body = resp.json()
    assert body["dataset_id"] == ds_id and body["n_tasks"] > 0
    assert TestClient(app).get("/api/datasets/does_not_exist/baselines").status_code == 404
