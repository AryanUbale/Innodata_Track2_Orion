"""Integration tests for dataset factory, evaluation scoring, mock isolation, and FastAPI routes."""

from __future__ import annotations

import sys
from pathlib import Path
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.analytics.report_generator import generate_research_insights
from app.evaluators.runner import parse_model_output, run_evaluation, score_prediction
from app.main import app
from app.schemas.scene import DifficultyLevel
from app.schemas.task import AnswerType, BenchmarkTask, TaskCategory
from app.services.dataset_factory import build_dataset, export_dataset_zip


def _dummy_task(ans_type: AnswerType, ref, choices=None) -> BenchmarkTask:
    return BenchmarkTask(
        task_id="t1",
        scene_id="s1",
        image_filename="s1.png",
        category=TaskCategory.OBJECT_COUNTING,
        difficulty=DifficultyLevel.EASY,
        question="Test?",
        answer_type=ans_type,
        choices=choices,
        reference_answer=ref,
    )


def test_resilient_answer_parsing_and_scoring() -> None:
    """Parser must handle code fences, word numbers, and marker prefixes fairly."""
    t_int = _dummy_task(AnswerType.INTEGER, 3)
    ans, _ = parse_model_output('```json\n{"answer": "three", "reasoning": "Counted 3."}\n```', t_int)
    assert ans == 3
    ok, _ = score_prediction(ans, t_int)
    assert ok is True

    t_choice = _dummy_task(AnswerType.CHOICE, "B", choices=["A", "B", "C"])
    ans_c, _ = parse_model_output('{"answer": "Worker [B]"}', t_choice)
    assert ans_c == "B"
    ok_c, _ = score_prediction(ans_c, t_choice)
    assert ok_c is True


def test_dataset_build_mock_eval_and_real_isolation(tmp_path: Path, monkeypatch) -> None:
    """Dataset factory + mock eval run end-to-end, while real insights exclude mock runs."""
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "db_path", tmp_path / "test.db")
    monkeypatch.setattr(settings, "data_dir", tmp_path / "datasets")
    monkeypatch.setattr(settings, "experiments_dir", tmp_path / "experiments")
    settings.ensure_directories()

    ds_id = "test_ds_unit"
    ds_dir, quality = build_dataset(
        dataset_id=ds_id,
        name="Unit Test Dataset",
        scenes_per_difficulty=2,
        counterfactual_groups=1,
        base_seed=555,
    )
    assert (ds_dir / "tasks.jsonl").exists()
    assert quality.total_scenes == 9  # 2*3 standard + 1*3 counterfactual
    assert quality.accepted_tasks > 0

    zip_path = export_dataset_zip(ds_id)
    assert zip_path.exists()

    summary = run_evaluation(
        run_id="test_mock_run_01",
        dataset_id=ds_id,
        provider="mock_demo",
        max_tasks=12,
    )
    assert summary.config.is_mock is True
    assert summary.evaluated_tasks == 12

    # Real insights (include_mock=False) must NOT mix mock run into evaluated_runs
    real_insights = generate_research_insights(dataset_id=ds_id, include_mock=False)
    assert all(r["config"]["run_id"] != "test_mock_run_01" for r in real_insights["evaluated_runs"])

    # Mock-included insights should see it
    mock_insights = generate_research_insights(dataset_id=ds_id, include_mock=True)
    assert any(r["config"]["run_id"] == "test_mock_run_01" for r in mock_insights["evaluated_runs"])


def test_fastapi_endpoints() -> None:
    """Smoke test core REST API endpoints."""
    client = TestClient(app)
    assert client.get("/api/health").status_code == 200
    ov = client.get("/api/overview")
    assert ov.status_code == 200
    assert "total_valid_tasks" in ov.json()

    tasks_resp = client.get("/api/tasks?limit=5")
    assert tasks_resp.status_code == 200
    assert "items" in tasks_resp.json()

    settings_resp = client.get("/api/settings/status")
    assert settings_resp.status_code == 200
    assert "gemini" in settings_resp.json()["providers"]
