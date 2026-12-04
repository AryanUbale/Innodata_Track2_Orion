"""Base adapter interface and standardized blinded prompt builder."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

from app.schemas.task import AnswerType, BenchmarkTask


@dataclass
class AdapterResponse:
    """Standardized response returned by all multimodal model adapters."""

    raw_text: str
    latency_ms: float
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_cost_usd: float | None = None
    error: str | None = None


def _format_rule(task: BenchmarkTask) -> str:
    if task.answer_type == AnswerType.INTEGER:
        format_rule = "The 'answer' field MUST be a single integer (e.g. 0, 1, 2)."
    elif task.answer_type == AnswerType.BOOLEAN:
        format_rule = "The 'answer' field MUST be exactly \"Yes\" or \"No\"."
    elif task.choices:
        opts = ", ".join(f'"{c}"' for c in task.choices)
        format_rule = f"The 'answer' field MUST be one of: {opts}."
    else:
        format_rule = "The 'answer' field MUST be a concise direct string."
    return format_rule


def build_blinded_prompt(task: BenchmarkTask) -> str:
    """Build a consistent, non-leaking evaluation prompt across all providers.

    Notice: No scene_id, difficulty, category, or ground-truth hints are included.
    """
    format_rule = _format_rule(task)
    return (
        "You are inspecting an industrial workplace safety image.\n"
        "Answer the question strictly based on what is visually observable in the image.\n"
        "If a required detail (such as a worker's hands) is hidden behind an obstacle and the "
        "question allows 'Cannot be determined', choose 'Cannot be determined' rather than guessing.\n\n"
        f"Question: {task.question}\n\n"
        "Respond ONLY with valid JSON in this exact format:\n"
        "{\n"
        '  "answer": "<your concise answer>",\n'
        '  "reasoning": "<1-2 sentence visual justification>"\n'
        "}\n"
        f"{format_rule}"
    )


def build_blind_prompt(task: BenchmarkTask) -> str:
    """Text-only prompt for the blind baseline: same question, no image.

    The model is told there is no image and must still commit to its best guess,
    so the run measures how much is answerable from language priors alone.
    """
    return (
        "You are answering a question about an industrial workplace safety image, "
        "but the image is NOT available to you.\n"
        "Give your single best guess based only on the question text and what is typical "
        "for such scenes. You must still choose an answer in the required format.\n\n"
        f"Question: {task.question}\n\n"
        "Respond ONLY with valid JSON in this exact format:\n"
        "{\n"
        '  "answer": "<your concise answer>",\n'
        '  "reasoning": "<1 sentence on why you guessed this>"\n'
        "}\n"
        f"{_format_rule(task)}"
    )


class VisionModelAdapter(ABC):
    """Provider-independent multimodal vision adapter."""

    provider_name: str
    is_mock: bool = False

    def __init__(self, model_name: str) -> None:
        self.model_name = model_name

    @abstractmethod
    def predict(
        self,
        image_path: Path | None,
        prompt: str,
        temperature: float = 0.0,
    ) -> AdapterResponse:
        """Send image + prompt to the model and return standardized response.

        ``image_path=None`` sends the prompt alone (blind baseline).
        """
