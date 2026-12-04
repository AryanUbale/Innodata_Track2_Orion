"""Deterministic procedural industrial scene generator with difficulty presets and counterfactual pairs."""

from __future__ import annotations

import math
import random
from typing import Any

from app.renderers.scene_renderer import RenderResult, render_scene
from app.schemas.scene import (
    BBox,
    DifficultyLevel,
    EnvironmentType,
    FloorZone,
    FloorZoneType,
    LightingCondition,
    NormalizedPoint,
    ObjectClass,
    Relationship,
    SceneMetadata,
    SceneObject,
    SceneRepresentation,
)


SKIN_TONES = [
    (226, 184, 152),
    (204, 156, 122),
    (168, 118, 86),
    (124, 82, 58),
]

SHIRT_COLORS = [
    (52, 86, 128),
    (68, 102, 88),
    (94, 72, 108),
    (74, 82, 92),
]

# Plain shirts in hi-vis colours (no reflective stripes): look like a vest at a glance.
HIVIS_LOOKALIKE_SHIRTS = [
    (214, 228, 60),
    (238, 216, 46),
]

# Visual confusers make attribute / scene questions harder without making them
# ambiguous: a cloth cap has no brim or crown ridge, a hi-vis-coloured shirt has
# no reflective stripes, and occluders hide hands so "Cannot be determined" is
# the honest answer. Probabilities are per scene / per eligible worker.
CONFUSER_PROFILES: dict[DifficultyLevel, dict[str, float]] = {
    DifficultyLevel.EASY: {"cap": 0.0, "hivis_shirt": 0.0, "extra_hand_occluders": 0, "ext_blocker": 0.0},
    DifficultyLevel.MEDIUM: {"cap": 0.45, "hivis_shirt": 0.45, "extra_hand_occluders": 1, "ext_blocker": 0.30},
    DifficultyLevel.HARD: {"cap": 0.65, "hivis_shirt": 0.65, "extra_hand_occluders": 2, "ext_blocker": 0.40},
}

DIFFICULTY_PROFILES: dict[DifficultyLevel, dict[str, Any]] = {
    DifficultyLevel.EASY: {
        "workers": (2, 3),
        "forklifts": (1, 1),
        "racks": (1, 2),
        "pallets": (1, 2),
        "box_stacks": (0, 1),
        "barriers": (0, 1),
        "min_spacing": 0.14,
        "allow_occlusion": False,
        "lighting_pool": [LightingCondition.NORMAL],
    },
    DifficultyLevel.MEDIUM: {
        "workers": (3, 5),
        "forklifts": (1, 2),
        "racks": (2, 3),
        "pallets": (2, 3),
        "box_stacks": (1, 2),
        "barriers": (1, 2),
        "min_spacing": 0.095,
        "allow_occlusion": True,
        "lighting_pool": [LightingCondition.NORMAL, LightingCondition.NORMAL, LightingCondition.DIM],
    },
    DifficultyLevel.HARD: {
        "workers": (5, 7),
        "forklifts": (1, 2),
        "racks": (2, 3),
        "pallets": (2, 4),
        "box_stacks": (2, 4),
        "barriers": (1, 2),
        "min_spacing": 0.065,
        "allow_occlusion": True,
        "lighting_pool": [LightingCondition.NORMAL, LightingCondition.DIM, LightingCondition.GLARE],
    },
}


def dhash_hamming_distance(h1: str, h2: str) -> int:
    """Compute Hamming distance between two 64-bit hex dhashes."""
    return (int(h1, 16) ^ int(h2, 16)).bit_count()


def _placeholder_bbox(nx: float, ny: float, w: int, h: int) -> BBox:
    cx = max(20, min(w - 20, int(nx * w)))
    cy = max(20, min(h - 20, int(ny * h)))
    return BBox(x1=cx - 10, y1=cy - 10, x2=cx + 10, y2=cy + 10)


def _norm_distance(a: NormalizedPoint, b: NormalizedPoint) -> float:
    return math.hypot(a.x - b.x, a.y - b.y)


def _compute_relationships(scene: SceneRepresentation) -> list[Relationship]:
    """Derive exact geometric relationships from rendered scene coordinates & bboxes."""
    rels: list[Relationship] = []
    workers = scene.objects_by_class(ObjectClass.WORKER)
    forklifts = scene.objects_by_class(ObjectClass.FORKLIFT)
    exits = scene.objects_by_class(ObjectClass.EMERGENCY_EXIT)
    extinguishers = scene.objects_by_class(ObjectClass.FIRE_EXTINGUISHER)

    # Worker inside floor zones
    for w_obj in workers:
        for zone in scene.floor_zones:
            if zone.contains_norm(w_obj.position):
                rels.append(
                    Relationship(
                        subject_id=w_obj.object_id,
                        predicate=f"inside_{zone.zone_type.value}",
                        object_id=zone.zone_id,
                    )
                )

    # Worker distances to forklifts and racks/pallets
    equipment = [
        o for o in scene.objects
        if o.object_class in (ObjectClass.FORKLIFT, ObjectClass.RACK, ObjectClass.PALLET)
    ]
    for w_obj in workers:
        for eq in equipment:
            dist = round(_norm_distance(w_obj.position, eq.position), 4)
            if dist <= 0.18:
                rels.append(
                    Relationship(
                        subject_id=w_obj.object_id,
                        predicate="near",
                        object_id=eq.object_id,
                        distance_norm=dist,
                    )
                )

    for fl in forklifts:
        if workers:
            dists = sorted(
                ((w_obj.object_id, _norm_distance(w_obj.position, fl.position)) for w_obj in workers),
                key=lambda x: x[1],
            )
            closest_id, closest_dist = dists[0]
            rels.append(
                Relationship(
                    subject_id=closest_id,
                    predicate="closest_worker_to",
                    object_id=fl.object_id,
                    distance_norm=round(closest_dist, 4),
                )
            )

    # Exit obstruction check: any floor obstacle overlapping exit clearance zone or exit doorway
    clearance_zones = [z for z in scene.floor_zones if z.zone_type == FloorZoneType.EXIT_CLEARANCE]
    obstacles = [
        o for o in scene.objects
        if o.object_class in (ObjectClass.PALLET, ObjectClass.BOX_STACK, ObjectClass.FORKLIFT, ObjectClass.RACK, ObjectClass.SAFETY_BARRIER)
    ]
    for ex in exits:
        for obs in obstacles:
            # Check bbox overlap with exit or exit clearance zone
            overlaps_clearance = any(obs.bbox.iou(cz.bbox) > 0.04 for cz in clearance_zones)
            horizontal_block = abs(obs.position.x - ex.position.x) < 0.09 and obs.position.y < 0.42
            if overlaps_clearance or horizontal_block:
                rels.append(
                    Relationship(
                        subject_id=obs.object_id,
                        predicate="obstructs",
                        object_id=ex.object_id,
                    )
                )

    # Fire extinguisher accessibility check
    for ext in extinguishers:
        for obs in obstacles:
            if abs(obs.position.x - ext.position.x) < 0.075 and obs.position.y < 0.40:
                rels.append(
                    Relationship(
                        subject_id=obs.object_id,
                        predicate="obstructs",
                        object_id=ext.object_id,
                    )
                )

    return rels


def _build_draft_scene(
    scene_id: str,
    seed: int,
    difficulty: DifficultyLevel,
    environment: EnvironmentType | None = None,
    lighting: LightingCondition | None = None,
    counterfactual_group_id: str | None = None,
    counterfactual_variant: str | None = None,
) -> tuple[SceneMetadata, list[FloorZone], list[SceneObject]]:
    rng = random.Random(seed)
    profile = DIFFICULTY_PROFILES[difficulty]
    w, h = 1280, 720
    horizon_y = 0.22

    env = environment or rng.choice(list(EnvironmentType))
    light = lighting or rng.choice(profile["lighting_pool"])

    # 1. Floor zones
    floor_zones: list[FloorZone] = []
    lane_y1 = rng.uniform(0.46, 0.56)
    lane_y2 = lane_y1 + rng.uniform(0.18, 0.23)
    lane_x1 = 0.04
    lane_x2 = 0.96
    floor_zones.append(
        FloorZone(
            zone_id="zone_forklift_lane",
            zone_type=FloorZoneType.FORKLIFT_LANE,
            x1=lane_x1,
            y1=lane_y1,
            x2=lane_x2,
            y2=min(0.95, lane_y2),
            bbox=BBox(
                x1=int(lane_x1 * w),
                y1=int(lane_y1 * h),
                x2=int(lane_x2 * w),
                y2=int(min(0.95, lane_y2) * h),
            ),
        )
    )

    # Exit location & clearance zone
    exit_x = rng.choice([0.16, 0.50, 0.84])
    has_exit = rng.random() < 0.88
    has_extinguisher = rng.random() < 0.88

    objects: list[SceneObject] = []
    occupied_pts: list[tuple[float, float]] = []

    def can_place(nx: float, ny: float, min_dist: float) -> bool:
        return all(math.hypot(nx - px, ny - py) >= min_dist for px, py in occupied_pts)

    if has_exit:
        objects.append(
            SceneObject(
                object_id="exit_01",
                object_class=ObjectClass.EMERGENCY_EXIT,
                position=NormalizedPoint(x=exit_x, y=horizon_y + 0.01),
                z_index=0.10,
                size_scale=1.0,
                bbox=_placeholder_bbox(exit_x, horizon_y, w, h),
                attributes={"illuminated": True},
            )
        )
        cx1 = max(0.02, exit_x - 0.07)
        cx2 = min(0.98, exit_x + 0.07)
        cy1 = horizon_y
        cy2 = horizon_y + 0.16
        floor_zones.append(
            FloorZone(
                zone_id="zone_exit_clearance",
                zone_type=FloorZoneType.EXIT_CLEARANCE,
                x1=cx1,
                y1=cy1,
                x2=cx2,
                y2=cy2,
                bbox=BBox(x1=int(cx1 * w), y1=int(cy1 * h), x2=int(cx2 * w), y2=int(cy2 * h)),
            )
        )

    if has_extinguisher:
        ext_candidates = [x for x in (0.12, 0.34, 0.66, 0.88) if abs(x - exit_x) > 0.14]
        ext_x = rng.choice(ext_candidates)
        objects.append(
            SceneObject(
                object_id="extinguisher_01",
                object_class=ObjectClass.FIRE_EXTINGUISHER,
                position=NormalizedPoint(x=ext_x, y=horizon_y - 0.01),
                z_index=0.11,
                size_scale=0.95,
                bbox=_placeholder_bbox(ext_x, horizon_y - 0.02, w, h),
                attributes={"mounted": True},
            )
        )

    # Warning sign on back wall
    sign_candidates = [x for x in (0.24, 0.44, 0.58, 0.78) if abs(x - exit_x) > 0.12]
    if sign_candidates:
        sx = rng.choice(sign_candidates)
        objects.append(
            SceneObject(
                object_id="sign_01",
                object_class=ObjectClass.WARNING_SIGN,
                position=NormalizedPoint(x=sx, y=0.13),
                z_index=0.09,
                size_scale=0.9,
                bbox=_placeholder_bbox(sx, 0.13, w, h),
                attributes={"sign_type": "forklift"},
            )
        )

    # 2. Place industrial storage racks
    n_racks = rng.randint(*profile["racks"])
    rack_x_slots = [0.16, 0.38, 0.62, 0.84]
    rng.shuffle(rack_x_slots)
    for i in range(n_racks):
        rx = rack_x_slots[i % len(rack_x_slots)] + rng.uniform(-0.04, 0.04)
        ry = rng.uniform(0.36, 0.45) if i % 2 == 0 else rng.uniform(0.80, 0.92)
        occupied_pts.append((rx, ry))
        objects.append(
            SceneObject(
                object_id=f"rack_{i+1:02d}",
                object_class=ObjectClass.RACK,
                position=NormalizedPoint(x=max(0.08, min(0.92, rx)), y=ry),
                z_index=ry,
                size_scale=rng.uniform(0.92, 1.05),
                bbox=_placeholder_bbox(rx, ry, w, h),
                attributes={"tiers": rng.choice([2, 3])},
            )
        )

    # 3. Place forklifts inside or near forklift lane
    n_forklifts = rng.randint(*profile["forklifts"])
    for i in range(n_forklifts):
        for _ in range(25):
            fx = rng.uniform(0.14, 0.86)
            fy = rng.uniform(lane_y1 + 0.08, min(0.90, lane_y2 + 0.02))
            if can_place(fx, fy, 0.18):
                occupied_pts.append((fx, fy))
                objects.append(
                    SceneObject(
                        object_id=f"forklift_{i+1:02d}",
                        object_class=ObjectClass.FORKLIFT,
                        position=NormalizedPoint(x=fx, y=fy),
                        z_index=fy,
                        size_scale=rng.uniform(0.92, 1.04),
                        bbox=_placeholder_bbox(fx, fy, w, h),
                        attributes={
                            "facing": rng.choice(["left", "right"]),
                            "carrying_pallet": rng.random() < 0.45,
                        },
                    )
                )
                break

    # 4. Place pallets & deliberate exit/extinguisher obstruction (balanced ~50%)
    n_pallets = rng.randint(*profile["pallets"])
    obstruct_exit = has_exit and (rng.random() < 0.48)
    for i in range(n_pallets):
        if i == 0 and obstruct_exit:
            px = exit_x + rng.uniform(-0.02, 0.02)
            py = horizon_y + rng.uniform(0.11, 0.14)
        else:
            px, py = rng.uniform(0.10, 0.90), rng.uniform(0.32, 0.93)
            for _ in range(20):
                tx, ty = rng.uniform(0.10, 0.90), rng.uniform(0.32, 0.93)
                if can_place(tx, ty, profile["min_spacing"]):
                    px, py = tx, ty
                    break
        occupied_pts.append((px, py))
        objects.append(
            SceneObject(
                object_id=f"pallet_{i+1:02d}",
                object_class=ObjectClass.PALLET,
                position=NormalizedPoint(x=px, y=py),
                z_index=py,
                size_scale=rng.uniform(0.88, 1.04),
                bbox=_placeholder_bbox(px, py, w, h),
                attributes={"loaded": rng.random() < 0.72},
            )
        )

    # 5. Place workers with diverse PPE attributes & clean markers A, B, C...
    n_workers = rng.randint(*profile["workers"])
    worker_markers = ["A", "B", "C", "D", "E", "F", "G", "H"]
    worker_positions: list[tuple[float, float]] = []
    for i in range(n_workers):
        wx, wy = rng.uniform(0.10, 0.90), rng.uniform(0.36, 0.93)
        for _ in range(30):
            # Some workers intentionally inside forklift lane to trigger multi-step safety cases
            if i == 0 and rng.random() < 0.65:
                tx = rng.uniform(0.12, 0.88)
                ty = rng.uniform(lane_y1 + 0.04, min(0.92, lane_y2 - 0.02))
            else:
                tx = rng.uniform(0.10, 0.90)
                ty = rng.uniform(0.35, 0.94)
            if can_place(tx, ty, profile["min_spacing"]):
                wx, wy = tx, ty
                break
        occupied_pts.append((wx, wy))
        worker_positions.append((wx, wy))

        objects.append(
            SceneObject(
                object_id=f"worker_{i+1:02d}",
                object_class=ObjectClass.WORKER,
                position=NormalizedPoint(x=wx, y=wy),
                z_index=wy,
                size_scale=rng.uniform(0.94, 1.05),
                bbox=_placeholder_bbox(wx, wy, w, h),
                marker_label=worker_markers[i],
                attributes={
                    "helmet": rng.random() < 0.60,
                    "vest": rng.random() < 0.65,
                    "gloves": rng.random() < 0.50,
                    "pose": rng.choice(["standing", "walking", "operating"]),
                    "skin_tone": list(rng.choice(SKIN_TONES)),
                    "shirt_color": list(rng.choice(SHIRT_COLORS)),
                },
            )
        )

    # 6. Place box stacks — in MEDIUM/HARD, deliberately place one slightly in front of a worker to test partial occlusion
    n_boxes = rng.randint(*profile["box_stacks"])
    for i in range(n_boxes):
        if i == 0 and profile["allow_occlusion"] and worker_positions and rng.random() < 0.70:
            target_wx, target_wy = worker_positions[-1]
            bx = max(0.08, min(0.92, target_wx + rng.uniform(-0.025, 0.025)))
            by = min(0.96, target_wy + rng.uniform(0.025, 0.055))
        else:
            bx, by = rng.uniform(0.10, 0.90), rng.uniform(0.34, 0.94)
            for _ in range(20):
                tx, ty = rng.uniform(0.10, 0.90), rng.uniform(0.34, 0.94)
                if can_place(tx, ty, profile["min_spacing"]):
                    bx, by = tx, ty
                    break
        occupied_pts.append((bx, by))
        objects.append(
            SceneObject(
                object_id=f"box_stack_{i+1:02d}",
                object_class=ObjectClass.BOX_STACK,
                position=NormalizedPoint(x=bx, y=by),
                z_index=by,
                size_scale=rng.uniform(0.90, 1.15),
                bbox=_placeholder_bbox(bx, by, w, h),
                attributes={"height_boxes": rng.choice([2, 3])},
            )
        )

    # 7. Place safety barriers
    n_barriers = rng.randint(*profile["barriers"])
    for i in range(n_barriers):
        sx, sy = rng.uniform(0.12, 0.88), rng.uniform(0.42, 0.88)
        for _ in range(15):
            tx, ty = rng.uniform(0.12, 0.88), rng.uniform(0.42, 0.88)
            if can_place(tx, ty, profile["min_spacing"]):
                sx, sy = tx, ty
                break
        occupied_pts.append((sx, sy))
        objects.append(
            SceneObject(
                object_id=f"barrier_{i+1:02d}",
                object_class=ObjectClass.SAFETY_BARRIER,
                position=NormalizedPoint(x=sx, y=sy),
                z_index=sy,
                size_scale=1.0,
                bbox=_placeholder_bbox(sx, sy, w, h),
                attributes={},
            )
        )

    # In counterfactual triplets worker_01 is the controlled subject: keep it free of
    # confusers so each twin differs from the base in exactly one variable.
    protect = {"worker_01"} if counterfactual_group_id else set()
    _add_visual_confusers(objects, difficulty, seed, w, h, occupied_pts, protect_ids=protect)

    metadata = SceneMetadata(
        scene_id=scene_id,
        seed=seed,
        difficulty=difficulty,
        environment=env,
        lighting=light,
        width=w,
        height=h,
        wall_horizon_y=horizon_y,
        image_filename=f"{scene_id}.png",
        counterfactual_group_id=counterfactual_group_id,
        counterfactual_variant=counterfactual_variant,
        config_snapshot={
            "difficulty": difficulty.value,
            "environment": env.value,
            "lighting": light.value,
            "seed": seed,
        },
    )
    return metadata, floor_zones, objects


def _add_visual_confusers(
    objects: list[SceneObject],
    difficulty: DifficultyLevel,
    seed: int,
    w: int,
    h: int,
    occupied_pts: list[tuple[float, float]],
    protect_ids: set[str] | None = None,
) -> None:
    """Add look-alike PPE, hand occluders and extinguisher blockers.

    Uses its own random stream so the base layout for a seed is unchanged and
    harder/easier versions of the same scene stay directly comparable.
    """
    conf = CONFUSER_PROFILES[difficulty]
    crng = random.Random(seed * 7919 + 17)
    protect_ids = protect_ids or set()
    workers = [o for o in objects if o.object_class == ObjectClass.WORKER and o.object_id not in protect_ids]

    for wk in workers:
        attrs = wk.attributes
        if not attrs.get("helmet") and crng.random() < conf["cap"]:
            attrs["headwear"] = "cap"
        if not attrs.get("vest") and crng.random() < conf["hivis_shirt"]:
            attrs["shirt_color"] = list(crng.choice(HIVIS_LOOKALIKE_SHIRTS))
            attrs["hivis_lookalike_shirt"] = True

    # Extra low box stacks right in front of workers: hides hands, keeps head visible.
    n_extra = int(conf["extra_hand_occluders"])
    if n_extra and workers:
        targets = crng.sample(workers, k=min(n_extra, len(workers)))
        protected_pos = [o.position for o in objects if o.object_id in protect_ids]
        for i, wk in enumerate(targets, start=1):
            # don't let an occluder meant for a neighbour also cover a protected worker
            if any(abs(p.x - wk.position.x) < 0.08 and p.y < wk.position.y + 0.06 for p in protected_pos):
                continue
            bx = max(0.06, min(0.94, wk.position.x + crng.uniform(-0.012, 0.012)))
            by = min(0.97, wk.position.y + crng.uniform(0.02, 0.035))
            occupied_pts.append((bx, by))
            objects.append(
                SceneObject(
                    object_id=f"box_stack_occ_{i:02d}",
                    object_class=ObjectClass.BOX_STACK,
                    position=NormalizedPoint(x=bx, y=by),
                    z_index=by,
                    size_scale=crng.uniform(0.98, 1.08),
                    bbox=_placeholder_bbox(bx, by, w, h),
                    attributes={"height_boxes": 2},
                )
            )

    # Cargo parked in front of the wall-mounted extinguisher (visibly blocks it).
    exts = [o for o in objects if o.object_class == ObjectClass.FIRE_EXTINGUISHER]
    if exts and crng.random() < conf["ext_blocker"]:
        ext = exts[0]
        bx = max(0.06, min(0.94, ext.position.x + crng.uniform(-0.02, 0.02)))
        by = crng.uniform(0.32, 0.37)
        occupied_pts.append((bx, by))
        objects.append(
            SceneObject(
                object_id="box_stack_ext_01",
                object_class=ObjectClass.BOX_STACK,
                position=NormalizedPoint(x=bx, y=by),
                z_index=by,
                size_scale=1.05,
                bbox=_placeholder_bbox(bx, by, w, h),
                attributes={"height_boxes": 3},
            )
        )


def generate_scene(
    scene_id: str,
    seed: int,
    difficulty: DifficultyLevel,
    environment: EnvironmentType | None = None,
    lighting: LightingCondition | None = None,
    render_marked: bool = True,
) -> RenderResult:
    """Generate, render, and validate a single procedural industrial scene."""
    meta, zones, objects = _build_draft_scene(
        scene_id=scene_id,
        seed=seed,
        difficulty=difficulty,
        environment=environment,
        lighting=lighting,
    )
    result = render_scene(meta, zones, objects, render_marked=render_marked)
    rels = _compute_relationships(result.scene)
    final_scene = result.scene.model_copy(update={"relationships": rels})
    return RenderResult(clean_image=result.clean_image, marked_image=result.marked_image, scene=final_scene)


def generate_counterfactual_triplet(
    group_id: str,
    seed: int,
    difficulty: DifficultyLevel = DifficultyLevel.MEDIUM,
) -> list[RenderResult]:
    """Generate 3 controlled twin scenes from the exact same layout:
    1. base: original scene
    2. ppe_flipped: identical scene with worker_01's helmet & vest toggled
    3. occluded: identical base scene with a foreground box stack partially occluding worker_01
    """
    base_meta, base_zones, base_objs = _build_draft_scene(
        scene_id=f"{group_id}_base",
        seed=seed,
        difficulty=difficulty,
        lighting=LightingCondition.NORMAL,
        counterfactual_group_id=group_id,
        counterfactual_variant="base",
    )

    # Variant 1: base
    res_base = render_scene(base_meta, base_zones, base_objs, render_marked=True)
    res_base = RenderResult(
        clean_image=res_base.clean_image,
        marked_image=res_base.marked_image,
        scene=res_base.scene.model_copy(update={"relationships": _compute_relationships(res_base.scene)}),
    )

    # Variant 2: flip PPE on worker_01
    flipped_objs = []
    for obj in base_objs:
        if obj.object_id == "worker_01":
            new_attrs = dict(obj.attributes)
            new_attrs["helmet"] = not bool(new_attrs.get("helmet", True))
            new_attrs["vest"] = not bool(new_attrs.get("vest", True))
            flipped_objs.append(obj.model_copy(update={"attributes": new_attrs}))
        else:
            flipped_objs.append(obj.model_copy())

    flip_meta = base_meta.model_copy(
        update={
            "scene_id": f"{group_id}_ppe_flip",
            "image_filename": f"{group_id}_ppe_flip.png",
            "counterfactual_variant": "ppe_flipped",
        }
    )
    res_flip = render_scene(flip_meta, base_zones, flipped_objs, render_marked=True)
    res_flip = RenderResult(
        clean_image=res_flip.clean_image,
        marked_image=res_flip.marked_image,
        scene=res_flip.scene.model_copy(update={"relationships": _compute_relationships(res_flip.scene)}),
    )

    # Variant 3: add foreground occluder box stack in front of worker_01
    occl_objs = [o.model_copy() for o in base_objs]
    target_w = next((o for o in base_objs if o.object_id == "worker_01"), None)
    if target_w is not None:
        occl_y = min(0.97, target_w.position.y + 0.035)
        occl_objs.append(
            SceneObject(
                object_id="box_stack_cf_occluder",
                object_class=ObjectClass.BOX_STACK,
                position=NormalizedPoint(x=target_w.position.x, y=occl_y),
                z_index=occl_y,
                size_scale=1.15,
                bbox=_placeholder_bbox(target_w.position.x, occl_y, base_meta.width, base_meta.height),
                attributes={"height_boxes": 2},
            )
        )
    occl_meta = base_meta.model_copy(
        update={
            "scene_id": f"{group_id}_occluded",
            "image_filename": f"{group_id}_occluded.png",
            "counterfactual_variant": "occluded",
        }
    )
    res_occl = render_scene(occl_meta, base_zones, occl_objs, render_marked=True)
    res_occl = RenderResult(
        clean_image=res_occl.clean_image,
        marked_image=res_occl.marked_image,
        scene=res_occl.scene.model_copy(update={"relationships": _compute_relationships(res_occl.scene)}),
    )

    return [res_base, res_flip, res_occl]
