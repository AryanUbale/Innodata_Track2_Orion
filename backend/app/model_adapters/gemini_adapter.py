"""Google AI Studio (Gemini) multimodal adapter using the official google-genai SDK."""

from __future__ import annotations

import time
from pathlib import Path
from google import genai
from google.genai import types

from app.core.config import get_settings
from app.model_adapters.base import AdapterResponse, VisionModelAdapter


# Approximate per-1M token pricing (USD) when publicly documented; None if unknown
GEMINI_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "gemini-3.5-flash-lite": (0.10, 0.40),
    "gemini-3.5-flash": (0.15, 0.60),
    "gemini-3.8-flash": (0.15, 0.60),
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.5-pro": (1.25, 10.00),
}


class GeminiVisionAdapter(VisionModelAdapter):
    """Evaluates Google Gemini vision models via Google AI Studio API key."""

    provider_name = "gemini"
    is_mock = False

    def __init__(self, model_name: str = "gemini-3.5-flash-lite", api_key: str | None = None) -> None:
        super().__init__(model_name)
        key = api_key or get_settings().gemini_api_key
        if not key:
            raise ValueError("GEMINI_API_KEY is not configured in environment variables.")
        self._client = genai.Client(api_key=key)

    def _estimate_cost(self, in_tok: int | None, out_tok: int | None) -> float | None:
        if in_tok is None or out_tok is None:
            return None
        for prefix, (in_rate, out_rate) in GEMINI_PRICING_PER_1M.items():
            if self.model_name.startswith(prefix):
                return round((in_tok / 1_000_000) * in_rate + (out_tok / 1_000_000) * out_rate, 6)
        return None

    def predict(self, image_path: Path | None, prompt: str, temperature: float = 0.0) -> AdapterResponse:
        contents: list = [prompt]
        if image_path is not None:
            contents = [types.Part.from_bytes(data=image_path.read_bytes(), mime_type="image/png"), prompt]
        last_err: str | None = None

        for attempt in range(3):
            t0 = time.perf_counter()
            try:
                response = self._client.models.generate_content(
                    model=self.model_name,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        temperature=temperature,
                        response_mime_type="application/json",
                    ),
                )
                latency_ms = (time.perf_counter() - t0) * 1000.0
                usage = getattr(response, "usage_metadata", None)
                in_tok = getattr(usage, "prompt_token_count", None) if usage else None
                out_tok = getattr(usage, "candidates_token_count", None) if usage else None
                text = response.text or ""
                return AdapterResponse(
                    raw_text=text,
                    latency_ms=round(latency_ms, 2),
                    input_tokens=in_tok,
                    output_tokens=out_tok,
                    estimated_cost_usd=self._estimate_cost(in_tok, out_tok),
                )
            except Exception as exc:
                latency_ms = (time.perf_counter() - t0) * 1000.0
                last_err = f"{type(exc).__name__}: {exc}"
                if "429" in last_err or "RESOURCE_EXHAUSTED" in last_err:
                    if "PerDay" in last_err:
                        return AdapterResponse(raw_text="", latency_ms=round(latency_ms, 2), error=last_err)
                    time.sleep(16.0 * (attempt + 1))
                    continue
                if "503" in last_err or "UNAVAILABLE" in last_err:
                    time.sleep(4.0 * (attempt + 1))
                    continue
                return AdapterResponse(raw_text="", latency_ms=round(latency_ms, 2), error=last_err)

        return AdapterResponse(raw_text="", latency_ms=0.0, error=last_err or "Rate limit exceeded")
