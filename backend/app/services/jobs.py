"""Durable background job orchestration for expensive generation/evaluation work.

Dataset synthesis and blinded model evaluation can take minutes. Running them
inside a request handler blocks workers, breaks reverse-proxy timeouts, and
gives the UI no progress signal. Jobs are therefore executed on a small thread
pool and their state is persisted in SQLite, so any API worker can report
progress and the dashboard can reconnect after a refresh.
"""

from __future__ import annotations

import atexit
import json
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Callable

from app.core.config import get_settings
from app.core.logging import get_logger
from app.database.db import get_conn, init_db

logger = get_logger(__name__)

ProgressCallback = Callable[[float, str], None]

TERMINAL_STATUSES = {"completed", "failed"}
_ACTIVE_STATUSES = ("queued", "running")

_executor: ThreadPoolExecutor | None = None
_executor_lock = threading.Lock()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _get_executor() -> ThreadPoolExecutor:
    global _executor
    if _executor is None:
        with _executor_lock:
            if _executor is None:
                _executor = ThreadPoolExecutor(
                    max_workers=get_settings().max_concurrent_jobs,
                    thread_name_prefix="siteguard-job",
                )
                atexit.register(lambda: _executor and _executor.shutdown(wait=False))
    return _executor


def _json_default(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump()
    if hasattr(value, "value"):
        return value.value
    return str(value)


def _row_to_job(row: Any) -> dict[str, Any]:
    def _load(raw: str | None) -> Any:
        if not raw:
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return None

    return {
        "job_id": row["job_id"],
        "kind": row["kind"],
        "status": row["status"],
        "progress": round(float(row["progress"] or 0.0), 4),
        "message": row["message"],
        "dataset_id": row["dataset_id"],
        "run_id": row["run_id"],
        "params": _load(row["params_json"]),
        "result": _load(row["result_json"]),
        "error": row["error"],
        "created_at": row["created_at"],
        "started_at": row["started_at"],
        "finished_at": row["finished_at"],
    }


def _update_job(job_id: str, **fields: Any) -> None:
    allowed = {
        "status",
        "progress",
        "message",
        "result_json",
        "error",
        "started_at",
        "finished_at",
    }
    updates = {k: v for k, v in fields.items() if k in allowed}
    if not updates:
        return
    assignments = ", ".join(f"{name} = ?" for name in updates)
    with get_conn() as conn:
        conn.execute(
            f"UPDATE jobs SET {assignments} WHERE job_id = ?",
            (*updates.values(), job_id),
        )


def create_job(
    kind: str,
    *,
    dataset_id: str | None = None,
    run_id: str | None = None,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Persist a queued job and return its public representation."""
    init_db()
    job_id = f"job_{uuid.uuid4().hex[:12]}"
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO jobs (
                job_id, kind, status, progress, message, dataset_id, run_id,
                params_json, created_at
            ) VALUES (?, ?, 'queued', 0.0, ?, ?, ?, ?, ?)
            """,
            (
                job_id,
                kind,
                "Queued",
                dataset_id,
                run_id,
                json.dumps(params or {}, default=_json_default),
                _now(),
            ),
        )
    job = get_job(job_id)
    assert job is not None
    return job


def get_job(job_id: str) -> dict[str, Any] | None:
    init_db()
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
    return _row_to_job(row) if row else None


def list_jobs(limit: int = 20, status: str | None = None) -> list[dict[str, Any]]:
    init_db()
    sql = "SELECT * FROM jobs WHERE 1=1"
    params: list[Any] = []
    if status:
        sql += " AND status = ?"
        params.append(status)
    sql += " ORDER BY created_at DESC LIMIT ?"
    params.append(max(1, min(limit, 100)))
    with get_conn() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_row_to_job(row) for row in rows]


def count_active_jobs() -> int:
    init_db()
    with get_conn() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS c FROM jobs WHERE status IN ('queued', 'running')"
        ).fetchone()
    return int(row["c"]) if row else 0


def recover_interrupted_jobs() -> int:
    """Mark jobs left running by a previous process as failed.

    Background threads do not survive a restart, so leaving them ``running``
    would make the dashboard poll forever.
    """
    init_db()
    with get_conn() as conn:
        cursor = conn.execute(
            """
            UPDATE jobs
               SET status = 'failed',
                   error = 'Interrupted by server restart; please retry.',
                   finished_at = ?
             WHERE status IN ('queued', 'running')
            """,
            (_now(),),
        )
        return cursor.rowcount


def _run(job_id: str, work: Callable[[ProgressCallback], dict[str, Any]]) -> None:
    def progress(fraction: float, message: str) -> None:
        bounded = max(0.0, min(float(fraction), 0.99))
        _update_job(job_id, progress=bounded, message=message)

    try:
        _update_job(job_id, status="running", started_at=_now(), message="Starting…")
        result = work(progress)
        _update_job(
            job_id,
            status="completed",
            progress=1.0,
            message="Completed",
            result_json=json.dumps(result, default=_json_default),
            finished_at=_now(),
        )
    except Exception as exc:  # noqa: BLE001 - job boundary must capture everything
        logger.exception("Job %s failed", job_id)
        _update_job(
            job_id,
            status="failed",
            message="Failed",
            error=str(exc) or exc.__class__.__name__,
            finished_at=_now(),
        )


def submit_job(
    job: dict[str, Any],
    work: Callable[[ProgressCallback], dict[str, Any]],
) -> dict[str, Any]:
    """Submit already-created job work to the executor."""
    _get_executor().submit(_run, job["job_id"], work)
    return job


def enqueue_dataset_build(payload: dict[str, Any]) -> dict[str, Any]:
    """Queue a validated benchmark dataset build."""
    from app.services.dataset_factory import build_dataset

    dataset_id = str(payload["dataset_id"])
    job = create_job("dataset_build", dataset_id=dataset_id, params=payload)

    def work(progress: ProgressCallback) -> dict[str, Any]:
        progress(0.02, "Synthesizing deterministic 2.5D scenes…")
        dataset_dir, quality = build_dataset(
            dataset_id=dataset_id,
            name=str(payload.get("name") or f"SiteGuard {dataset_id}"),
            scenes_per_difficulty=int(payload.get("scenes_per_difficulty", 6)),
            counterfactual_groups=int(payload.get("counterfactual_groups", 3)),
            base_seed=int(payload.get("base_seed", 2026)),
            environment=payload.get("environment"),
            balance_answers=bool(payload.get("balance_answers", True)),
            progress_callback=progress,
        )
        return {
            "dataset_id": dataset_id,
            "dataset_dir": str(dataset_dir),
            "quality_report": quality.model_dump(),
        }

    return submit_job(job, work)


def enqueue_evaluation(payload: dict[str, Any]) -> dict[str, Any]:
    """Queue a blinded model evaluation run."""
    from app.evaluators.runner import run_evaluation

    provider = str(payload.get("provider", "gemini"))
    blind = bool(payload.get("blind", False))
    perturbation = payload.get("perturbation") or None
    suffix = "_blind" if blind else (f"_{perturbation}" if perturbation else "")
    run_id = f"eval_{provider}{suffix}_{uuid.uuid4().hex[:6]}"
    job = create_job(
        "evaluation",
        dataset_id=str(payload["dataset_id"]),
        run_id=run_id,
        params=payload,
    )

    def work(progress: ProgressCallback) -> dict[str, Any]:
        progress(0.02, "Loading verified tasks and provider adapter…")
        summary = run_evaluation(
            run_id=run_id,
            dataset_id=str(payload["dataset_id"]),
            provider=provider,
            model_name=payload.get("model_name"),
            categories=payload.get("categories"),
            difficulties=payload.get("difficulties"),
            max_tasks=payload.get("max_tasks"),
            progress_callback=progress,
            blind=blind,
            perturbation=perturbation,
        )
        return {"run_id": run_id, "summary": summary.model_dump()}

    return submit_job(job, work)


def enqueue_inspection(image_base64: str, options: dict[str, Any]) -> dict[str, Any]:
    """Queue an Image Inspector run.

    Real inspections (especially with the CCTV and occlusion tests) can outlast a
    hosting proxy's request timeout, so they run as jobs the browser polls. The image
    is checked up front so a bad upload still fails fast with a clear 400, and it is
    passed to the worker directly instead of being stored in the job's params.
    """
    from app.services.image_inspector import _decode_image, inspect_image

    _decode_image(image_base64)  # raises ValueError -> HTTP 400 for unreadable uploads
    job = create_job("inspection", params=options)

    def work(progress: ProgressCallback) -> dict[str, Any]:
        extras = [name for key, name in (("robustness_test", "CCTV"), ("occlusion_test", "occlusion")) if options.get(key)]
        progress(0.05, "Asking the model to inspect the photo" + (f" (+ {', '.join(extras)} test)" if extras else "") + "…")
        return inspect_image(
            image_base64,
            provider=str(options.get("provider", "gemini")),
            model_name=options.get("model_name"),
            robustness_test=bool(options.get("robustness_test")),
            occlusion_test=bool(options.get("occlusion_test")),
        )

    return submit_job(job, work)
