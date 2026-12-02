"""Validated structured scene representation schemas."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from pydantic import BaseModel, Field, model_validator


class DifficultyLevel(str, Enum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


class EnvironmentType(str, Enum):
    WAREHOUSE = "warehouse"
    LOADING_DOCK = "loading_dock"
    ASSEMBLY_ZONE = "assembly_zone"


class LightingCondition(str, Enum):
    NORMAL = "normal"
    DIM = "dim"
    GLARE = "glare"


class ObjectClass(str, Enum):
    WORKER = "worker"
    FORKLIFT = "forklift"
    PALLET = "pallet"
    BOX_STACK = "box_stack"
    RACK = "rack"
    SAFETY_BARRIER = "safety_barrier"
    EMERGENCY_EXIT = "emergency_exit"
    FIRE_EXTINGUISHER = "fire_extinguisher"
    WARNING_SIGN = "warning_sign"


class FloorZoneType(str, Enum):
    FORKLIFT_LANE = "forklift_lane"
    HAZARD_ZONE = "hazard_zone"
    EXIT_CLEARANCE = "exit_clearance"
    SAFE_WALKWAY = "safe_walkway"


class NormalizedPoint(BaseModel):
    """Point in normalized [0, 1] image coordinates."""

    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)


class BBox(BaseModel):
    """Pixel-space axis-aligned bounding box [x1, y1, x2, y2]."""

    x1: int = Field(ge=0)
    y1: int = Field(ge=0)
    x2: int = Field(ge=0)
    y2: int = Field(ge=0)

    @model_validator(mode="after")
    def validate_bounds(self) -> "BBox":
        if self.x2 <= self.x1 or self.y2 <= self.y1:
            raise ValueError(f"Invalid bbox coordinates: ({self.x1}, {self.y1}, {self.x2}, {self.y2})")
        return self

    @property
    def width(self) -> int:
        return self.x2 - self.x1

    @property
    def height(self) -> int:
        return self.y2 - self.y1

    @property
    def area(self) -> int:
        return self.width * self.height

    @property
    def center(self) -> tuple[float, float]:
        return ((self.x1 + self.x2) / 2.0, (self.y1 + self.y2) / 2.0)

    def to_list(self) -> list[int]:
        return [self.x1, self.y1, self.x2, self.y2]

    def iou(self, other: "BBox") -> float:
        ix1 = max(self.x1, other.x1)
        iy1 = max(self.y1, other.y1)
        ix2 = min(self.x2, other.x2)
        iy2 = min(self.y2, other.y2)
        if ix2 <= ix1 or iy2 <= iy1:
            return 0.0
        inter = (ix2 - ix1) * (iy2 - iy1)
        union = self.area + other.area - inter
        return inter / union if union > 0 else 0.0


class RegionVisibility(BaseModel):
    """Pixel-verified visibility ratios in [0.0, 1.0]."""

    whole: float = Field(default=1.0, ge=0.0, le=1.0)
    head: float | None = Field(default=None, ge=0.0, le=1.0)
    torso: float | None = Field(default=None, ge=0.0, le=1.0)
    hands: float | None = Field(default=None, ge=0.0, le=1.0)


class FloorZone(BaseModel):
    """Marked floor region (e.g., forklift lane, hazard zone, exit clearance)."""

    zone_id: str
    zone_type: FloorZoneType
    x1: float = Field(ge=0.0, le=1.0)
    y1: float = Field(ge=0.0, le=1.0)
    x2: float = Field(ge=0.0, le=1.0)
    y2: float = Field(ge=0.0, le=1.0)
    bbox: BBox

    def contains_norm(self, pt: NormalizedPoint) -> bool:
        return self.x1 <= pt.x <= self.x2 and self.y1 <= pt.y <= self.y2


class SceneObject(BaseModel):
    """Single physical entity placed in the synthetic industrial scene."""

    object_id: str
    object_class: ObjectClass
    position: NormalizedPoint
    z_index: float
    size_scale: float = Field(default=1.0, gt=0.2, lt=3.0)
    bbox: BBox
    attributes: dict[str, Any] = Field(default_factory=dict)
    region_visibility: RegionVisibility = Field(default_factory=RegionVisibility)
    occluded_by: list[str] = Field(default_factory=list)
    marker_label: str | None = None
    region_bboxes: dict[str, list[int]] = Field(default_factory=dict)


class Relationship(BaseModel):
    """Verified geometric or semantic relationship between two scene entities."""

    subject_id: str
    predicate: str
    object_id: str
    distance_norm: float | None = None


class SceneMetadata(BaseModel):
    """Reproducibility and visual diversity metadata for a generated scene."""

    scene_id: str
    seed: int
    difficulty: DifficultyLevel
    environment: EnvironmentType = EnvironmentType.WAREHOUSE
    lighting: LightingCondition = LightingCondition.NORMAL
    width: int = 1280
    height: int = 720
    camera_angle: str = "elevated_2.5d"
    wall_horizon_y: float = 0.22
    generation_timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    image_filename: str
    visual_hash: str | None = None
    counterfactual_group_id: str | None = None
    counterfactual_variant: str | None = None
    config_snapshot: dict[str, Any] = Field(default_factory=dict)


class SceneRepresentation(BaseModel):
    """Complete structured ground-truth representation of one synthetic scene."""

    metadata: SceneMetadata
    floor_zones: list[FloorZone] = Field(default_factory=list)
    objects: list[SceneObject] = Field(default_factory=list)
    relationships: list[Relationship] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_scene_integrity(self) -> "SceneRepresentation":
        ids = [obj.object_id for obj in self.objects]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate object_id detected in scene objects")

        zone_ids = [z.zone_id for z in self.floor_zones]
        if len(zone_ids) != len(set(zone_ids)):
            raise ValueError("Duplicate zone_id detected in floor_zones")

        w, h = self.metadata.width, self.metadata.height
        for obj in self.objects:
            if obj.bbox.x2 > w or obj.bbox.y2 > h:
                raise ValueError(
                    f"Object {obj.object_id} bbox {obj.bbox.to_list()} exceeds canvas ({w}, {h})"
                )
        return self

    def get_object(self, object_id: str) -> SceneObject | None:
        for obj in self.objects:
            if obj.object_id == object_id:
                return obj
        return None

    def objects_by_class(self, cls: ObjectClass) -> list[SceneObject]:
        return [obj for obj in self.objects if obj.object_class == cls]
