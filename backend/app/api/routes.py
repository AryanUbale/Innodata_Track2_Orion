"""REST API endpoints powering the SITEGUARD AI Research Dashboard."""

from __future__ import annotations

import json
import uuid
from typing import Any
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.analytics.report_generator import generate_research_insights
from app.core.config import get_settings
from app.database.db import get_conn, init_db
from app.evaluators.runner import run_evaluation
from app.renderers.scene_renderer import save_render_outputs
from app.scene_engine.generator import generate_scene
from app.schemas.evaluation import EvalRunSummary, TaskPredictionRecord
from app.schemas.scene import DifficultyLevel, EnvironmentType, LightingCondition, SceneRepresentation
from app.schemas.task import TaskCategory, TaskQualityReport
from app.services.dataset_factory import build_dataset, export_dataset_zip

router = APIRouter(prefix="/api", tags=["siteguard"])


class DatasetBuildRequest(BaseModel):
    dataset_id: str = Field(default_factory=lambda: f"siteguard_{uuid.uuid4().hex[:6]}")
    name: str = "Warehouse Safety Benchmark"
    scenes_per_difficulty: int = Field(default=6, ge=1, le=50)
    counterfactual_groups: int = Field(default=3, ge=0, le=20)
    base_seed: int = 2026
    environment: EnvironmentType | None = None


class ScenePreviewRequest(BaseModel):
    seed: int = 42
    difficulty: DifficultyLevel = DifficultyLevel.MEDIUM
    environment: EnvironmentType = EnvironmentType.WAREHOUSE
    lighting: LightingCondition = LightingCondition.NORMAL


class EvalRunRequest(BaseModel):
    dataset_id: str
    provider: str = "gemini"
    model_name: str | None = None
    max_tasks: int | None = Field(default=24, ge=1, le=500)
    categories: list[TaskCategory] | None = None
    difficulties: list[DifficultyLevel] | None = None


@router.get("/health")
def health() -> dict[str, str]:
    init_db()
    return {"status": "ok", "service": "SITEGUARD AI"}


@router.get("/overview")
def get_overview() -> dict[str, Any]:
    init_db()
    with get_conn() as conn:
        datasets = conn.execute("SELECT * FROM datasets ORDER BY created_at DESC").fetchall()
        runs = conn.execute("SELECT * FROM eval_runs ORDER BY created_at DESC").fetchall()
        accepted_tasks = conn.execute(
            "SELECT category, difficulty FROM tasks WHERE validation_status = 'accepted'"
        ).fetchall()

    total_scenes = sum(d["total_scenes"] for d in datasets)
    real_runs = [r for r in runs if not r["is_mock"]]
    mock_runs = [r for r in runs if r["is_mock"]]

    cat_dist: dict[str, int] = {}
    diff_dist: dict[str, int] = {}
    for t in accepted_tasks:
        cat_dist[t["category"]] = cat_dist.get(t["category"], 0) + 1
        diff_dist[t["difficulty"]] = diff_dist.get(t["difficulty"], 0) + 1

    return {
        "total_datasets": len(datasets),
        "total_scenes": total_scenes,
        "total_valid_tasks": len(accepted_tasks),
        "evaluated_models_real": len({f"{r['provider']}/{r['model_name']}" for r in real_runs}),
        "completed_experiments_real": len(real_runs),
        "completed_experiments_mock": len(mock_runs),
        "category_distribution": cat_dist,
        "difficulty_distribution": diff_dist,
        "recent_experiments": [json.loads(r["summary_json"]) for r in runs[:8]],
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


@router.post("/scenes/preview")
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
            "quality_report": TaskQualityReport.model_validate_json(r["quality_report_json"]).model_dump(),
            "created_at": r["created_at"],
        }
        for r in rows
    ]


@router.post("/datasets/build")
def create_dataset(req: DatasetBuildRequest) -> dict[str, Any]:
    dataset_dir, quality = build_dataset(
        dataset_id=req.dataset_id,
        name=req.name,
        scenes_per_difficulty=req.scenes_per_difficulty,
        counterfactual_groups=req.counterfactual_groups,
        base_seed=req.base_seed,
        environment=req.environment,
    )
    return {
        "dataset_id": req.dataset_id,
        "dataset_dir": str(dataset_dir),
        "quality_report": quality.model_dump(),
    }


@router.get("/datasets/{dataset_id}/export")
def download_dataset_zip(dataset_id: str) -> FileResponse:
    try:
        zip_path = export_dataset_zip(dataset_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return FileResponse(path=zip_path, filename=f"{dataset_id}.zip", media_type="application/zip")


@router.get("/tasks")
def browse_tasks(
    dataset_id: str | None = None,
    category: str | None = None,
    difficulty: str | None = None,
    validation_status: str | None = Query(default="accepted"),
    limit: int = Query(default=60, ge=1, le=300),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    init_db()
    sql = "SELECT dataset_id, image_filename, task_json FROM tasks WHERE 1=1"
    params: list[Any] = []
    if dataset_id:
        sql += " AND dataset_id = ?"
        params.append(dataset_id)
    if category:
        sql += " AND category = ?"
        params.append(category)
    if difficulty:
        sql += " AND difficulty = ?"
        params.append(difficulty)
    if validation_status and validation_status != "all":
        sql += " AND validation_status = ?"
        params.append(validation_status)

    with get_conn() as conn:
        all_rows = conn.execute(sql, params).fetchall()

    total = len(all_rows)
    sliced = all_rows[offset : offset + limit]
    items = []
    for r in sliced:
        tdata = json.loads(r["task_json"])
        tdata["dataset_id"] = r["dataset_id"]
        tdata["image_url"] = f"/static/datasets/generated/{r['dataset_id']}/images/{r['image_filename']}"
        items.append(tdata)

    return {"total": total, "items": items}


@router.get("/scenes/{scene_id}")
def get_scene_detail(scene_id: str) -> dict[str, Any]:
    init_db()
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM scenes WHERE scene_id = ?", (scene_id,)).fetchone()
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


@router.post("/evaluations/run")
def trigger_evaluation(req: EvalRunRequest) -> dict[str, Any]:
    run_id = f"eval_{req.provider}_{uuid.uuid4().hex[:6]}"
    try:
        summary = run_evaluation(
            run_id=run_id,
            dataset_id=req.dataset_id,
            provider=req.provider,
            model_name=req.model_name,
            categories=req.categories,
            difficulties=req.difficulties,
            max_tasks=req.max_tasks,
        )
        return summary.model_dump()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/evaluations/{run_id}")
def get_evaluation_detail(run_id: str) -> dict[str, Any]:
    init_db()
    with get_conn() as conn:
        run = conn.execute("SELECT * FROM eval_runs WHERE run_id = ?", (run_id,)).fetchone()
        if not run:
            raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")
        pred_rows = conn.execute("SELECT * FROM predictions WHERE run_id = ?", (run_id,)).fetchall()
        task_rows = conn.execute("SELECT task_id, task_json FROM tasks WHERE dataset_id = ?", (run["dataset_id"],)).fetchall()

    task_map = {t["task_id"]: json.loads(t["task_json"]) for t in task_rows}
    predictions = []
    for pr in pred_rows:
        pdict = TaskPredictionRecord.model_validate_json(pr["prediction_json"]).model_dump()
        tinfo = task_map.get(pr["task_id"], {})
        img_name = tinfo.get("image_filename", f"{pr['scene_id']}.png")
        pdict["image_url"] = f"/static/datasets/generated/{run['dataset_id']}/images/{img_name}"
        pdict["evidence_bboxes"] = tinfo.get("evidence_bboxes", [])
        predictions.append(pdict)

    return {
        "summary": EvalRunSummary.model_validate_json(run["summary_json"]).model_dump(),
        "predictions": predictions,
    }


@router.get("/analytics/insights")
def get_insights(dataset_id: str | None = None, include_mock: bool = False) -> dict[str, Any]:
    return generate_research_insights(dataset_id=dataset_id, include_mock=include_mock)


@router.get("/settings/status")
def get_settings_status() -> dict[str, Any]:
    settings = get_settings()
    return {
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
                "default_model": "claude-sonnet-4-20250514",
                "env_var": "ANTHROPIC_API_KEY",
            },
            "mock_demo": {
                "configured": True,
                "default_model": "demo-baseline-v1",
                "note": "Deterministic demonstration mode; never mixed with live benchmark scores.",
            },
        },
        "storage": {
            "data_dir": str(settings.data_dir),
            "experiments_dir": str(settings.experiments_dir),
            "db_path": str(settings.db_path),
        },
    }
