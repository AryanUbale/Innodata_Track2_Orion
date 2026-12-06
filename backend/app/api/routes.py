"""REST API endpoints powering the SITEGUARD AI Research Dashboard.

Expensive operations (dataset synthesis, blinded evaluation) are queued as
durable background jobs. Mutating endpoints can be protected with
``SITEGUARD_API_KEY`` and are rate limited per client.
"""

from __future__ import annotations

import json
import time
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.analytics.report_generator import generate_research_insights
from app.core.config import get_settings
from app.evaluators.baselines import dataset_baselines
from app.core.security import (
    enforce_rate_limit,
    ensure_safe_identifier,
    require_write_access,
)
from app.database.db import get_conn, init_db
from app.renderers.scene_renderer import save_render_outputs
from app.scene_engine.generator import generate_scene
from app.schemas.evaluation import EvalRunSummary, TaskPredictionRecord
from app.schemas.scene import DifficultyLevel, EnvironmentType, LightingCondition, SceneRepresentation
from app.schemas.task import TaskCategory, TaskQualityReport
from app.services.dataset_factory import export_dataset_zip
from app.services.human_baseline import sample_tasks_for_humans, score_human_run
from app.services.real_validation import export_validation_set, save_labels, validation_summary
from app.services.jobs import (
    count_active_jobs,
    enqueue_dataset_build,
    enqueue_evaluation,
    enqueue_inspection,
    get_job,
    list_jobs,
)

router = APIRouter(prefix="/api", tags=["siteguard"])

_STARTED_AT = time.time()
_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$"
_PROVIDER_PATTERN = r"^(gemini|openai|anthropic|mock_demo|mock|demo)$"


class DatasetBuildRequest(BaseModel):
    dataset_id: str = Field(default_factory=lambda: f"siteguard_{uuid.uuid4().hex[:6]}", pattern=_ID_PATTERN)
    name: str = Field(default="Warehouse Safety Benchmark", min_length=1, max_length=160)
    scenes_per_difficulty: int = Field(default=6, ge=1, le=50)
    counterfactual_groups: int = Field(default=3, ge=0, le=20)
    base_seed: int = Field(default=2026, ge=0, le=2_147_483_647)
    environment: EnvironmentType | None = None
    balance_answers: bool = True  # downsample skewed answers so guessing can't score well


class ScenePreviewRequest(BaseModel):
    seed: int = Field(default=42, ge=0, le=2_147_483_647)
    difficulty: DifficultyLevel = DifficultyLevel.MEDIUM
    environment: EnvironmentType = EnvironmentType.WAREHOUSE
    lighting: LightingCondition = LightingCondition.NORMAL


class ImageInspectRequest(BaseModel):
    image_base64: str = Field(min_length=16, max_length=14_500_000)  # ~10 MB file as base64
    provider: str = Field(default="gemini", pattern=_PROVIDER_PATTERN)
    model_name: str | None = Field(default=None, max_length=128)
    robustness_test: bool = False  # also inspect a CCTV-degraded copy and compare answers
    occlusion_test: bool = False  # hide confidently judged heads and check the model abstains


class WorkerTruth(BaseModel):
    id: str = Field(max_length=12)
    is_worker: bool = True
    helmet: str = Field(default="unclear", pattern=r"^(yes|no|unclear)$")
    vest: str = Field(default="unclear", pattern=r"^(yes|no|unclear)$")


class RealLabelsRequest(BaseModel):
    true_counts: dict[str, int | None] = Field(default_factory=dict)
    workers: list[WorkerTruth] = Field(default_factory=list, max_length=100)


class HumanAnswer(BaseModel):
    task_id: str = Field(max_length=200)
    answer: str = Field(max_length=200)


class HumanRunRequest(BaseModel):
    dataset_id: str = Field(pattern=_ID_PATTERN)
    annotator: str = Field(min_length=1, max_length=40)
    answers: list[HumanAnswer] = Field(min_length=1, max_length=500)


class EvalRunRequest(BaseModel):
    dataset_id: str = Field(pattern=_ID_PATTERN)
    provider: str = Field(default="gemini", pattern=_PROVIDER_PATTERN)
    model_name: str | None = Field(default=None, max_length=128)
    max_tasks: int | None = Field(default=24, ge=1, le=500)
    categories: list[TaskCategory] | None = None
    difficulties: list[DifficultyLevel] | None = None
    blind: bool = False  # question only, no image: measures what is answerable without vision
    perturbation: str | None = Field(default=None, pattern=r"^(blur|jpeg|noise|lowlight|lowres|cctv)$")


def _safe_load_summary(raw: str) -> dict[str, Any] | None:
    try:
        return json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return None


@router.get("/health")
def health() -> dict[str, Any]:
    """Liveness/readiness probe with database and worker visibility."""
    database = "ok"
    try:
        init_db()
        with get_conn() as conn:
            conn.execute("SELECT 1").fetchone()
    except Exception:  # noqa: BLE001 - report degraded instead of crashing probes
        database = "error"

    settings = get_settings()
    return {
        "status": "ok" if database == "ok" else "degraded",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
        "database": database,
        "active_jobs": count_active_jobs(),
        "uptime_seconds": round(time.time() - _STARTED_AT, 1),
    }


@router.get("/overview")
def get_overview() -> dict[str, Any]:
    init_db()
    with get_conn() as conn:
        datasets = conn.execute("SELECT * FROM datasets ORDER BY created_at DESC").fetchall()
        runs = conn.execute("SELECT * FROM eval_runs ORDER BY created_at DESC").fetchall()
        accepted_tasks = conn.execute(
            "SELECT category, difficulty FROM tasks WHERE validation_status = 'accepted'"
        ).fetchall()

    total_scenes = sum(int(d["total_scenes"] or 0) for d in datasets)
    real_runs = [r for r in runs if not r["is_mock"]]
    mock_runs = [r for r in runs if r["is_mock"]]

    cat_dist: dict[str, int] = {}
    diff_dist: dict[str, int] = {}
    for task in accepted_tasks:
        cat_dist[task["category"]] = cat_dist.get(task["category"], 0) + 1
        diff_dist[task["difficulty"]] = diff_dist.get(task["difficulty"], 0) + 1

    recent_experiments = [
        summary
        for summary in (_safe_load_summary(row["summary_json"]) for row in runs[:8])
        if summary is not None
    ]

    return {
        "total_datasets": len(datasets),
        "total_scenes": total_scenes,
        "total_valid_tasks": len(accepted_tasks),
        "evaluated_models_real": len(
            {f"{r['provider']}/{r['model_name']}" for r in real_runs}
        ),
        "completed_experiments_real": len(real_runs),
        "completed_experiments_mock": len(mock_runs),
        "category_distribution": cat_dist,
        "difficulty_distribution": diff_dist,
        "recent_experiments": recent_experiments,
        "datasets": [
            {
                "dataset_id": d["dataset_id"],
                "name": d["name"],
                "total_scenes": d["total_scenes"],
                "accepted_tasks": d["accepted_tasks"],
                "rejected_tasks": d["rejected_tasks"],
                "acceptance_rate": d["acceptance_rate"],
                "created_at": d["created_at"],
            }
            for d in datasets
        ],
    }


@router.post(
    "/scenes/preview",
    dependencies=[Depends(require_write_access), Depends(enforce_rate_limit)],
)
def preview_single_scene(req: ScenePreviewRequest) -> dict[str, Any]:
    settings = get_settings()
    preview_dir = settings.data_dir / "generated" / "_preview"
    scene_id = f"preview_{req.seed}_{req.difficulty.value}_{req.environment.value}"
    res = generate_scene(
        scene_id=scene_id,
        seed=req.seed,
        difficulty=req.difficulty,
        environment=req.environment,
        lighting=req.lighting,
        render_marked=True,
    )
    save_render_outputs(res, preview_dir)
    return {
        "image_url": f"/static/datasets/generated/_preview/{res.scene.metadata.image_filename}",
        "marked_image_url": f"/static/datasets/generated/_preview/{scene_id}_marked.png",
        "scene": res.scene.model_dump(),
    }


@router.get("/datasets")
def list_datasets() -> list[dict[str, Any]]:
    init_db()
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM datasets ORDER BY created_at DESC").fetchall()
    return [
        {
            "dataset_id": r["dataset_id"],
            "name": r["name"],
            "base_seed": r["base_seed"],
            "total_scenes": r["total_scenes"],
            "accepted_tasks": r["accepted_tasks"],
            "rejected_tasks": r["rejected_tasks"],
            "acceptance_rate": r["acceptance_rate"],
            "quality_report": TaskQualityReport.model_validate_json(
                r["quality_report_json"]
            ).model_dump(),
            "created_at": r["created_at"],
        }
        for r in rows
    ]


@router.post(
    "/datasets/build",
    status_code=202,
    dependencies=[Depends(require_write_access), Depends(enforce_rate_limit)],
)
def create_dataset(req: DatasetBuildRequest) -> dict[str, Any]:
    """Queue dataset generation and return immediately with a job handle."""
    return enqueue_dataset_build(req.model_dump())


@router.get("/datasets/{dataset_id}/export")
def download_dataset_zip(dataset_id: str) -> FileResponse:
    ensure_safe_identifier(dataset_id, "dataset_id")
    try:
        zip_path = export_dataset_zip(dataset_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return FileResponse(
        path=zip_path,
        filename=f"{dataset_id}.zip",
        media_type="application/zip",
    )


@router.get("/datasets/{dataset_id}/baselines")
def get_dataset_baselines(dataset_id: str) -> dict[str, Any]:
    """Random-guess and majority-answer baselines for a dataset."""
    ensure_safe_identifier(dataset_id, "dataset_id")
    try:
        return dataset_baselines(dataset_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/tasks")
def browse_tasks(
    dataset_id: str | None = None,
    category: str | None = None,
    difficulty: str | None = None,
    validation_status: str | None = Query(default="accepted"),
    search: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=60, ge=1, le=300),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    """Paginate tasks with SQL-side counting instead of loading the full table."""
    init_db()
    if dataset_id:
        ensure_safe_identifier(dataset_id, "dataset_id")

    where = " WHERE 1=1"
    params: list[Any] = []
    if dataset_id:
        where += " AND dataset_id = ?"
        params.append(dataset_id)
    if category:
        where += " AND category = ?"
        params.append(category)
    if difficulty:
        where += " AND difficulty = ?"
        params.append(difficulty)
    if validation_status and validation_status != "all":
        where += " AND validation_status = ?"
        params.append(validation_status)
    if search:
        where += " AND question LIKE ?"
        params.append(f"%{search.strip()}%")

    with get_conn() as conn:
        total = int(
            conn.execute(f"SELECT COUNT(*) AS c FROM tasks{where}", params).fetchone()["c"]
        )
        rows = conn.execute(
            f"SELECT dataset_id, image_filename, task_json FROM tasks{where} "
            "ORDER BY task_id LIMIT ? OFFSET ?",
            (*params, limit, offset),
        ).fetchall()

    items = []
    for row in rows:
        task = json.loads(row["task_json"])
        task["dataset_id"] = row["dataset_id"]
        task["image_url"] = (
            f"/static/datasets/generated/{row['dataset_id']}/images/{row['image_filename']}"
        )
        items.append(task)

    return {"total": total, "limit": limit, "offset": offset, "items": items}


@router.get("/scenes/{scene_id}")
def get_scene_detail(scene_id: str) -> dict[str, Any]:
    init_db()
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM scenes WHERE scene_id = ?", (scene_id,)
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail=f"Scene '{scene_id}' not found")
    scene = SceneRepresentation.model_validate_json(row["scene_json"])
    return {
        "dataset_id": row["dataset_id"],
        "image_url": f"/static/datasets/generated/{row['dataset_id']}/images/{row['image_filename']}",
        "scene": scene.model_dump(),
    }


@router.get("/evaluations")
def list_evaluations(include_mock: bool = True) -> list[dict[str, Any]]:
    init_db()
    sql = "SELECT summary_json FROM eval_runs"
    if not include_mock:
        sql += " WHERE is_mock = 0"
    sql += " ORDER BY created_at DESC"
    with get_conn() as conn:
        rows = conn.execute(sql).fetchall()
    return [EvalRunSummary.model_validate_json(r["summary_json"]).model_dump() for r in rows]


@router.post(
    "/evaluations/run",
    status_code=202,
    dependencies=[Depends(require_write_access), Depends(enforce_rate_limit)],
)
def trigger_evaluation(req: EvalRunRequest) -> dict[str, Any]:
    """Queue a blinded evaluation run and return a job handle for polling."""
    return enqueue_evaluation(req.model_dump())


@router.post(
    "/inspect/image",
    status_code=202,
    dependencies=[Depends(require_write_access), Depends(enforce_rate_limit)],
)
def inspect_uploaded_image(req: ImageInspectRequest) -> dict[str, Any]:
    """Queue the benchmark's eight safety checks on a user-uploaded photo (no ground truth).

    Returns a job handle; poll ``GET /api/jobs/{job_id}`` and read the report from ``result``.
    """
    return enqueue_inspection(req.image_base64, req.model_dump(exclude={"image_base64"}))


@router.post(
    "/validation/real/{inspection_id}/labels",
    dependencies=[Depends(require_write_access), Depends(enforce_rate_limit)],
)
def label_real_photo(inspection_id: str, req: RealLabelsRequest) -> dict[str, Any]:
    """Store a person's true answers for an inspected photo and score the model against them."""
    return save_labels(inspection_id, req.model_dump())


@router.get("/validation/real")
def get_real_validation() -> dict[str, Any]:
    """Per-category model accuracy on labeled real photos vs the same model on the synthetic benchmark."""
    return validation_summary()


@router.get("/validation/real/export")
def export_real_validation() -> list[dict[str, Any]]:
    return export_validation_set()


@router.get("/human/tasks")
def get_human_tasks(dataset_id: str = Query(pattern=_ID_PATTERN), n: int = Query(default=30, ge=5, le=200)) -> dict[str, Any]:
    """A blind, stratified sample of benchmark tasks for a person to answer (no reference answers)."""
    return {"dataset_id": dataset_id, "items": sample_tasks_for_humans(dataset_id, n=n)}


@router.post(
    "/human/runs",
    dependencies=[Depends(require_write_access), Depends(enforce_rate_limit)],
)
def submit_human_run(req: HumanRunRequest) -> dict[str, Any]:
    """Score a person's answers exactly like a model run and save it for the comparison pages."""
    summary = score_human_run(req.dataset_id, req.annotator, [a.model_dump() for a in req.answers])
    return summary.model_dump()


@router.get("/evaluations/{run_id}")
def get_evaluation_detail(run_id: str) -> dict[str, Any]:
    init_db()
    with get_conn() as conn:
        run = conn.execute(
            "SELECT * FROM eval_runs WHERE run_id = ?", (run_id,)
        ).fetchone()
        if not run:
            raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")
        pred_rows = conn.execute(
            "SELECT * FROM predictions WHERE run_id = ?", (run_id,)
        ).fetchall()
        task_rows = conn.execute(
            "SELECT task_id, task_json FROM tasks WHERE dataset_id = ?",
            (run["dataset_id"],),
        ).fetchall()

    task_map = {t["task_id"]: json.loads(t["task_json"]) for t in task_rows}
    predictions = []
    for row in pred_rows:
        prediction = TaskPredictionRecord.model_validate_json(
            row["prediction_json"]
        ).model_dump()
        task_info = task_map.get(row["task_id"], {})
        image_name = task_info.get("image_filename", f"{row['scene_id']}.png")
        prediction["image_url"] = (
            f"/static/datasets/generated/{run['dataset_id']}/images/{image_name}"
        )
        prediction["evidence_bboxes"] = task_info.get("evidence_bboxes", [])
        predictions.append(prediction)

    return {
        "summary": EvalRunSummary.model_validate_json(run["summary_json"]).model_dump(),
        "predictions": predictions,
    }


@router.get("/jobs")
def browse_jobs(
    limit: int = Query(default=20, ge=1, le=100),
    status: str | None = None,
) -> dict[str, Any]:
    """Return recent job activity for dashboards and reconnection after reload."""
    return {
        "items": list_jobs(limit=limit, status=status),
        "active": count_active_jobs(),
    }


@router.get("/jobs/{job_id}")
def job_status(job_id: str) -> dict[str, Any]:
    ensure_safe_identifier(job_id, "job_id")
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")
    return job


@router.get("/analytics/insights")
def get_insights(
    dataset_id: str | None = None,
    include_mock: bool = False,
) -> dict[str, Any]:
    if dataset_id:
        ensure_safe_identifier(dataset_id, "dataset_id")
    return generate_research_insights(dataset_id=dataset_id, include_mock=include_mock)


@router.get("/settings/status")
def get_settings_status() -> dict[str, Any]:
    settings = get_settings()
    return {
        "version": settings.app_version,
        "environment": settings.environment,
        "providers": {
            "gemini": {
                "configured": bool(settings.gemini_api_key),
                "default_model": settings.default_gemini_model,
                "env_var": "GEMINI_API_KEY",
            },
            "openai": {
                "configured": bool(settings.openai_api_key),
                "default_model": "gpt-4o-mini",
                "env_var": "OPENAI_API_KEY",
            },
            "anthropic": {
                "configured": bool(settings.anthropic_api_key),
                "default_model": "claude-opus-5-5",
                "env_var": "ANTHROPIC_API_KEY",
            },
            "mock_demo": {
                "configured": True,
                "default_model": "demo-baseline-v1",
                "note": "Deterministic demonstration mode; never mixed with live benchmark scores.",
            },
        },
        "security": {
            "write_protection_enabled": bool(settings.api_key),
            "rate_limit_per_minute": settings.rate_limit_per_minute,
        },
        "jobs": {"max_concurrent_jobs": settings.max_concurrent_jobs},
        "storage": {
            "data_dir": str(settings.data_dir),
            "experiments_dir": str(settings.experiments_dir),
            "db_path": str(settings.db_path),
        },
    }
