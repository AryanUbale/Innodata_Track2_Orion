"""Independent validation layer for generated visual benchmark tasks.

IMPORTANT: This validator re-verifies answers directly from raw scene primitives
(objects, bounding boxes, pixel visibility masks, and floor zone coordinates)
rather than calling `ground_truth.solvers`, ensuring true independent verification.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

from app.schemas.scene import FloorZoneType, ObjectClass, SceneRepresentation
from app.schemas.task import (
    BenchmarkTask,
    TaskQualityReport,
    ValidationReport,
    ValidationStatus,
)


def _independent_recompute(task: BenchmarkTask, scene: SceneRepresentation) -> tuple[Any, list[str]]:
    """Independently compute expected answer & collect rejection reasons from raw scene data."""
    reasons: list[str] = []
    hints = task.metadata_hints
    solver = hints.get("solver")
    obj_map = {o.object_id: o for o in scene.objects}

    if solver == "count_class":
        target_cls = hints["target_class"]
        matching = [o for o in scene.objects if o.object_class.value == target_cls]
        ambiguous = [o for o in matching if 0.05 < o.region_visibility.whole < 0.20]
        if ambiguous:
            reasons.append("ambiguous_partial_object_sliver")
        visible = [o for o in matching if o.region_visibility.whole >= 0.20]
        return len(visible), reasons

    if solver == "worker_attribute":
        w = obj_map.get(hints["worker_id"])
        if w is None:
            return None, ["missing_target_worker"]
        attr = hints["attribute"]
        if attr == "helmet":
            if w.region_visibility.head is None or w.region_visibility.head < 0.45:
                reasons.append("occluded_head_for_helmet_check")
        elif attr == "vest":
            if w.region_visibility.torso is None or w.region_visibility.torso < 0.45:
                reasons.append("occluded_torso_for_vest_check")
        if w.region_visibility.whole < 0.30:
            reasons.append("insufficient_whole_worker_visibility")
        val = bool(w.attributes.get(attr, False))
        return ("Yes" if val else "No"), reasons

    if solver == "closest_worker":
        fl = obj_map.get(hints["forklift_id"])
        if fl is None or fl.region_visibility.whole < 0.25:
            return None, ["forklift_not_sufficiently_visible"]
        workers = [
            o for o in scene.objects
            if o.object_class == ObjectClass.WORKER and o.region_visibility.whole >= 0.20
        ]
        if len(workers) < 2:
            return None, ["insufficient_workers_for_comparison"]
        dists = sorted(
            ((o, math.hypot(o.position.x - fl.position.x, o.position.y - fl.position.y)) for o in workers),
            key=lambda x: x[1],
        )
        if abs(dists[1][1] - dists[0][1]) < 0.045:
            reasons.append("near_tie_spatial_distance")
        return (dists[0][0].marker_label or dists[0][0].object_id), reasons

    if solver == "relative_horizontal":
        subj = obj_map.get(hints["subject_id"])
        targ = obj_map.get(hints["target_id"])
        if subj is None or targ is None:
            return None, ["missing_spatial_objects"]
        if subj.region_visibility.whole < 0.25 or targ.region_visibility.whole < 0.25:
            reasons.append("spatial_object_occluded")
        if abs(subj.position.x - targ.position.x) < 0.07:
            reasons.append("ambiguous_horizontal_alignment")
        return ("Left" if subj.position.x < targ.position.x else "Right"), reasons

    if solver == "exit_obstruction":
        exits = [o for o in scene.objects if o.object_class == ObjectClass.EMERGENCY_EXIT]
        if not exits or exits[0].region_visibility.whole < 0.25:
            return None, ["emergency_exit_not_visible"]
        ex = exits[0]
        clear_zones = [z for z in scene.floor_zones if z.zone_type == FloorZoneType.EXIT_CLEARANCE]
        obstacles = [
            o for o in scene.objects
            if o.object_class in (ObjectClass.PALLET, ObjectClass.BOX_STACK, ObjectClass.FORKLIFT, ObjectClass.RACK, ObjectClass.SAFETY_BARRIER)
            and o.region_visibility.whole >= 0.20
        ]
        blocked = any(
            any(obs.bbox.iou(cz.bbox) > 0.04 for cz in clear_zones)
            or (abs(obs.position.x - ex.position.x) < 0.09 and obs.position.y < 0.42)
            for obs in obstacles
        )
        return ("Yes" if blocked else "No"), reasons

    if solver == "count_missing_ppe":
        attr = hints["attribute"]
        workers = [
            o for o in scene.objects
            if o.object_class == ObjectClass.WORKER and o.region_visibility.whole >= 0.20
        ]
        for w in workers:
            if attr == "helmet" and (w.region_visibility.head is None or w.region_visibility.head < 0.40):
                reasons.append("ambiguous_worker_head_occlusion_in_count")
                break
        missing = sum(1 for w in workers if not bool(w.attributes.get(attr, False)))
        return missing, reasons

    if solver == "worker_near_equipment":
        w = obj_map.get(hints["worker_id"])
        if w is None or w.region_visibility.whole < 0.25:
            return None, ["worker_not_visible"]
        eqs = [
            o for o in scene.objects
            if o.object_class in (ObjectClass.FORKLIFT, ObjectClass.RACK, ObjectClass.PALLET)
            and o.region_visibility.whole >= 0.20
        ]
        if not eqs:
            return "None", reasons
        ranked = sorted(
            ((o, math.hypot(o.position.x - w.position.x, o.position.y - w.position.y)) for o in eqs),
            key=lambda x: x[1],
        )
        if ranked[0][1] > 0.22:
            if len(ranked) > 0 and abs(ranked[0][1] - 0.22) < 0.03:
                reasons.append("boundary_distance_near_equipment")
            return "None", reasons
        if len(ranked) >= 2 and abs(ranked[1][1] - ranked[0][1]) < 0.045 and ranked[0][0].object_class != ranked[1][0].object_class:
            reasons.append("equidistant_equipment_ambiguity")
        label_map = {
            ObjectClass.FORKLIFT: "Forklift",
            ObjectClass.RACK: "Storage Rack",
            ObjectClass.PALLET: "Pallet",
        }
        return label_map[ranked[0][0].object_class], reasons

    if solver == "extinguisher_accessible":
        exts = [o for o in scene.objects if o.object_class == ObjectClass.FIRE_EXTINGUISHER]
        if not exts or exts[0].region_visibility.whole < 0.25:
            return "No", reasons
        ext = exts[0]
        obstacles = [
            o for o in scene.objects
            if o.object_class in (ObjectClass.PALLET, ObjectClass.BOX_STACK, ObjectClass.FORKLIFT, ObjectClass.RACK, ObjectClass.SAFETY_BARRIER)
            and o.region_visibility.whole >= 0.20
        ]
        blocked = any(abs(obs.position.x - ext.position.x) < 0.075 and obs.position.y < 0.40 for obs in obstacles)
        return ("No" if blocked else "Yes"), reasons

    if solver == "occlusion_determinability":
        w = obj_map.get(hints["worker_id"])
        if w is None or w.region_visibility.whole < 0.30:
            return None, ["target_worker_insufficiently_visible"]
        part = hints["part"]
        attr = hints["attribute"]
        vis = getattr(w.region_visibility, part)
        if vis is None:
            return None, ["missing_part_visibility"]
        if 0.18 < vis < 0.60:
            reasons.append("borderline_part_occlusion_ambiguity")
        if vis <= 0.18:
            return "Cannot be determined", reasons
        val = bool(w.attributes.get(attr, False))
        return ("Yes" if val else "No"), reasons

    if solver in ("multistep_unhelmeted_lane", "multistep_vest_lane"):
        lanes = [z for z in scene.floor_zones if z.zone_type == FloorZoneType.FORKLIFT_LANE]
        if not lanes:
            return None, ["missing_forklift_lane"]
        workers = [
            o for o in scene.objects
            if o.object_class == ObjectClass.WORKER and o.region_visibility.whole >= 0.20
        ]
        for w in workers:
            # Reject if worker stands right on lane boundary (within 1.5%)
            for z in lanes:
                near_y_edge = abs(w.position.y - z.y1) < 0.015 or abs(w.position.y - z.y2) < 0.015
                if near_y_edge and z.x1 <= w.position.x <= z.x2:
                    reasons.append("worker_on_zone_boundary")
            if solver == "multistep_unhelmeted_lane":
                if w.region_visibility.head is None or w.region_visibility.head < 0.40:
                    reasons.append("occluded_head_in_multistep_reasoning")
            else:
                if w.region_visibility.torso is None or w.region_visibility.torso < 0.40:
                    reasons.append("occluded_torso_in_multistep_reasoning")

        def in_lane(w_obj) -> bool:
            return any(z.x1 <= w_obj.position.x <= z.x2 and z.y1 <= w_obj.position.y <= z.y2 for z in lanes)

        if solver == "multistep_unhelmeted_lane":
            cnt = sum(1 for w in workers if in_lane(w) and not bool(w.attributes.get("helmet", False)))
        else:
            cnt = sum(1 for w in workers if in_lane(w) and bool(w.attributes.get("vest", False)))
        return cnt, reasons

    return None, [f"unknown_solver:{solver}"]


def validate_task(task: BenchmarkTask, scene: SceneRepresentation) -> BenchmarkTask:
    """Run all independent validation checks on a candidate BenchmarkTask."""
    checks_passed: list[str] = []
    rejection_reasons: list[str] = []

    # 1. Scene schema integrity check
    if scene.metadata.scene_id != task.scene_id:
        rejection_reasons.append("scene_id_mismatch")
    elif not scene.metadata.visual_hash:
        rejection_reasons.append("missing_visual_hash")
    else:
        checks_passed.append("scene_integrity")

    # 2. Evidence existence & bounding box validity
    obj_ids = {o.object_id for o in scene.objects}
    w, h = scene.metadata.width, scene.metadata.height
    ev_valid = True
    for oid in task.evidence_object_ids:
        if oid not in obj_ids:
            rejection_reasons.append(f"missing_evidence_object:{oid}")
            ev_valid = False
    for box in task.evidence_bboxes:
        if len(box) != 4 or box[0] < 0 or box[1] < 0 or box[2] > w or box[3] > h or box[2] <= box[0] or box[3] <= box[1]:
            rejection_reasons.append("invalid_evidence_bbox")
            ev_valid = False
            break
    if ev_valid:
        checks_passed.append("evidence_and_bboxes_valid")

    # 3. No metadata leakage in question text
    q_lower = task.question.lower()
    leaked_tokens = [
        task.scene_id.lower(),
        str(scene.metadata.seed),
        scene.metadata.difficulty.value,
    ]
    if any(tok in q_lower for tok in leaked_tokens if len(tok) >= 3) or re.search(r"worker_\d+", q_lower):
        rejection_reasons.append("question_metadata_leakage")
    else:
        checks_passed.append("no_metadata_leakage")

    # 4. Question-answer type consistency
    if task.choices and str(task.reference_answer) not in task.choices:
        rejection_reasons.append("reference_answer_not_in_choices")
    else:
        checks_passed.append("answer_type_consistent")

    # 5. Independent answer recomputation & ambiguity checks
    indep_ans, indep_reasons = _independent_recompute(task, scene)
    rejection_reasons.extend(indep_reasons)
    if indep_ans is not None and str(indep_ans) == str(task.reference_answer):
        checks_passed.append("independent_answer_match")
    else:
        rejection_reasons.append(
            f"independent_answer_mismatch:expected={task.reference_answer},got={indep_ans}"
        )

    status = ValidationStatus.ACCEPTED if not rejection_reasons else ValidationStatus.REJECTED
    report = ValidationReport(
        status=status,
        checks_passed=checks_passed,
        rejection_reasons=sorted(set(rejection_reasons)),
        independent_answer=indep_ans,
    )
    return task.model_copy(update={"validation": report})


def build_quality_report(
    dataset_id: str,
    total_scenes: int,
    validated_tasks: list[BenchmarkTask],
) -> TaskQualityReport:
    """Summarize acceptance rate, rejection causes, and distributions."""
    accepted = [t for t in validated_tasks if t.validation.status == ValidationStatus.ACCEPTED]
    rejected = [t for t in validated_tasks if t.validation.status == ValidationStatus.REJECTED]

    reason_counts: Counter[str] = Counter()
    for t in rejected:
        for r in t.validation.rejection_reasons:
            reason_counts[r] += 1

    cat_counts = Counter(t.category.value for t in accepted)
    diff_counts = Counter(t.difficulty.value for t in accepted)
    total = len(validated_tasks)
    rate = round(len(accepted) / total, 4) if total > 0 else 0.0

    return TaskQualityReport(
        dataset_id=dataset_id,
        total_scenes=total_scenes,
        total_generated_tasks=total,
        accepted_tasks=len(accepted),
        rejected_tasks=len(rejected),
        acceptance_rate=rate,
        rejection_reasons=dict(reason_counts),
        category_distribution=dict(cat_counts),
        difficulty_distribution=dict(diff_counts),
    )
