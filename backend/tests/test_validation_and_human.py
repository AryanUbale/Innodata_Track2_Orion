"""Tests for the occlusion counterfactual, real-photo validation and human baseline."""

from __future__ import annotations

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
from app.services.dataset_factory import build_dataset
from app.services.human_baseline import sample_tasks_for_humans
from app.services.real_validation import score_against_truth
from tests.test_image_inspector import _png_b64


def _isolate(monkeypatch, tmp_path: Path) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "db_path", tmp_path / "t.db")
    monkeypatch.setattr(settings, "data_dir", tmp_path / "datasets")
    monkeypatch.setattr(settings, "experiments_dir", tmp_path / "experiments")
    settings.ensure_directories()


AUDIT = {
    "detections": [
        {"id": "W1", "label": "worker", "box_2d": [100, 100, 900, 300], "helmet": "yes", "vest": "yes"},
        {"id": "W2", "label": "worker", "box_2d": [100, 500, 900, 700], "helmet": "no", "vest": "no"},
        {"id": "W3", "label": "worker", "box_2d": [100, 800, 500, 900], "helmet": "cannot_determine", "vest": "yes"},
    ],
    "counts": {"workers": 3, "forklifts": 0, "pallets": 1},
    "violations": [],
    "overall_risk": "medium",
}


class FakeAdapter:
    provider_name, model_name, is_mock = "gemini", "fake-model", False

    def __init__(self) -> None:
        self.occlusion_images: list[Path] = []

    def predict(self, image_path, prompt, temperature=0.0):
        if "letter badges" in prompt:
            self.occlusion_images.append(image_path)
            assert "[A]" in prompt and "[B]" in prompt and "[C]" not in prompt
            reply = {"answers": [{"marker": "A", "helmet": "Cannot be determined"}, {"marker": "B", "helmet": "No"}]}
            return AdapterResponse(raw_text=json.dumps(reply), latency_ms=1.0)
        return AdapterResponse(raw_text=json.dumps(AUDIT), latency_ms=1.0)


def test_occlusion_test_hides_confident_heads_and_scores_abstention(tmp_path: Path, monkeypatch) -> None:
    _isolate(monkeypatch, tmp_path)
    fake = FakeAdapter()
    monkeypatch.setattr(image_inspector, "get_adapter", lambda p, m=None: fake)
    out = image_inspector.inspect_image(_png_b64(800, 600), provider="gemini", occlusion_test=True)
    occ = out["occlusion"]
    assert occ["error"] is None
    # W3 had no confident helmet answer, so only W1 and W2 are tested (largest first).
    assert [(i["marker"], i["worker_id"]) for i in occ["items"]] == [("A", "W1"), ("B", "W2")]
    assert occ["abstained"] == 1 and occ["total"] == 2 and occ["abstention_rate"] == 0.5
    model_img = Image.open(fake.occlusion_images[0])
    assert model_img.size == (800, 600)
    # The top of W1's head region (x 80..240, y 60..) is painted with the occluder colour.
    assert model_img.getpixel((160, 70)) == (118, 98, 72)
    assert occ["image_url"].endswith("_occluded.png")


def test_real_validation_scoring_per_category() -> None:
    report = image_inspector.normalize_report(AUDIT)
    labels = {
        "true_counts": {"workers": 4, "forklifts": 0, "pallets": 2},
        "workers": [
            {"id": "W1", "is_worker": True, "helmet": "yes", "vest": "no"},
            {"id": "W2", "is_worker": True, "helmet": "no", "vest": "no"},
            {"id": "W3", "is_worker": False},
        ],
    }
    score = score_against_truth(report, labels)
    assert score["category_total"] == {"object_counting": 3, "attribute_recognition": 4, "safety_violation_detection": 1}
    assert score["category_correct"] == {"object_counting": 1, "attribute_recognition": 3, "safety_violation_detection": 0}
    assert score["false_positive_workers"] == 1 and score["missed_workers"] == 2


def test_real_validation_api_compares_with_synthetic(tmp_path: Path, monkeypatch) -> None:
    _isolate(monkeypatch, tmp_path)
    monkeypatch.setattr(image_inspector, "get_adapter", lambda p, m=None: FakeAdapter())
    out = image_inspector.inspect_image(_png_b64(), provider="gemini")
    client = TestClient(app)
    res = client.post(
        f"/api/validation/real/{out['inspection_id']}/labels",
        json={"true_counts": {"workers": 3, "forklifts": 0, "pallets": 1}, "workers": [{"id": "W1", "helmet": "yes", "vest": "yes"}]},
    )
    assert res.status_code == 200, res.text
    summary = client.get("/api/validation/real").json()
    assert len(summary["photos"]) == 1
    model = summary["models"][0]
    assert model["model_name"] == "fake-model" and model["real_overall"] == 1.0
    assert model["synthetic_overall"] is None  # no synthetic run for this model yet
    assert client.post("/api/validation/real/../labels", json={}).status_code in (400, 404, 405)
    assert client.get("/api/validation/real/export").json()[0]["labels"]["workers"][0]["id"] == "W1"


def test_human_baseline_round_trip(tmp_path: Path, monkeypatch) -> None:
    _isolate(monkeypatch, tmp_path)
    build_dataset("human_ds", "Human DS", scenes_per_difficulty=1, counterfactual_groups=0, base_seed=11)
    items = sample_tasks_for_humans("human_ds", n=6)
    assert len(items) == 6 and all("reference_answer" not in i for i in items)

    client = TestClient(app)
    assert client.get("/api/human/tasks", params={"dataset_id": "human_ds", "n": 6}).json()["items"] == items

    from app.evaluators.baselines import load_accepted_tasks

    truth = {t.task_id: t.reference_answer for t in load_accepted_tasks("human_ds")}
    answers = [{"task_id": i["task_id"], "answer": str(truth[i["task_id"]])} for i in items]
    answers[0]["answer"] = "definitely wrong"
    res = client.post("/api/human/runs", json={"dataset_id": "human_ds", "annotator": "Alice B", "answers": answers})
    assert res.status_code == 200, res.text
    summary = res.json()
    assert summary["config"]["provider"] == "human" and summary["config"]["model_name"] == "human-Alice-B"
    assert summary["evaluated_tasks"] == 6
    assert abs(summary["overall_accuracy"] - 5 / 6) < 1e-3
    runs = client.get("/api/evaluations").json()
    assert any(r["config"]["provider"] == "human" for r in runs)
    insights = client.get("/api/analytics/insights").json()
    assert "human-Alice-B" not in json.dumps(insights)
