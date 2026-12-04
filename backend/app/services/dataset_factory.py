"""Dataset Factory: reproducible batch generation, diversity checking, validation, and export."""

from __future__ import annotations

import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from app.core.config import get_settings
from app.core.logging import get_logger
from app.database.db import get_conn, init_db
from app.question_engine.generator import generate_candidate_tasks
from app.renderers.scene_renderer import RenderResult, save_render_outputs
from app.scene_engine.generator import (
    dhash_hamming_distance,
    generate_counterfactual_triplet,
    generate_scene,
)
from app.schemas.scene import DifficultyLevel, EnvironmentType, SceneRepresentation
from app.schemas.task import BenchmarkTask, TaskQualityReport, ValidationStatus
from app.services.answer_balance import balance_answer_priors
from app.validators.independent_validator import build_quality_report, validate_task

logger = get_logger(__name__)


def build_dataset(
    dataset_id: str,
    name: str,
    scenes_per_difficulty: int = 10,
    counterfactual_groups: int = 5,
    base_seed: int = 2026,
    environment: EnvironmentType | None = None,
    min_dhash_distance: int = 6,
    balance_answers: bool = True,
    progress_callback: Callable[[float, str], None] | None = None,
) -> tuple[Path, TaskQualityReport]:
    """Generate a complete, validated, visually diverse benchmark dataset."""
    settings = get_settings()
    init_db()

    total_units = max(
        1,
        len([DifficultyLevel.EASY, DifficultyLevel.MEDIUM, DifficultyLevel.HARD])
        * scenes_per_difficulty
        + counterfactual_groups * 3,
    )
    completed_units = 0

    def report(message: str) -> None:
        if progress_callback is None:
            return
        fraction = 0.03 + 0.9 * min(1.0, completed_units / total_units)
        progress_callback(fraction, message)

    dataset_dir = settings.data_dir / "generated" / dataset_id
    images_dir = dataset_dir / "images"
    scenes_dir = dataset_dir / "scenes"
    images_dir.mkdir(parents=True, exist_ok=True)
    scenes_dir.mkdir(parents=True, exist_ok=True)

    seen_hashes: list[str] = []
    all_scenes: list[SceneRepresentation] = []
    all_tasks: list[BenchmarkTask] = []

    seed_cursor = base_seed
    difficulties = [DifficultyLevel.EASY, DifficultyLevel.MEDIUM, DifficultyLevel.HARD]

    # 1. Standard stratified scenes across EASY / MEDIUM / HARD
    for diff in difficulties:
        created = 0
        attempts = 0
        while created < scenes_per_difficulty and attempts < scenes_per_difficulty * 5:
            attempts += 1
            seed_cursor += 1
            scene_id = f"{dataset_id}_{diff.value}_{created + 1:03d}"
            render_res = generate_scene(
                scene_id=scene_id,
                seed=seed_cursor,
                difficulty=diff,
                environment=environment,
                render_marked=True,
            )
            vhash = render_res.scene.metadata.visual_hash or ""
            if vhash and any(dhash_hamming_distance(vhash, prev) < min_dhash_distance for prev in seen_hashes):
                continue

            if vhash:
                seen_hashes.append(vhash)
            _persist_rendered_scene(render_res, images_dir, scenes_dir)
            all_scenes.append(render_res.scene)

            candidates = generate_candidate_tasks(render_res.scene)
            for cand in candidates:
                all_tasks.append(validate_task(cand, render_res.scene))
            created += 1
            completed_units += 1
            report(
                f"Synthesized {diff.value} scene {created}/{scenes_per_difficulty} "
                f"({len(all_tasks)} candidate tasks)"
            )

    # 2. Controlled counterfactual triplets (base, ppe_flipped, occluded)
    for g_idx in range(counterfactual_groups):
        seed_cursor += 17
        group_id = f"{dataset_id}_cf_{g_idx + 1:03d}"
        diff = DifficultyLevel.MEDIUM if g_idx % 2 == 0 else DifficultyLevel.HARD
        triplet = generate_counterfactual_triplet(group_id=group_id, seed=seed_cursor, difficulty=diff)
        for render_res in triplet:
            _persist_rendered_scene(render_res, images_dir, scenes_dir)
            all_scenes.append(render_res.scene)
            candidates = generate_candidate_tasks(render_res.scene)
            for cand in candidates:
                all_tasks.append(validate_task(cand, render_res.scene))
            completed_units += 1
            report(f"Rendered counterfactual triplet {g_idx + 1}/{counterfactual_groups}")

    balance_audit: dict[str, Any] = {}
    if balance_answers:
        report("Balancing answer priors so the benchmark cannot be solved by guessing…")
        balance_audit = balance_answer_priors(all_tasks, seed=base_seed)

    accepted_tasks = [t for t in all_tasks if t.validation.status == ValidationStatus.ACCEPTED]
    quality_report = build_quality_report(
        dataset_id=dataset_id,
        total_scenes=len(all_scenes),
        validated_tasks=all_tasks,
    )
    quality_report.balance_downsampled = sum(f["dropped"] for f in balance_audit.values())
    quality_report.answer_balance = balance_audit

    # Write dataset artifacts
    report(f"Writing {len(accepted_tasks)} accepted tasks and validation audit…")
    tasks_jsonl_path = dataset_dir / "tasks.jsonl"
    with tasks_jsonl_path.open("w", encoding="utf-8") as f:
        for task in accepted_tasks:
            # Export clean validated task without internal solver hints
            clean_dump = task.model_dump(exclude={"metadata_hints"})
            f.write(json.dumps(clean_dump) + "\n")

    all_tasks_path = dataset_dir / "all_tasks_validation.jsonl"
    with all_tasks_path.open("w", encoding="utf-8") as f:
        for task in all_tasks:
            f.write(json.dumps(task.model_dump()) + "\n")

    quality_path = dataset_dir / "quality_report.json"
    quality_path.write_text(quality_report.model_dump_json(indent=2), encoding="utf-8")

    manifest: dict[str, Any] = {
        "dataset_id": dataset_id,
        "name": name,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "base_seed": base_seed,
        "scenes_per_difficulty": scenes_per_difficulty,
        "counterfactual_groups": counterfactual_groups,
        "answer_balancing": balance_answers,
        "total_scenes": len(all_scenes),
        "accepted_tasks": len(accepted_tasks),
        "rejected_tasks": quality_report.rejected_tasks,
        "acceptance_rate": quality_report.acceptance_rate,
        "paths": {
            "images_dir": str(images_dir),
            "scenes_dir": str(scenes_dir),
            "tasks_jsonl": str(tasks_jsonl_path),
            "quality_report": str(quality_path),
        },
    }
    manifest_path = settings.data_dir / "manifests" / f"{dataset_id}.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (dataset_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    # Persist into SQLite (replace existing dataset_id if regenerated)
    report("Indexing dataset for the benchmark API…")
    _save_to_sqlite(
        dataset_id=dataset_id,
        name=name,
        base_seed=base_seed,
        manifest_path=str(manifest_path),
        quality_report=quality_report,
        scenes=all_scenes,
        tasks=all_tasks,
    )

    logger.info(
        f"Dataset '{dataset_id}' built: {len(all_scenes)} scenes, "
        f"{quality_report.accepted_tasks}/{quality_report.total_generated_tasks} accepted tasks "
        f"({quality_report.acceptance_rate:.1%})."
    )
    return dataset_dir, quality_report


def _persist_rendered_scene(render_res: RenderResult, images_dir: Path, scenes_dir: Path) -> None:
    save_render_outputs(render_res, images_dir)
    scene_path = scenes_dir / f"{render_res.scene.metadata.scene_id}.json"
    scene_path.write_text(render_res.scene.model_dump_json(indent=2), encoding="utf-8")


def _save_to_sqlite(
    dataset_id: str,
    name: str,
    base_seed: int,
    manifest_path: str,
    quality_report: TaskQualityReport,
    scenes: list[SceneRepresentation],
    tasks: list[BenchmarkTask],
) -> None:
    now_iso = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        conn.execute("DELETE FROM tasks WHERE dataset_id = ?", (dataset_id,))
        conn.execute("DELETE FROM scenes WHERE dataset_id = ?", (dataset_id,))
        conn.execute("DELETE FROM datasets WHERE dataset_id = ?", (dataset_id,))

        conn.execute(
            """
            INSERT INTO datasets (
                dataset_id, name, base_seed, total_scenes, accepted_tasks,
                rejected_tasks, acceptance_rate, manifest_path, quality_report_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                dataset_id,
                name,
                base_seed,
                quality_report.total_scenes,
                quality_report.accepted_tasks,
                quality_report.rejected_tasks,
                quality_report.acceptance_rate,
                manifest_path,
                quality_report.model_dump_json(),
                now_iso,
            ),
        )
        conn.executemany(
            """
            INSERT INTO scenes (
                scene_id, dataset_id, seed, difficulty, environment, lighting,
                image_filename, visual_hash, object_count, counterfactual_group_id,
                counterfactual_variant, scene_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    s.metadata.scene_id,
                    dataset_id,
                    s.metadata.seed,
                    s.metadata.difficulty.value,
                    s.metadata.environment.value,
                    s.metadata.lighting.value,
                    s.metadata.image_filename,
                    s.metadata.visual_hash,
                    len(s.objects),
                    s.metadata.counterfactual_group_id,
                    s.metadata.counterfactual_variant,
                    s.model_dump_json(),
                )
                for s in scenes
            ],
        )
        conn.executemany(
            """
            INSERT INTO tasks (
                task_id, dataset_id, scene_id, image_filename, category, difficulty,
                question, answer_type, reference_answer_json, validation_status,
                is_counterfactual, task_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    t.task_id,
                    dataset_id,
                    t.scene_id,
                    t.image_filename,
                    t.category.value,
                    t.difficulty.value,
                    t.question,
                    t.answer_type.value,
                    json.dumps(t.reference_answer),
                    t.validation.status.value,
                    1 if t.is_counterfactual else 0,
                    t.model_dump_json(exclude={"metadata_hints"}),
                )
                for t in tasks
            ],
        )


def export_dataset_zip(dataset_id: str) -> Path:
    """Create a portable ZIP archive of a generated dataset."""
    settings = get_settings()
    dataset_dir = settings.data_dir / "generated" / dataset_id
    if not dataset_dir.exists():
        raise FileNotFoundError(f"Dataset directory not found: {dataset_dir}")

    zip_path = settings.data_dir / "manifests" / f"{dataset_id}.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in dataset_dir.rglob("*"):
            if file_path.is_file():
                zf.write(file_path, arcname=file_path.relative_to(dataset_dir))
    return zip_path
