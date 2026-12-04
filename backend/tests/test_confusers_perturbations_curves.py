"""Tests for visual confusers, camera-realism perturbations and difficulty curves."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.evaluators.runner import compute_difficulty_curves, run_evaluation
from app.renderers.perturbations import PERTURBATIONS, apply_perturbation, perturbed_image_path
from app.scene_engine.generator import _build_draft_scene, generate_counterfactual_triplet
from app.schemas.evaluation import TaskPredictionRecord
from app.schemas.scene import DifficultyLevel, ObjectClass
from app.schemas.task import TaskCategory
from app.services.dataset_factory import build_dataset


def _workers(objs):
    return [o for o in objs if o.object_class == ObjectClass.WORKER]


def test_confusers_only_on_workers_missing_that_ppe() -> None:
    seen_cap = seen_shirt = 0
    for seed in range(40):
        _, _, objs = _build_draft_scene(f"s{seed}", seed, DifficultyLevel.HARD)
        for w in _workers(objs):
            if w.attributes.get("headwear") == "cap":
                seen_cap += 1
                assert w.attributes["helmet"] is False  # a cap never hides a real helmet answer
            if w.attributes.get("hivis_lookalike_shirt"):
                seen_shirt += 1
                assert w.attributes["vest"] is False
    assert seen_cap > 0 and seen_shirt > 0


def test_easy_scenes_have_no_confusers() -> None:
    for seed in range(20):
        _, _, objs = _build_draft_scene(f"e{seed}", seed, DifficultyLevel.EASY)
        assert not any(w.attributes.get("headwear") or w.attributes.get("hivis_lookalike_shirt") for w in _workers(objs))
        assert not any(o.object_id.startswith(("box_stack_occ_", "box_stack_ext_")) for o in objs)


def test_confusers_do_not_change_base_layout() -> None:
    """Confusers use their own RNG: base objects keep identical positions."""
    import app.scene_engine.generator as gen

    _, _, with_conf = _build_draft_scene("x", 123, DifficultyLevel.HARD)
    original = gen._add_visual_confusers
    try:
        gen._add_visual_confusers = lambda *a, **k: None
        _, _, without = _build_draft_scene("x", 123, DifficultyLevel.HARD)
    finally:
        gen._add_visual_confusers = original
    base_pos = {o.object_id: (o.position.x, o.position.y) for o in without}
    for o in with_conf:
        if o.object_id in base_pos:
            assert (o.position.x, o.position.y) == base_pos[o.object_id]


def test_counterfactual_subject_is_confuser_free() -> None:
    for seed in range(10):
        base, flipped, occluded = generate_counterfactual_triplet(f"cf{seed}", seed=seed, difficulty=DifficultyLevel.HARD)
        w = base.scene.get_object("worker_01")
        assert not w.attributes.get("headwear") and not w.attributes.get("hivis_lookalike_shirt")
        assert occluded.scene.get_object("worker_01").region_visibility.whole < w.region_visibility.whole


@pytest.mark.parametrize("kind", sorted(PERTURBATIONS))
def test_perturbations_are_deterministic_and_change_pixels(kind: str) -> None:
    rng = np.random.default_rng(0)
    img = Image.fromarray(rng.integers(0, 255, size=(72, 128, 3), dtype=np.uint8))
    a = np.asarray(apply_perturbation(img, kind, key="k"))
    b = np.asarray(apply_perturbation(img, kind, key="k"))
    assert a.shape == (72, 128, 3)
    assert np.array_equal(a, b)
    assert not np.array_equal(a, np.asarray(img))


def test_unknown_perturbation_rejected() -> None:
    with pytest.raises(ValueError):
        apply_perturbation(Image.new("RGB", (8, 8)), "fog")


def test_marked_images_keep_crisp_badges(tmp_path: Path) -> None:
    clean = Image.new("RGB", (200, 120), (120, 120, 120))
    marked = clean.copy()
    marked.paste((10, 20, 30), (90, 50, 110, 70))  # a "badge"
    clean.save(tmp_path / "s.png")
    marked.save(tmp_path / "s_marked.png")
    out = Image.open(perturbed_image_path(tmp_path / "s_marked.png", "blur", tmp_path / "pert"))
    assert out.getpixel((100, 60)) == (10, 20, 30)  # badge untouched
    assert out.getpixel((10, 10)) != (10, 20, 30)


def _pred(score: float, vis: float, objs: int, conf: list[str], cat=TaskCategory.ATTRIBUTE_RECOGNITION) -> TaskPredictionRecord:
    return TaskPredictionRecord(
        run_id="r", task_id="t", scene_id="s", category=cat, difficulty=DifficultyLevel.HARD,
        question="q", reference_answer="Yes", raw_response="", score=score, is_correct=bool(score),
        min_evidence_visibility=vis, object_count_in_scene=objs, visual_confusers=conf,
    )


def test_difficulty_curves_bin_correctly() -> None:
    preds = [
        _pred(1.0, 0.99, 10, []),
        _pred(0.0, 0.99, 10, ["cap"]),
        _pred(0.0, 0.3, 25, ["cap"]),
        _pred(1.0, 0.5, 18, [], cat=TaskCategory.OBJECT_COUNTING),
    ]
    c = compute_difficulty_curves(preds)
    vis = {b["bin"]: b for b in c["evidence_visibility"]}
    assert vis[">=95%"] == {"bin": ">=95%", "n": 2, "accuracy": 0.5}
    assert vis["<40%"]["accuracy"] == 0.0
    lk = {b["bin"]: b for b in c["ppe_lookalikes"]}
    assert lk["look-alike PPE present"] == {"bin": "look-alike PPE present", "n": 2, "accuracy": 0.0}
    assert lk["no look-alike"]["n"] == 1  # counting task excluded from the PPE comparison


def test_perturbed_run_end_to_end(tmp_path: Path, monkeypatch) -> None:
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "db_path", tmp_path / "test.db")
    monkeypatch.setattr(settings, "data_dir", tmp_path / "datasets")
    monkeypatch.setattr(settings, "experiments_dir", tmp_path / "experiments")
    settings.ensure_directories()
    build_dataset(dataset_id="p", name="p", scenes_per_difficulty=2, counterfactual_groups=0, base_seed=5)

    s = run_evaluation(run_id="pr", dataset_id="p", provider="mock_demo", max_tasks=8, perturbation="cctv")
    assert s.config.perturbation == "cctv" and s.evaluated_tasks == 8
    assert set(s.difficulty_curves) == {"evidence_visibility", "objects_in_scene", "ppe_lookalikes"}
    assert any((tmp_path / "datasets/generated/p/perturbed/cctv").iterdir())
    with pytest.raises(ValueError):
        run_evaluation(run_id="bad", dataset_id="p", provider="mock_demo", max_tasks=2, blind=True, perturbation="blur")
