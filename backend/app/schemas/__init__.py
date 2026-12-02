"""Pydantic schemas for scenes, tasks, evaluations, and analytics."""

from app.schemas.scene import (
    BBox,
    DifficultyLevel,
    EnvironmentType,
    FloorZone,
    FloorZoneType,
    LightingCondition,
    NormalizedPoint,
    ObjectClass,
    RegionVisibility,
    Relationship,
    SceneMetadata,
    SceneObject,
    SceneRepresentation,
)
from app.schemas.task import (
    AnswerType,
    BenchmarkTask,
    TaskCategory,
    TaskQualityReport,
    ValidationReport,
    ValidationStatus,
)
from app.schemas.evaluation import (
    ErrorCategory,
    EvalRunConfig,
    EvalRunSummary,
    TaskPredictionRecord,
)

__all__ = [
    "AnswerType",
    "BBox",
    "BenchmarkTask",
    "DifficultyLevel",
    "EnvironmentType",
    "ErrorCategory",
    "EvalRunConfig",
    "EvalRunSummary",
    "FloorZone",
    "FloorZoneType",
    "LightingCondition",
    "NormalizedPoint",
    "ObjectClass",
    "RegionVisibility",
    "Relationship",
    "SceneMetadata",
    "SceneObject",
    "SceneRepresentation",
    "TaskCategory",
    "TaskPredictionRecord",
    "TaskQualityReport",
    "ValidationReport",
    "ValidationStatus",
]
