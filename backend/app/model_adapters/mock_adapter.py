"""Clearly labeled deterministic Demonstration Mode adapter (never mixed with real runs)."""

from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

from app.model_adapters.base import AdapterResponse, VisionModelAdapter


class MockDemoVisionAdapter(VisionModelAdapter):
    """Deterministic demonstration baseline for UI preview when no API key is used.

    NOTE: Does NOT read scene JSON or ground truth; hashes image bytes + prompt
    to produce deterministic, clearly labeled `is_mock=True` responses.
    """

    provider_name = "mock_demo"
    is_mock = True

    def __init__(self, model_name: str = "demo-baseline-v1") -> None:
        super().__init__(model_name)

    def predict(self, image_path: Path | None, prompt: str, temperature: float = 0.0) -> AdapterResponse:
        image_bytes = image_path.read_bytes()[:2048] if image_path is not None else b""
        digest = hashlib.sha256(image_bytes + prompt.encode("utf-8")).hexdigest()
        rng = random.Random(int(digest[:12], 16))

        if '"Yes" or "No"' in prompt:
            ans = rng.choice(["Yes", "No"])
        elif "single integer" in prompt:
            ans = rng.randint(0, 4)
        elif '"Cannot be determined"' in prompt:
            ans = rng.choice(["Yes", "No", "Cannot be determined"])
        elif '"Left", "Right"' in prompt:
            ans = rng.choice(["Left", "Right"])
        elif '"Forklift", "Storage Rack"' in prompt:
            ans = rng.choice(["Forklift", "Storage Rack", "Pallet", "None"])
        else:
            ans = rng.choice(["A", "B", "C"])

        payload = {
            "answer": ans,
            "reasoning": "[DEMO MODE] Simulated blinded response without external VLM API call.",
        }
        return AdapterResponse(
            raw_text=json.dumps(payload),
            latency_ms=round(rng.uniform(45.0, 120.0), 2),
            input_tokens=320,
            output_tokens=28,
            estimated_cost_usd=0.0,
        )
