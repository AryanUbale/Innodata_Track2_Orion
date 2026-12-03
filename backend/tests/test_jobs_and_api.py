"""Integration tests for durable background jobs, API safety, and pagination."""

from __future__ import annotations

import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings
from app.main import app
from app.services.jobs import enqueue_dataset_build, enqueue_evaluation, get_job


def _wait_for_job(job_id: str, timeout: float = 120.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = get_job(job_id)
        assert job is not None
        if job["status"] in {"completed", "failed"}:
            return job
        time.sleep(0.05)
    raise AssertionError(f"Job {job_id} did not finish within {timeout}s")


def _isolate_storage(monkeypatch, tmp_path: Path) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "db_path", tmp_path / "jobs.db")
    monkeypatch.setattr(settings, "data_dir", tmp_path / "datasets")
    monkeypatch.setattr(settings, "experiments_dir", tmp_path / "experiments")
    settings.ensure_directories()


def test_background_dataset_build_and_mock_evaluation(tmp_path: Path, monkeypatch) -> None:
    """Dataset generation and blinded evaluation must run through job handles."""
    _isolate_storage(monkeypatch, tmp_path)

    build_job = enqueue_dataset_build(
        {
            "dataset_id": "job_unit_ds",
            "name": "Job Unit Dataset",
            "scenes_per_difficulty": 1,
            "counterfactual_groups": 0,
            "base_seed": 910,
            "environment": None,
        }
    )
    assert build_job["status"] in {"queued", "running", "completed"}

    finished_build = _wait_for_job(build_job["job_id"])
    assert finished_build["status"] == "completed", finished_build.get("error")
    assert finished_build["progress"] == 1.0
    quality = finished_build["result"]["quality_report"]
    assert quality["total_scenes"] == 3
    assert quality["accepted_tasks"] > 0

    eval_job = enqueue_evaluation(
        {
            "dataset_id": "job_unit_ds",
            "provider": "mock_demo",
            "model_name": "demo-baseline-v1",
            "max_tasks": 4,
            "categories": None,
            "difficulties": None,
        }
    )
    finished_eval = _wait_for_job(eval_job["job_id"])
    assert finished_eval["status"] == "completed", finished_eval.get("error")
    summary = finished_eval["result"]["summary"]
    assert summary["config"]["is_mock"] is True
    assert summary["evaluated_tasks"] == 4
    assert finished_eval["run_id"] == summary["config"]["run_id"]


def test_api_job_lifecycle_pagination_and_validation(tmp_path: Path, monkeypatch) -> None:
    """The REST layer must expose jobs, paginated tasks, and reject unsafe IDs."""
    _isolate_storage(monkeypatch, tmp_path)
    client = TestClient(app)

    # Unsafe dataset identifiers are rejected before any filesystem operation.
    bad = client.post("/api/datasets/build", json={"dataset_id": "../escape"})
    assert bad.status_code == 422

    created = client.post(
        "/api/datasets/build",
        json={
            "dataset_id": "api_job_ds",
            "name": "API Job Dataset",
            "scenes_per_difficulty": 1,
            "counterfactual_groups": 0,
            "base_seed": 77,
        },
    )
    assert created.status_code == 202, created.text
    job_id = created.json()["job_id"]

    deadline = time.time() + 120
    job = None
    while time.time() < deadline:
        response = client.get(f"/api/jobs/{job_id}")
        assert response.status_code == 200
        job = response.json()
        if job["status"] in {"completed", "failed"}:
            break
        time.sleep(0.05)
    assert job is not None and job["status"] == "completed", job

    jobs_response = client.get("/api/jobs?limit=5")
    assert jobs_response.status_code == 200
    assert jobs_response.json()["items"][0]["job_id"] == job_id

    tasks_response = client.get("/api/tasks?dataset_id=api_job_ds&limit=2&offset=0")
    assert tasks_response.status_code == 200
    payload = tasks_response.json()
    assert payload["total"] >= 1
    assert len(payload["items"]) <= 2
    assert payload["items"][0]["image_url"].startswith("/static/datasets/generated/")

    second_page = client.get("/api/tasks?dataset_id=api_job_ds&limit=2&offset=2")
    assert second_page.status_code == 200
    first_ids = {item["task_id"] for item in payload["items"]}
    assert first_ids.isdisjoint({item["task_id"] for item in second_page.json()["items"]})

    export_bad = client.get("/api/datasets/bad.id/export")
    assert export_bad.status_code == 400

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["database"] == "ok"

    run = client.post(
        "/api/evaluations/run",
        json={
            "dataset_id": "api_job_ds",
            "provider": "mock_demo",
            "max_tasks": 3,
        },
    )
    assert run.status_code == 202, run.text
    finished = _wait_for_job(run.json()["job_id"])
    assert finished["status"] == "completed", finished.get("error")
    assert finished["result"]["summary"]["evaluated_tasks"] == 3


def test_optional_write_protection(tmp_path: Path, monkeypatch) -> None:
    """When an API key is configured, mutating endpoints require it."""
    _isolate_storage(monkeypatch, tmp_path)
    settings = get_settings()
    monkeypatch.setattr(settings, "api_key", "unit-secret")
    client = TestClient(app)

    payload = {"seed": 11, "difficulty": "easy", "environment": "warehouse", "lighting": "normal"}

    missing = client.post("/api/scenes/preview", json=payload)
    assert missing.status_code == 401

    wrong = client.post("/api/scenes/preview", json=payload, headers={"X-API-Key": "nope"})
    assert wrong.status_code == 401

    allowed = client.post(
        "/api/scenes/preview",
        json=payload,
        headers={"X-API-Key": "unit-secret"},
    )
    assert allowed.status_code == 200, allowed.text
    assert allowed.json()["scene"]["metadata"]["seed"] == 11
