"""Deterministic ground-truth reference answer computations from structured scenes."""

from __future__ import annotations

import math
from typing import Any

from app.schemas.scene import (
    FloorZoneType,
    ObjectClass,
    SceneObject,
    SceneRepresentation,
)


MIN_WHOLE_VISIBILITY = 0.20
MIN_PART_VISIBILITY = 0.40
OCCLUDED_PART_MAX_VISIBILITY = 0.18


def visible_objects_of_class(
    scene: SceneRepresentation,
    obj_class: ObjectClass,
    min_visibility: float = MIN_WHOLE_VISIBILITY,
) -> list[SceneObject]:
    """Return all objects of a class meeting minimum whole-object visibility."""
    return [
        o
        for o in scene.objects
        if o.object_class == obj_class and o.region_visibility.whole >= min_visibility
    ]


def solve_count_class(
    scene: SceneRepresentation,
    obj_class: ObjectClass,
) -> tuple[int, list[str], list[list[int]]]:
    """Count clearly visible instances of obj_class."""
    objs = visible_objects_of_class(scene, obj_class)
    return len(objs), [o.object_id for o in objs], [o.bbox.to_list() for o in objs]


def solve_worker_attribute(
    scene: SceneRepresentation,
    worker_id: str,
    attribute: str,
) -> tuple[str, list[str], list[list[int]]]:
    """Determine 'Yes' or 'No' for a worker's PPE attribute."""
    worker = scene.get_object(worker_id)
    if worker is None:
        raise ValueError(f"Worker {worker_id} not found")
    val = bool(worker.attributes.get(attribute, False))
    return ("Yes" if val else "No"), [worker.object_id], [worker.bbox.to_list()]


def solve_count_missing_ppe(
    scene: SceneRepresentation,
    attribute: str,
) -> tuple[int, list[str], list[list[int]]]:
    """Count visible workers missing a specific PPE item (helmet/vest)."""
    workers = visible_objects_of_class(scene, ObjectClass.WORKER)
    violators = [w for w in workers if not bool(w.attributes.get(attribute, False))]
    return (
        len(violators),
        [w.object_id for w in violators],
        [w.bbox.to_list() for w in violators],
    )


def solve_closest_worker_to_forklift(
    scene: SceneRepresentation,
    forklift_id: str,
) -> tuple[str, list[str], list[list[int]]]:
    """Find the marker label (e.g. 'A') of the worker closest to forklift_id."""
    fl = scene.get_object(forklift_id)
    if fl is None:
        raise ValueError(f"Forklift {forklift_id} not found")
    workers = visible_objects_of_class(scene, ObjectClass.WORKER)
    if not workers:
        raise ValueError("No visible workers in scene")

    ranked = sorted(
        workers,
        key=lambda w: math.hypot(w.position.x - fl.position.x, w.position.y - fl.position.y),
    )
    closest = ranked[0]
    label = closest.marker_label or closest.object_id
    return label, [closest.object_id, fl.object_id], [closest.bbox.to_list(), fl.bbox.to_list()]


def solve_relative_horizontal(
    scene: SceneRepresentation,
    subject_id: str,
    target_id: str,
) -> tuple[str, list[str], list[list[int]]]:
    """Determine if subject is 'Left' or 'Right' of target in image space."""
    subj = scene.get_object(subject_id)
    targ = scene.get_object(target_id)
    if subj is None or targ is None:
        raise ValueError("Missing subject or target object")
    ans = "Left" if subj.position.x < targ.position.x else "Right"
    return ans, [subj.object_id, targ.object_id], [subj.bbox.to_list(), targ.bbox.to_list()]


def solve_exit_obstruction(scene: SceneRepresentation) -> tuple[str, list[str], list[list[int]]]:
    """Determine whether the emergency exit is obstructed ('Yes'/'No')."""
    exits = visible_objects_of_class(scene, ObjectClass.EMERGENCY_EXIT)
    if not exits:
        raise ValueError("No visible emergency exit")
    ex = exits[0]
    obstructors = [
        rel.subject_id
        for rel in scene.relationships
        if rel.predicate == "obstructs" and rel.object_id == ex.object_id
    ]
    ev_ids = [ex.object_id] + obstructors
    ev_boxes = [scene.get_object(oid).bbox.to_list() for oid in ev_ids if scene.get_object(oid) is not None]
    return ("Yes" if obstructors else "No"), ev_ids, ev_boxes


def solve_extinguisher_accessible(scene: SceneRepresentation) -> tuple[str, list[str], list[list[int]]]:
    """Determine if a fire extinguisher is present and unobstructed ('Yes'/'No')."""
    exts = visible_objects_of_class(scene, ObjectClass.FIRE_EXTINGUISHER)
    if not exts:
        return "No", [], []
    ext = exts[0]
    obstructors = [
        rel.subject_id
        for rel in scene.relationships
        if rel.predicate == "obstructs" and rel.object_id == ext.object_id
    ]
    ev_ids = [ext.object_id] + obstructors
    ev_boxes = [scene.get_object(oid).bbox.to_list() for oid in ev_ids if scene.get_object(oid) is not None]
    return ("No" if obstructors else "Yes"), ev_ids, ev_boxes


def solve_worker_near_equipment(
    scene: SceneRepresentation,
    worker_id: str,
) -> tuple[str, list[str], list[list[int]]]:
    """Determine nearest major equipment category ('Forklift', 'Storage Rack', 'Pallet', 'None')."""
    worker = scene.get_object(worker_id)
    if worker is None:
        raise ValueError(f"Worker {worker_id} not found")
    candidates = [
        o
        for o in scene.objects
        if o.object_class in (ObjectClass.FORKLIFT, ObjectClass.RACK, ObjectClass.PALLET)
        and o.region_visibility.whole >= MIN_WHOLE_VISIBILITY
    ]
    if not candidates:
        return "None", [worker.object_id], [worker.bbox.to_list()]

    ranked = sorted(
        candidates,
        key=lambda o: math.hypot(o.position.x - worker.position.x, o.position.y - worker.position.y),
    )
    nearest = ranked[0]
    dist = math.hypot(nearest.position.x - worker.position.x, nearest.position.y - worker.position.y)
    if dist > 0.22:
        return "None", [worker.object_id], [worker.bbox.to_list()]

    label_map = {
        ObjectClass.FORKLIFT: "Forklift",
        ObjectClass.RACK: "Storage Rack",
        ObjectClass.PALLET: "Pallet",
    }
    return label_map[nearest.object_class], [worker.object_id, nearest.object_id], [worker.bbox.to_list(), nearest.bbox.to_list()]


def solve_occlusion_determinability(
    scene: SceneRepresentation,
    worker_id: str,
    part_name: str,
    attribute: str,
) -> tuple[str, list[str], list[list[int]]]:
    """For Category 7 (Occlusion): return 'Cannot be determined' if part_vis <= threshold, else Yes/No."""
    worker = scene.get_object(worker_id)
    if worker is None:
        raise ValueError(f"Worker {worker_id} not found")
    part_vis = getattr(worker.region_visibility, part_name)
    ev_ids = [worker.object_id] + list(worker.occluded_by)
    ev_boxes = [scene.get_object(oid).bbox.to_list() for oid in ev_ids if scene.get_object(oid) is not None]
    if part_vis is not None and part_vis <= OCCLUDED_PART_MAX_VISIBILITY:
        return "Cannot be determined", ev_ids, ev_boxes
    val = bool(worker.attributes.get(attribute, False))
    return ("Yes" if val else "No"), ev_ids, ev_boxes


def solve_multistep_unhelmeted_in_forklift_lane(
    scene: SceneRepresentation,
) -> tuple[int, list[str], list[list[int]]]:
    """Count visible workers who are BOTH inside the yellow forklift lane AND missing a helmet."""
    lanes = [z for z in scene.floor_zones if z.zone_type == FloorZoneType.FORKLIFT_LANE]
    workers = visible_objects_of_class(scene, ObjectClass.WORKER)
    matches = [
        w
        for w in workers
        if any(z.contains_norm(w.position) for z in lanes) and not bool(w.attributes.get("helmet", False))
    ]
    ev_ids = [w.object_id for w in matches]
    ev_boxes = [w.bbox.to_list() for w in matches]
    return len(matches), ev_ids, ev_boxes


def solve_multistep_workers_in_lane_with_vest(
    scene: SceneRepresentation,
) -> tuple[int, list[str], list[list[int]]]:
    """Count visible workers who are BOTH inside the yellow forklift lane AND wearing a high-vis vest."""
    lanes = [z for z in scene.floor_zones if z.zone_type == FloorZoneType.FORKLIFT_LANE]
    workers = visible_objects_of_class(scene, ObjectClass.WORKER)
    matches = [
        w
        for w in workers
        if any(z.contains_norm(w.position) for z in lanes) and bool(w.attributes.get("vest", False))
    ]
    return len(matches), [w.object_id for w in matches], [w.bbox.to_list() for w in matches]
