"""SQLite persistence layer with WAL journaling, indexes, and job tracking.

The application intentionally depends only on the Python standard library for
storage, so it can run on constrained hackathon/demo hosts without further
infrastructure. Connections are short-lived and configured for concurrent
readers plus a single writer, which is sufficient for the benchmark workload.
"""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.core.config import get_settings


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS datasets (
    dataset_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    base_seed INTEGER NOT NULL,
    total_scenes INTEGER NOT NULL DEFAULT 0,
    accepted_tasks INTEGER NOT NULL DEFAULT 0,
    rejected_tasks INTEGER NOT NULL DEFAULT 0,
    acceptance_rate REAL NOT NULL DEFAULT 0.0,
    manifest_path TEXT NOT NULL,
    quality_report_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS scenes (
    scene_id TEXT PRIMARY KEY,
    dataset_id TEXT NOT NULL,
    seed INTEGER NOT NULL,
    difficulty TEXT NOT NULL,
    environment TEXT NOT NULL,
    lighting TEXT NOT NULL,
    image_filename TEXT NOT NULL,
    visual_hash TEXT,
    object_count INTEGER NOT NULL DEFAULT 0,
    counterfactual_group_id TEXT,
    counterfactual_variant TEXT,
    scene_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_scenes_dataset ON scenes(dataset_id);
CREATE INDEX IF NOT EXISTS idx_scenes_counterfactual ON scenes(counterfactual_group_id);

CREATE TABLE IF NOT EXISTS tasks (
    task_id TEXT PRIMARY KEY,
    dataset_id TEXT NOT NULL,
    scene_id TEXT NOT NULL,
    image_filename TEXT NOT NULL,
    category TEXT NOT NULL,
    difficulty TEXT NOT NULL,
    question TEXT NOT NULL,
    answer_type TEXT NOT NULL,
    reference_answer_json TEXT NOT NULL,
    validation_status TEXT NOT NULL,
    is_counterfactual INTEGER NOT NULL DEFAULT 0,
    task_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tasks_dataset_status ON tasks(dataset_id, validation_status);
CREATE INDEX IF NOT EXISTS idx_tasks_filters ON tasks(dataset_id, category, difficulty, validation_status);
CREATE INDEX IF NOT EXISTS idx_tasks_counterfactual ON tasks(is_counterfactual);

CREATE TABLE IF NOT EXISTS eval_runs (
    run_id TEXT PRIMARY KEY,
    dataset_id TEXT NOT NULL,
    provider TEXT NOT NULL,
    model_name TEXT NOT NULL,
    is_mock INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    total_tasks INTEGER NOT NULL DEFAULT 0,
    evaluated_tasks INTEGER NOT NULL DEFAULT 0,
    overall_accuracy REAL,
    avg_latency_ms REAL,
    total_cost_usd REAL,
    summary_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_eval_runs_dataset ON eval_runs(dataset_id);
CREATE INDEX IF NOT EXISTS idx_eval_runs_recent ON eval_runs(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_eval_runs_mock ON eval_runs(is_mock, created_at DESC);

CREATE TABLE IF NOT EXISTS predictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    task_id TEXT NOT NULL,
    scene_id TEXT NOT NULL,
    category TEXT NOT NULL,
    difficulty TEXT NOT NULL,
    is_correct INTEGER NOT NULL,
    score REAL NOT NULL,
    error_category TEXT NOT NULL,
    latency_ms REAL NOT NULL,
    prediction_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_predictions_run ON predictions(run_id);
CREATE INDEX IF NOT EXISTS idx_predictions_run_category ON predictions(run_id, category);

CREATE TABLE IF NOT EXISTS jobs (
    job_id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    status TEXT NOT NULL,
    progress REAL NOT NULL DEFAULT 0.0,
    message TEXT,
    dataset_id TEXT,
    run_id TEXT,
    params_json TEXT,
    result_json TEXT,
    error TEXT,
    created_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_jobs_created ON jobs(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);

-- Real-photo validation: a person's true answers for an Image Inspector result.
CREATE TABLE IF NOT EXISTS real_labels (
    inspection_id TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    model_name TEXT NOT NULL,
    image_url TEXT,
    labels_json TEXT NOT NULL,
    report_json TEXT NOT NULL,
    score_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


_initialized: dict[str, bool] = {}
_init_lock = threading.Lock()


def _configure(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA busy_timeout = 8000")
    conn.execute("PRAGMA foreign_keys = ON")


def init_db() -> None:
    """Create all SQLite tables/indexes once per database file.

    WAL mode allows concurrent readers while a background job writes results.
    The in-process cache avoids re-running the schema script on every request.
    """
    settings = get_settings()
    db_file = Path(settings.db_path)
    key = str(db_file.resolve())
    if _initialized.get(key):
        return

    with _init_lock:
        if _initialized.get(key):
            return
        db_file.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(db_file, timeout=15) as conn:
            _configure(conn)
            conn.execute("PRAGMA journal_mode = WAL")
            conn.executescript(SCHEMA_SQL)
            conn.commit()
        _initialized[key] = True


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    """Yield a row-factory enabled SQLite connection with sane pragmas."""
    init_db()
    settings = get_settings()
    conn = sqlite3.connect(settings.db_path, timeout=15)
    conn.row_factory = sqlite3.Row
    _configure(conn)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
