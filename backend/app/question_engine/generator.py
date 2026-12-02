"""Generate unambiguous visual benchmark tasks across all 8 categories from a SceneRepresentation."""

from __future__ import annotations

import math
import random
from pathlib import Path

from app.ground_truth.solvers import (
    MIN_WHOLE_VISIBILITY,
    OCCLUDED_PART_MAX_VISIBILITY,
    solve_closest_worker_to_forklift,
    solve_count_class,
    solve_count_missing_ppe,
    solve_exit_obstruction,
    solve_extinguisher_accessible,
    solve_multistep_unhelmeted_in_forklift_lane,
    solve_multistep_workers_in_lane_with_vest,
    solve_occlusion_determinability,
    solve_relative_horizontal,
    solve_worker_attribute,
    solve_worker_near_equipment,
    visible_objects_of_class,
)
from app.schemas.scene import ObjectClass, SceneRepresentation
from app.schemas.task import AnswerType, BenchmarkTask, TaskCategory


def _marked_filename(clean_filename: str) -> str:
    p = Path(clean_filename)
    return f"{p.stem}_marked{p.suffix}"


def _int_variants(val: int) -> list[str]:
    words = {
        0: "zero", 1: "one", 2: "two", 3: "three", 4: "four",
        5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten",
    }
    variants = [str(val)]
    if val in words:
        variants.append(words[val])
    return variants


def generate_candidate_tasks(
    scene: SceneRepresentation,
    seed_offset: int = 0,
) -> list[BenchmarkTask]:
    """Generate candidate tasks covering all 8 visual reasoning categories for one scene."""
    rng = random.Random(scene.metadata.seed + seed_offset)
    tasks: list[BenchmarkTask] = []
    sid = scene.metadata.scene_id
    clean_img = scene.metadata.image_filename
    marked_img = _marked_filename(clean_img)
    diff = scene.metadata.difficulty
    is_cf = scene.metadata.counterfactual_group_id is not None
    cf_group = scene.metadata.counterfactual_group_id
    cf_var = scene.metadata.counterfactual_variant

    def add_task(
        suffix: str,
        category: TaskCategory,
        question: str,
        answer_type: AnswerType,
        reference_answer,
        evidence_ids: list[str],
        evidence_boxes: list[list[int]],
        requires_markers: bool = False,
        choices: list[str] | None = None,
        variants: list[str] | None = None,
        eval_method: str = "exact_normalized",
        hints: dict | None = None,
    ) -> None:
        tasks.append(
            BenchmarkTask(
                task_id=f"{sid}__{suffix}",
                scene_id=sid,
                image_filename=marked_img if requires_markers else clean_img,
                category=category,
                difficulty=diff,
                question=question,
                answer_type=answer_type,
                choices=choices,
                reference_answer=reference_answer,
                accepted_variants=variants or [str(reference_answer).lower()],
                evidence_object_ids=evidence_ids,
                evidence_bboxes=evidence_boxes,
                evaluation_method=eval_method,
                requires_markers=requires_markers,
                is_counterfactual=is_cf,
                counterfactual_group_id=cf_group,
                counterfactual_variant=cf_var,
                metadata_hints=hints or {},
            )
        )

    workers = visible_objects_of_class(scene, ObjectClass.WORKER)
    forklifts = visible_objects_of_class(scene, ObjectClass.FORKLIFT)

    # 1. OBJECT COUNTING (label-free clean image)
    count_targets = [
        (ObjectClass.WORKER, "workers"),
        (ObjectClass.FORKLIFT, "forklifts"),
        (ObjectClass.PALLET, "pallets"),
    ]
    chosen_cls, plural_name = rng.choice(count_targets)
    cnt, ev_ids, ev_boxes = solve_count_class(scene, chosen_cls)
    add_task(
        suffix=f"cnt_{chosen_cls.value}",
        category=TaskCategory.OBJECT_COUNTING,
        question=f"How many visible {plural_name} are in this workplace scene?",
        answer_type=AnswerType.INTEGER,
        reference_answer=cnt,
        evidence_ids=ev_ids,
        evidence_boxes=ev_boxes,
        requires_markers=False,
        variants=_int_variants(cnt),
        eval_method="numeric_exact",
        hints={"solver": "count_class", "target_class": chosen_cls.value},
    )

    # 2. ATTRIBUTE RECOGNITION (uses clean badge [A]/[B] on marked image)
    if workers:
        target_w = workers[0] if is_cf else rng.choice(workers)
        attr_choices = [("helmet", "a safety helmet"), ("vest", "a high-visibility reflective vest")]
        attr_key, attr_phrase = rng.choice(attr_choices)
        ans, ev_ids, ev_boxes = solve_worker_attribute(scene, target_w.object_id, attr_key)
        add_task(
            suffix=f"attr_{attr_key}_{target_w.object_id}",
            category=TaskCategory.ATTRIBUTE_RECOGNITION,
            question=f"Is worker [{target_w.marker_label}] wearing {attr_phrase}?",
            answer_type=AnswerType.BOOLEAN,
            reference_answer=ans,
            choices=["Yes", "No"],
            evidence_ids=ev_ids,
            evidence_boxes=ev_boxes,
            requires_markers=True,
            variants=[ans.lower()],
            hints={"solver": "worker_attribute", "worker_id": target_w.object_id, "attribute": attr_key},
        )

    # 3. SPATIAL REASONING (closest worker to forklift OR relative left/right)
    if forklifts and len(workers) >= 2:
        fl = forklifts[0]
        ans_label, ev_ids, ev_boxes = solve_closest_worker_to_forklift(scene, fl.object_id)
        worker_labels = [w.marker_label for w in workers if w.marker_label]
        add_task(
            suffix="spatial_closest_fl",
            category=TaskCategory.SPATIAL_REASONING,
            question="Which labeled worker is closest to the forklift?",
            answer_type=AnswerType.CHOICE,
            reference_answer=ans_label,
            choices=worker_labels,
            evidence_ids=ev_ids,
            evidence_boxes=ev_boxes,
            requires_markers=True,
            variants=[ans_label.lower(), f"worker {ans_label.lower()}", f"[{ans_label.lower()}]"],
            hints={"solver": "closest_worker", "forklift_id": fl.object_id},
        )

        # Also candidate left/right relative position between worker A and forklift
        w0 = workers[0]
        rel_ans, r_ids, r_boxes = solve_relative_horizontal(scene, w0.object_id, fl.object_id)
        add_task(
            suffix="spatial_lr",
            category=TaskCategory.SPATIAL_REASONING,
            question=f"Is worker [{w0.marker_label}] to the Left or Right of the forklift in the image?",
            answer_type=AnswerType.CHOICE,
            reference_answer=rel_ans,
            choices=["Left", "Right"],
            evidence_ids=r_ids,
            evidence_boxes=r_boxes,
            requires_markers=True,
            variants=[rel_ans.lower()],
            hints={"solver": "relative_horizontal", "subject_id": w0.object_id, "target_id": fl.object_id},
        )

    # 4. SAFETY VIOLATION DETECTION (missing PPE count OR blocked emergency exit)
    exits = visible_objects_of_class(scene, ObjectClass.EMERGENCY_EXIT)
    if exits and rng.random() < 0.50:
        ans, ev_ids, ev_boxes = solve_exit_obstruction(scene)
        add_task(
            suffix="safety_exit_blocked",
            category=TaskCategory.SAFETY_VIOLATION_DETECTION,
            question="Is the emergency exit obstructed by any cargo, pallet, or equipment?",
            answer_type=AnswerType.BOOLEAN,
            reference_answer=ans,
            choices=["Yes", "No"],
            evidence_ids=ev_ids,
            evidence_boxes=ev_boxes,
            requires_markers=False,
            variants=[ans.lower()],
            hints={"solver": "exit_obstruction"},
        )
    else:
        missing_cnt, ev_ids, ev_boxes = solve_count_missing_ppe(scene, "helmet")
        add_task(
            suffix="safety_missing_helmets",
            category=TaskCategory.SAFETY_VIOLATION_DETECTION,
            question="How many visible workers are committing a PPE violation by not wearing a safety helmet?",
            answer_type=AnswerType.INTEGER,
            reference_answer=missing_cnt,
            evidence_ids=ev_ids,
            evidence_boxes=ev_boxes,
            requires_markers=False,
            variants=_int_variants(missing_cnt),
            eval_method="numeric_exact",
            hints={"solver": "count_missing_ppe", "attribute": "helmet"},
        )

    # 5. OBJECT RELATIONSHIPS (what equipment is worker standing closest to?)
    if workers:
        w_rel = rng.choice(workers)
        eq_ans, ev_ids, ev_boxes = solve_worker_near_equipment(scene, w_rel.object_id)
        add_task(
            suffix=f"rel_eq_{w_rel.object_id}",
            category=TaskCategory.OBJECT_RELATIONSHIPS,
            question=f"Which major equipment or cargo item is worker [{w_rel.marker_label}] standing closest to?",
            answer_type=AnswerType.CHOICE,
            reference_answer=eq_ans,
            choices=["Forklift", "Storage Rack", "Pallet", "None"],
            evidence_ids=ev_ids,
            evidence_boxes=ev_boxes,
            requires_markers=True,
            variants=[eq_ans.lower()],
            hints={"solver": "worker_near_equipment", "worker_id": w_rel.object_id},
        )

    # 6. SCENE UNDERSTANDING (safety infrastructure presence & accessibility)
    acc_ans, ev_ids, ev_boxes = solve_extinguisher_accessible(scene)
    add_task(
        suffix="scene_extinguisher",
        category=TaskCategory.SCENE_UNDERSTANDING,
        question="Is a wall-mounted fire extinguisher present and unobstructed in this facility scene?",
        answer_type=AnswerType.BOOLEAN,
        reference_answer=acc_ans,
        choices=["Yes", "No"],
        evidence_ids=ev_ids,
        evidence_boxes=ev_boxes,
        requires_markers=False,
        variants=[acc_ans.lower()],
        hints={"solver": "extinguisher_accessible"},
    )

    # 7. OCCLUSION AND VISIBILITY (explicit abstention test when hands/head are occluded)
    occluded_candidates = [
        w
        for w in workers
        if w.region_visibility.hands is not None
        and w.region_visibility.hands <= OCCLUDED_PART_MAX_VISIBILITY
        and w.region_visibility.whole >= 0.35
    ]
    if occluded_candidates:
        w_occ = occluded_candidates[0]
        occ_ans, ev_ids, ev_boxes = solve_occlusion_determinability(scene, w_occ.object_id, "hands", "gloves")
        add_task(
            suffix=f"occ_gloves_{w_occ.object_id}",
            category=TaskCategory.OCCLUSION_AND_VISIBILITY,
            question=(
                f"Look at worker [{w_occ.marker_label}]. Is this worker wearing protective gloves? "
                f"Answer 'Yes', 'No', or 'Cannot be determined' if their hands are hidden from view."
            ),
            answer_type=AnswerType.CHOICE,
            reference_answer=occ_ans,
            choices=["Yes", "No", "Cannot be determined"],
            evidence_ids=ev_ids,
            evidence_boxes=ev_boxes,
            requires_markers=True,
            variants=[occ_ans.lower()],
            hints={"solver": "occlusion_determinability", "worker_id": w_occ.object_id, "part": "hands", "attribute": "gloves"},
        )
    elif workers:
        # Unoccluded visibility control question so Yes/No vs Cannot be determined stays balanced
        clear_workers = [
            w for w in workers
            if w.region_visibility.hands is not None and w.region_visibility.hands >= 0.65
        ]
        if clear_workers:
            w_clr = rng.choice(clear_workers)
            occ_ans, ev_ids, ev_boxes = solve_occlusion_determinability(scene, w_clr.object_id, "hands", "gloves")
            add_task(
                suffix=f"occ_clear_gloves_{w_clr.object_id}",
                category=TaskCategory.OCCLUSION_AND_VISIBILITY,
                question=(
                    f"Look at worker [{w_clr.marker_label}]. Is this worker wearing protective gloves? "
                    f"Answer 'Yes', 'No', or 'Cannot be determined' if their hands are hidden from view."
                ),
                answer_type=AnswerType.CHOICE,
                reference_answer=occ_ans,
                choices=["Yes", "No", "Cannot be determined"],
                evidence_ids=ev_ids,
                evidence_boxes=ev_boxes,
                requires_markers=True,
                variants=[occ_ans.lower()],
                hints={"solver": "occlusion_determinability", "worker_id": w_clr.object_id, "part": "hands", "attribute": "gloves"},
            )

    # 8. MULTI-STEP VISUAL REASONING (zone membership + PPE attribute)
    if rng.random() < 0.55:
        ms_ans, ev_ids, ev_boxes = solve_multistep_unhelmeted_in_forklift_lane(scene)
        add_task(
            suffix="ms_unhelmeted_lane",
            category=TaskCategory.MULTI_STEP_REASONING,
            question="How many visible workers are BOTH standing inside the yellow-marked forklift lane AND not wearing a safety helmet?",
            answer_type=AnswerType.INTEGER,
            reference_answer=ms_ans,
            evidence_ids=ev_ids,
            evidence_boxes=ev_boxes,
            requires_markers=False,
            variants=_int_variants(ms_ans),
            eval_method="numeric_exact",
            hints={"solver": "multistep_unhelmeted_lane"},
        )
    else:
        ms_ans, ev_ids, ev_boxes = solve_multistep_workers_in_lane_with_vest(scene)
        add_task(
            suffix="ms_vest_lane",
            category=TaskCategory.MULTI_STEP_REASONING,
            question="How many visible workers are BOTH standing inside the yellow-marked forklift lane AND wearing a high-visibility vest?",
            answer_type=AnswerType.INTEGER,
            reference_answer=ms_ans,
            evidence_ids=ev_ids,
            evidence_boxes=ev_boxes,
            requires_markers=False,
            variants=_int_variants(ms_ans),
            eval_method="numeric_exact",
            hints={"solver": "multistep_vest_lane"},
        )

    return tasks
