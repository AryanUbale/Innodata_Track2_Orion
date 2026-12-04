"""Benchmark task and independent validation schemas."""

from __future__ import annotations

from enum import Enum
from typing import Any
from pydantic import BaseModel, Field

from app.schemas.scene import DifficultyLevel


class TaskCategory(str, Enum):
    OBJECT_COUNTING = "object_counting"
    ATTRIBUTE_RECOGNITION = "attribute_recognition"
    SPATIAL_REASONING = "spatial_reasoning"
    SAFETY_VIOLATION_DETECTION = "safety_violation_detection"
    OBJECT_RELATIONSHIPS = "object_relationships"
    SCENE_UNDERSTANDING = "scene_understanding"
    OCCLUSION_AND_VISIBILITY = "occlusion_and_visibility"
    MULTI_STEP_REASONING = "multi_step_reasoning"


class AnswerType(str, Enum):
    INTEGER = "integer"
    BOOLEAN = "boolean"
    CHOICE = "choice"
    STRING = "string"


class ValidationStatus(str, Enum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"


class ValidationReport(BaseModel):
    """Independent validation outcome for a generated visual task."""

    status: ValidationStatus = ValidationStatus.PENDING
    checks_passed: list[str] = Field(default_factory=list)
    rejection_reasons: list[str] = Field(default_factory=list)
    independent_answer: Any = None


class BenchmarkTask(BaseModel):
    """Single visual question-answering task derived from a scene."""

    task_id: str
    scene_id: str
    image_filename: str
    category: TaskCategory
    difficulty: DifficultyLevel
    question: str
    answer_type: AnswerType
    choices: list[str] | None = None
    reference_answer: Any
    accepted_variants: list[str] = Field(default_factory=list)
    evidence_object_ids: list[str] = Field(default_factory=list)
    evidence_bboxes: list[list[int]] = Field(default_factory=list)
    evaluation_method: str = "exact_normalized"
    requires_markers: bool = False
    is_counterfactual: bool = False
    counterfactual_group_id: str | None = None
    counterfactual_variant: str | None = None
    metadata_hints: dict[str, Any] = Field(default_factory=dict)
    validation: ValidationReport = Field(default_factory=ValidationReport)


class TaskQualityReport(BaseModel):
    """Aggregate quality statistics across generated and validated tasks."""

    dataset_id: str
    total_scenes: int
    total_generated_tasks: int
    accepted_tasks: int
    rejected_tasks: int
    acceptance_rate: float
    rejection_reasons: dict[str, int] = Field(default_factory=dict)
    category_distribution: dict[str, int] = Field(default_factory=dict)
    difficulty_distribution: dict[str, int] = Field(default_factory=dict)
    # Tasks removed to stop answer priors (see services/answer_balance.py)
    balance_downsampled: int = 0
    answer_balance: dict[str, Any] = Field(default_factory=dict)
