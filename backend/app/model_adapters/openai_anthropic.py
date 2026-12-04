"""Modular OpenAI and Anthropic vision adapters via standard HTTPS REST calls."""

from __future__ import annotations

import base64
import time
from pathlib import Path
import httpx

from app.core.config import get_settings
from app.model_adapters.base import AdapterResponse, VisionModelAdapter


class OpenAIVisionAdapter(VisionModelAdapter):
    """Evaluates OpenAI multimodal models (e.g. gpt-4o, gpt-4.1)."""

    provider_name = "openai"
    is_mock = False

    def __init__(self, model_name: str = "gpt-4o-mini", api_key: str | None = None) -> None:
        super().__init__(model_name)
        self._api_key = api_key or get_settings().openai_api_key
        if not self._api_key:
            raise ValueError("OPENAI_API_KEY is not configured in environment variables.")

    def predict(self, image_path: Path | None, prompt: str, temperature: float = 0.0) -> AdapterResponse:
        content: list[dict] = [{"type": "text", "text": prompt}]
        if image_path is not None:
            b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
            content.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}})
        payload = {
            "model": self.model_name,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "user",
                    "content": content,
                }
            ],
        }
        t0 = time.perf_counter()
        try:
            with httpx.Client(timeout=60.0) as client:
                resp = client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json=payload,
                )
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            resp.raise_for_status()
            data = resp.json()
            text = data["choices"][0]["message"]["content"]
            usage = data.get("usage", {})
            return AdapterResponse(
                raw_text=text,
                latency_ms=latency_ms,
                input_tokens=usage.get("prompt_tokens"),
                output_tokens=usage.get("completion_tokens"),
            )
        except Exception as exc:
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return AdapterResponse(raw_text="", latency_ms=latency_ms, error=f"{type(exc).__name__}: {exc}")


class AnthropicVisionAdapter(VisionModelAdapter):
    """Evaluates Anthropic Claude vision models."""

    provider_name = "anthropic"
    is_mock = False

    def __init__(self, model_name: str = "claude-opus-5-5", api_key: str | None = None) -> None:
        super().__init__(model_name)
        self._api_key = api_key or get_settings().anthropic_api_key
        if not self._api_key:
            raise ValueError("ANTHROPIC_API_KEY is not configured in environment variables.")

    def predict(self, image_path: Path | None, prompt: str, temperature: float = 0.0) -> AdapterResponse:
        content: list[dict] = []
        if image_path is not None:
            b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
            content.append({"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": b64}})
        content.append({"type": "text", "text": prompt})
        # Current Claude models (Opus 5.5, Sonnet 5.5) reject sampling params such as
        # `temperature`, and always think before answering, so the request leaves
        # temperature out and gives room for thinking + the short JSON answer.
        payload = {
            "model": self.model_name,
            "max_tokens": 16000,
            "messages": [
                {
                    "role": "user",
                    "content": content,
                }
            ],
        }
        t0 = time.perf_counter()
        try:
            with httpx.Client(timeout=300.0) as client:
                resp = client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={
                        "x-api-key": self._api_key,
                        "anthropic-version": "2023-06-01",
                    },
                    json=payload,
                )
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            resp.raise_for_status()
            data = resp.json()
            usage = data.get("usage", {})
            if data.get("stop_reason") == "refusal":
                category = (data.get("stop_details") or {}).get("category")
                return AdapterResponse(
                    raw_text="",
                    latency_ms=latency_ms,
                    input_tokens=usage.get("input_tokens"),
                    output_tokens=usage.get("output_tokens"),
                    error=f"refusal: {category}",
                )
            # Responses may start with thinking blocks; the answer is in the text blocks.
            text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
            return AdapterResponse(
                raw_text=text,
                latency_ms=latency_ms,
                input_tokens=usage.get("input_tokens"),
                output_tokens=usage.get("output_tokens"),
            )
        except Exception as exc:
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return AdapterResponse(raw_text="", latency_ms=latency_ms, error=f"{type(exc).__name__}: {exc}")
