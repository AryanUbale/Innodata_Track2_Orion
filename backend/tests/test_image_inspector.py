"""Tests for the user-upload image inspector (real photos, no ground truth)."""

from __future__ import annotations

import base64
import io
import json
import sys
import time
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
    assert report["ppe"] == {
        "workers_detected": 3, "compliant": 1, "missing_ppe": 1, "undetermined": 1, "lookalikes": 0, "occluded": 0
    }
    assert [c["category"] for c in report["checks"]] == [c for c, _ in CHECKS]
    assert report["violations"][0]["severity"] == "high"
    assert report["overall_risk"] == "high"


def test_inspect_endpoint_demo_mode_saves_letterboxed_upload(tmp_path: Path, monkeypatch) -> None:
    _isolate(monkeypatch, tmp_path)
    client = TestClient(app)
    res = client.post("/api/inspect/image", json={"image_base64": _png_b64(), "provider": "mock_demo"})
    assert res.status_code == 202, res.text
    job = res.json()
    assert job["kind"] == "inspection" and "image_base64" not in json.dumps(job)
    deadline = time.time() + 30
    while job["status"] not in ("completed", "failed") and time.time() < deadline:
        time.sleep(0.05)
        job = client.get(f"/api/jobs/{job['job_id']}").json()
    assert job["status"] == "completed", job
    body = job["result"]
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
            assert Image.open(image_path).size == (400, 600)  # model sees the photo, not the padded canvas
            return AdapterResponse(raw_text=f"```json\n{json.dumps(reply)}\n```", latency_ms=12.0)

    monkeypatch.setattr(image_inspector, "get_adapter", lambda p, m=None: FakeAdapter())
    out = image_inspector.inspect_image(_png_b64(), provider="gemini")
    assert out["error"] is None
    assert out["ppe"]["missing_ppe"] == 1
    assert out["summary"] == "One worker without PPE."
    # 400x600 photo is pillarboxed to x 400..880 on the canvas; box maps into that area.
    assert out["content_rect"] == [400, 0, 880, 720]
    assert out["detections"][0]["box"] == [448.0, 72.0, 592.0, 648.0]


def test_inspect_rejects_non_image(tmp_path: Path, monkeypatch) -> None:
    _isolate(monkeypatch, tmp_path)
    client = TestClient(app)
    bad = base64.b64encode(b"definitely not an image file").decode()
    res = client.post("/api/inspect/image", json={"image_base64": bad, "provider": "mock_demo"})
    assert res.status_code == 400
    assert "image" in res.json()["detail"].lower()


def test_image_quality_flags_dark_blurry_small_photos() -> None:
    from PIL import ImageFilter

    from app.services.image_inspector import image_quality

    rng_img = Image.effect_noise((800, 600), 80).convert("RGB")
    good = image_quality(rng_img)
    assert good["rating"] == "good" and good["warnings"] == []

    bad = image_quality(Image.new("RGB", (320, 240), (20, 20, 20)).filter(ImageFilter.GaussianBlur(3)))
    assert bad["rating"] == "poor"
    text = " ".join(bad["warnings"]).lower()
    assert "low light" in text and "blurry" in text and "low resolution" in text


def test_robustness_test_compares_clean_and_cctv_answers(tmp_path: Path, monkeypatch) -> None:
    _isolate(monkeypatch, tmp_path)

    def reply(workers: int, risk: str) -> str:
        return json.dumps(
            {
                "detections": [],
                "counts": {"workers": workers, "forklifts": 1},
                "checks": [{"category": "object_counting", "answer": f"{workers} workers, 1 forklift"}],
                "violations": [],
                "overall_risk": risk,
            }
        )

    class FakeAdapter:
        provider_name, model_name, is_mock = "gemini", "fake", False

        def predict(self, image_path, prompt, temperature=0.0):
            degraded = image_path.name.endswith("_cctv_model.png")
            return AdapterResponse(raw_text=reply(2 if degraded else 3, "medium"), latency_ms=5.0)

    monkeypatch.setattr(image_inspector, "get_adapter", lambda p, m=None: FakeAdapter())
    out = image_inspector.inspect_image(_png_b64(), provider="gemini", robustness_test=True)
    rob = out["robustness"]
    assert rob["error"] is None and rob["image_url"].endswith("_cctv.png")
    changed = {i["item"] for i in rob["items"] if i["changed"]}
    assert changed == {"Workers counted", "object_counting"}
    assert rob["stable"] == rob["total"] - 2
    assert out["quality"]["width"] == 400


def test_prompt_spells_out_ppe_lookalike_rules() -> None:
    prompt = image_inspector._build_prompt()
    assert "Knit caps" in prompt and "retroreflective stripes" in prompt
    assert '"visibility"' in prompt and '"ppe_lookalike"' in prompt


def test_extract_json_repairs_trailing_commas() -> None:
    raw = '{"detections": [{"id": "W1", "label": "worker",},], "overall_risk": "low",}'
    parsed = image_inspector._extract_json(raw)
    assert parsed is not None and parsed["detections"][0]["id"] == "W1"


def test_malformed_reply_is_retried_once(tmp_path: Path, monkeypatch) -> None:
    _isolate(monkeypatch, tmp_path)
    calls = {"n": 0}

    class FlakyAdapter:
        provider_name, model_name, is_mock = "gemini", "fake", False

        def predict(self, image_path, prompt, temperature=0.0):
            calls["n"] += 1
            text = '{"detections": [ {"id": "W1" "label"' if calls["n"] == 1 else '{"overall_risk": "low", "summary": "ok"}'
            return AdapterResponse(raw_text=text, latency_ms=1.0)

    monkeypatch.setattr(image_inspector, "get_adapter", lambda p, m=None: FlakyAdapter())
    out = image_inspector.inspect_image(_png_b64(), provider="gemini")
    assert calls["n"] == 2 and out["error"] is None and out["summary"] == "ok"


def test_extract_json_repairs_unquoted_keys():
    from app.services.image_inspector import _extract_json

    raw = """{
  "violations": [
    {
      "severity": "low",
      description: "Pallets: near walkway, blocking it.",
      object_ids: [
        "P4"
      ],
    }
  ],
  "overall_risk": "high"
}"""
    parsed = _extract_json(raw)
    assert parsed is not None
    assert parsed["violations"][0]["description"] == "Pallets: near walkway, blocking it."
    assert parsed["violations"][0]["object_ids"] == ["P4"]
    assert parsed["overall_risk"] == "high"
