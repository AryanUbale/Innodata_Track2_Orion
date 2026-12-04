"""Model evaluation, error classification, and experiment schemas."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from pydantic import BaseModel, Field

from app.schemas.scene import DifficultyLevel
from app.schemas.task import TaskCategory


class ErrorCategory(str, Enum):
    CORRECT = "correct"
    COUNTING_ERROR = "counting_error"
    MISSED_OBJECT = "missed_object"
    FALSE_OBJECT_ID = "false_object_identification"
    INCORRECT_ATTRIBUTE = "incorrect_attribute"
    SPATIAL_FAILURE = "spatial_reasoning_failure"
    SAFETY_MISCLASSIFICATION = "safety_violation_misclassification"
    OCCLUSION_ERROR = "occlusion_related_error"
    MULTI_STEP_FAILURE = "multi_step_reasoning_failure"
    MALFORMED_OR_UNCERTAIN = "uncertain_or_malformed_answer"
    API_ERROR = "api_error"


class EvalRunConfig(BaseModel):
    """Configuration for a blinded model evaluation run."""

    run_id: str
    dataset_id: str
    provider: str
    model_name: str
    is_mock: bool = False
    categories: list[TaskCategory] | None = None
    difficulties: list[DifficultyLevel] | None = None
    max_tasks: int | None = None
    temperature: float = 0.0
    blind: bool = False  # True = question only, no image (blind baseline run)
    perturbation: str | None = None  # camera-realism stress test (renderers/perturbations.py)
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class TaskPredictionRecord(BaseModel):
    """Single blinded model prediction and scoring outcome."""

    run_id: str
    task_id: str
    scene_id: str
    category: TaskCategory
    difficulty: DifficultyLevel
    question: str
    reference_answer: Any
    raw_response: str
    parsed_answer: Any = None
    confidence_self_reported: str | None = None
    reasoning_summary: str | None = None
    is_correct: bool = False
    score: float = 0.0
    error_category: ErrorCategory = ErrorCategory.CORRECT
    latency_ms: float = 0.0
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_cost_usd: float | None = None
    api_error: str | None = None
    min_evidence_visibility: float = 1.0
    object_count_in_scene: int = 0
    visual_confusers: list[str] = Field(default_factory=list)  # e.g. ["cap", "hivis_shirt"] on evidence objects


class EvalRunSummary(BaseModel):
    """Computed metrics for a completed evaluation run."""

    config: EvalRunConfig
    status: str = "completed"
    total_tasks: int = 0
    evaluated_tasks: int = 0
    failed_api_calls: int = 0
    overall_accuracy: float = 0.0
    ci_95_low: float | None = None
    ci_95_high: float | None = None
    category_accuracy: dict[str, float] = Field(default_factory=dict)
    difficulty_accuracy: dict[str, float] = Field(default_factory=dict)
    accuracy_by_occlusion: dict[str, float] = Field(default_factory=dict)
    accuracy_by_object_count: dict[str, float] = Field(default_factory=dict)
    error_distribution: dict[str, int] = Field(default_factory=dict)
    avg_latency_ms: float = 0.0
    total_cost_usd: float | None = None
    precision_binary: float | None = None
    recall_binary: float | None = None
    f1_binary: float | None = None
    # Non-visual baselines over the same evaluated tasks (see evaluators/baselines.py)
    baselines: dict[str, Any] | None = None
    lift_over_majority: float | None = None
    lift_over_random: float | None = None
    # Accuracy vs a controlled difficulty variable: {variable: [{"bin", "n", "accuracy"}, ...]}
    difficulty_curves: dict[str, list[dict[str, Any]]] = Field(default_factory=dict)
