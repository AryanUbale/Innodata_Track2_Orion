"""Lightweight, zero-external-C-dependency SQLite persistence using standard library sqlite3."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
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
"""


def init_db() -> None:
    """Create all SQLite tables and indexes if absent."""
    settings = get_settings()
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(settings.db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        conn.commit()


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    """Yield a row-factory enabled SQLite connection."""
    init_db()
    settings = get_settings()
    conn = sqlite3.connect(settings.db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()
