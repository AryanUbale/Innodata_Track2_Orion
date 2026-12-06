"""Tests for the user-upload image inspector (real photos, no ground truth)."""

from __future__ import annotations

import base64
import io
import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings
from app.main import app
from app.model_adapters.base import AdapterResponse
from app.services import image_inspector
from app.services.image_inspector import CHECKS, normalize_report


def _png_b64(w: int = 400, h: int = 600) -> str:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (200, 180, 40)).save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def _isolate(monkeypatch, tmp_path: Path) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "db_path", tmp_path / "t.db")
    monkeypatch.setattr(settings, "data_dir", tmp_path / "datasets")
    monkeypatch.setattr(settings, "experiments_dir", tmp_path / "experiments")
    settings.ensure_directories()


def test_normalize_report_converts_boxes_and_tallies_ppe() -> None:
    report = normalize_report(
        {
            "detections": [
                {"id": "W1", "label": "worker", "box_2d": [100, 200, 500, 300], "helmet": "yes", "vest": "Yes"},
                {"id": "W2", "label": "Worker", "box_2d": [0, 0, 1000, 1000], "helmet": "no", "vest": "yes"},
                {"id": "W3", "label": "worker", "box_2d": [1, 2], "helmet": "cannot determine", "vest": "yes"},
                {"id": "F1", "label": "forklift", "box_2d": [0.1, 0.1, 0.5, 0.5]},
            ],
            "checks": [{"category": "object_counting", "answer": "3 workers", "reasoning": "seen"}],
            "violations": [{"type": "missing_ppe", "severity": "HIGH", "object_ids": ["W2"]}],
        }
    )
    w1, w2, w3, f1 = report["detections"]
    assert w1["box"] == [256.0, 72.0, 384.0, 360.0]  # [x1,y1,x2,y2] on the 1280x720 canvas
    assert w2["box"] == [0.0, 0.0, 1280.0, 720.0]
    assert w3["box"] is None and w3["helmet"] == "cannot_determine"
    assert f1["box"] == [128.0, 72.0, 640.0, 360.0]  # 0-1 fractions are rescaled
    assert report["counts"]["workers"] == 3 and report["counts"]["forklifts"] == 1
    assert report["ppe"] == {"workers_detected": 3, "compliant": 1, "missing_ppe": 1, "undetermined": 1}
    assert [c["category"] for c in report["checks"]] == [c for c, _ in CHECKS]
    assert report["violations"][0]["severity"] == "high"
    assert report["overall_risk"] == "high"


def test_inspect_endpoint_demo_mode_saves_letterboxed_upload(tmp_path: Path, monkeypatch) -> None:
    _isolate(monkeypatch, tmp_path)
    client = TestClient(app)
    res = client.post("/api/inspect/image", json={"image_base64": _png_b64(), "provider": "mock_demo"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["is_mock"] is True
    assert body["overall_risk"] is None
    assert body["canvas"] == [1280, 720]
    assert body["original_size"] == [400, 600]
    x1, y1, x2, y2 = body["content_rect"]
    assert (y1, y2) == (0, 720) and x2 - x1 == 480  # portrait photo is pillarboxed
    saved = tmp_path / "datasets" / "uploads" / f"{body['inspection_id']}.png"
    assert saved.exists() and Image.open(saved).size == (1280, 720)


def test_inspect_with_live_adapter_parses_fenced_json(tmp_path: Path, monkeypatch) -> None:
    _isolate(monkeypatch, tmp_path)
    reply = {
        "detections": [{"id": "W1", "label": "worker", "box_2d": [100, 100, 900, 400], "helmet": "no", "vest": "no"}],
        "counts": {"workers": 1},
        "checks": [],
        "violations": [{"type": "missing_ppe", "severity": "medium", "description": "No helmet"}],
        "overall_risk": "medium",
        "summary": "One worker without PPE.",
    }

    class FakeAdapter:
        provider_name, model_name, is_mock = "gemini", "fake", False

        def predict(self, image_path, prompt, temperature=0.0):
            assert image_path.exists() and "box_2d" in prompt
            return AdapterResponse(raw_text=f"```json\n{json.dumps(reply)}\n```", latency_ms=12.0)

    monkeypatch.setattr(image_inspector, "get_adapter", lambda p, m=None: FakeAdapter())
    out = image_inspector.inspect_image(_png_b64(), provider="gemini")
    assert out["error"] is None
    assert out["ppe"]["missing_ppe"] == 1
    assert out["summary"] == "One worker without PPE."
    assert out["detections"][0]["box"] == [128.0, 72.0, 512.0, 648.0]


def test_inspect_rejects_non_image(tmp_path: Path, monkeypatch) -> None:
    _isolate(monkeypatch, tmp_path)
    client = TestClient(app)
    bad = base64.b64encode(b"definitely not an image file").decode()
    res = client.post("/api/inspect/image", json={"image_base64": bad, "provider": "mock_demo"})
    assert res.status_code == 400
    assert "image" in res.json()["detail"].lower()
