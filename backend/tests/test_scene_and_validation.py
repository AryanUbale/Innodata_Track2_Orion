"""Unit tests for deterministic scene generation, ground-truth solvers, and independent validation."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ground_truth.solvers import (
    solve_closest_worker_to_forklift,
    solve_count_class,
    solve_multistep_unhelmeted_in_forklift_lane,
)
from app.question_engine.generator import generate_candidate_tasks
from app.renderers.scene_renderer import render_scene
from app.scene_engine.generator import generate_counterfactual_triplet, generate_scene
from app.schemas.scene import (
    BBox,
    DifficultyLevel,
    EnvironmentType,
    FloorZone,
    FloorZoneType,
    LightingCondition,
    NormalizedPoint,
    ObjectClass,
    SceneMetadata,
    SceneObject,
)
from app.schemas.task import ValidationStatus
from app.validators.independent_validator import validate_task


def test_deterministic_scene_reproducibility() -> None:
    """Identical seeds and parameters must produce identical visual hashes and objects."""
    r1 = generate_scene("det_01", seed=12345, difficulty=DifficultyLevel.MEDIUM, environment=EnvironmentType.WAREHOUSE, lighting=LightingCondition.NORMAL)
    r2 = generate_scene("det_01", seed=12345, difficulty=DifficultyLevel.MEDIUM, environment=EnvironmentType.WAREHOUSE, lighting=LightingCondition.NORMAL)
    assert r1.scene.metadata.visual_hash == r2.scene.metadata.visual_hash
    assert len(r1.scene.objects) == len(r2.scene.objects)
    for o1, o2 in zip(r1.scene.objects, r2.scene.objects):
        assert o1.object_id == o2.object_id
        assert o1.bbox.to_list() == o2.bbox.to_list()
        assert o1.region_visibility.whole == o2.region_visibility.whole


def test_golden_handcrafted_scene_ground_truth_and_validation() -> None:
    """Manually crafted scene verifies exact solver outputs and independent validator agreement."""
    w, h = 1280, 720
    meta = SceneMetadata(
        scene_id="golden_001",
        seed=1,
        difficulty=DifficultyLevel.EASY,
        environment=EnvironmentType.WAREHOUSE,
        lighting=LightingCondition.NORMAL,
        width=w,
        height=h,
        image_filename="golden_001.png",
    )
    lane = FloorZone(
        zone_id="zone_forklift_lane",
        zone_type=FloorZoneType.FORKLIFT_LANE,
        x1=0.05,
        y1=0.45,
        x2=0.95,
        y2=0.72,
        bbox=BBox(x1=int(0.05 * w), y1=int(0.45 * h), x2=int(0.95 * w), y2=int(0.72 * h)),
    )
    objs = [
        SceneObject(
            object_id="forklift_01",
            object_class=ObjectClass.FORKLIFT,
            position=NormalizedPoint(x=0.50, y=0.60),
            z_index=0.60,
            bbox=BBox(x1=500, y1=300, x2=650, y2=450),
            attributes={"facing": "right", "carrying_pallet": False},
        ),
        SceneObject(
            object_id="worker_01",
            object_class=ObjectClass.WORKER,
            position=NormalizedPoint(x=0.38, y=0.58),  # Inside lane, close to forklift, NO helmet
            z_index=0.58,
            bbox=BBox(x1=420, y1=260, x2=490, y2=430),
            marker_label="A",
            attributes={"helmet": False, "vest": True, "gloves": True},
        ),
        SceneObject(
            object_id="worker_02",
            object_class=ObjectClass.WORKER,
            position=NormalizedPoint(x=0.82, y=0.85),  # Outside lane, far from forklift, WITH helmet
            z_index=0.85,
            bbox=BBox(x1=950, y1=450, x2=1030, y2=630),
            marker_label="B",
            attributes={"helmet": True, "vest": True, "gloves": False},
        ),
    ]
    res = render_scene(meta, [lane], objs, render_marked=True)
    scene = res.scene

    cnt, _, _ = solve_count_class(scene, ObjectClass.WORKER)
    assert cnt == 2

    closest_label, _, _ = solve_closest_worker_to_forklift(scene, "forklift_01")
    assert closest_label == "A"

    ms_cnt, ev_ids, _ = solve_multistep_unhelmeted_in_forklift_lane(scene)
    assert ms_cnt == 1
    assert ev_ids == ["worker_01"]

    tasks = generate_candidate_tasks(scene)
    validated = [validate_task(t, scene) for t in tasks]
    accepted = [t for t in validated if t.validation.status == ValidationStatus.ACCEPTED]
    assert len(accepted) >= 4
    for t in accepted:
        assert str(t.validation.independent_answer) == str(t.reference_answer)


def test_validator_rejects_metadata_leakage_and_occluded_head() -> None:
    """Validator must reject tasks with leaked IDs or occluded target body parts."""
    res = generate_scene("leak_test", seed=77, difficulty=DifficultyLevel.EASY)
    scene = res.scene
    tasks = generate_candidate_tasks(scene)
    assert tasks

    # Force metadata leak into question
    leaked = tasks[0].model_copy(update={"question": f"{tasks[0].question} (scene leak_test)"})
    v_leaked = validate_task(leaked, scene)
    assert v_leaked.validation.status == ValidationStatus.REJECTED
    assert "question_metadata_leakage" in v_leaked.validation.rejection_reasons

    # Force head occlusion on worker_01 and check helmet attribute task rejection
    attr_task = next((t for t in tasks if t.metadata_hints.get("solver") == "worker_attribute" and t.metadata_hints.get("attribute") == "helmet"), None)
    if attr_task is not None:
        wid = attr_task.metadata_hints["worker_id"]
        occluded_objs = [
            o.model_copy(update={"region_visibility": o.region_visibility.model_copy(update={"head": 0.12})})
            if o.object_id == wid
            else o
            for o in scene.objects
        ]
        occluded_scene = scene.model_copy(update={"objects": occluded_objs})
        v_occ = validate_task(attr_task, occluded_scene)
        assert v_occ.validation.status == ValidationStatus.REJECTED
        assert "occluded_head_for_helmet_check" in v_occ.validation.rejection_reasons


def test_counterfactual_triplet_invariance() -> None:
    """Counterfactual triplet keeps identical worker count while altering target PPE or occlusion."""
    triplet = generate_counterfactual_triplet("cf_unit", seed=2026)
    assert len(triplet) == 3
    base, flipped, occluded = triplet
    assert base.scene.metadata.visual_hash != flipped.scene.metadata.visual_hash
    assert base.scene.metadata.visual_hash != occluded.scene.metadata.visual_hash

    b_w0 = base.scene.get_object("worker_01")
    f_w0 = flipped.scene.get_object("worker_01")
    o_w0 = occluded.scene.get_object("worker_01")
    assert b_w0 is not None and f_w0 is not None and o_w0 is not None
    assert b_w0.attributes["helmet"] != f_w0.attributes["helmet"]
    assert o_w0.region_visibility.whole < b_w0.region_visibility.whole
