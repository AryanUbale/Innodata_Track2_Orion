"""Real-photo validation: does the synthetic benchmark predict real-world performance?

The benchmark's stated limitation is that its scenes are synthetic. This closes the loop:
after the Image Inspector runs a model on a real photo, a person enters the true answers
(how many workers / forklifts / pallets, and for each detected worker whether they really
wear a hard hat and a hi-vis vest). Each photo is scored per benchmark category, and the
per-category accuracy on real photos is compared with the same model's accuracy on the
synthetic benchmark. If the categories a model fails synthetically are the ones it fails
on real photos, the benchmark is measuring something real.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from app.core.config import get_settings
from app.database.db import get_conn
from app.schemas.evaluation import EvalRunSummary

TRUTH = ("yes", "no", "unclear")
COUNT_KEYS = ("workers", "forklifts", "pallets")
_ID_RE = re.compile(r"^insp_[0-9a-f]{12}$")


def load_inspection(inspection_id: str) -> dict[str, Any]:
    if not _ID_RE.match(inspection_id):
        raise ValueError("Invalid inspection id.")
    path = get_settings().data_dir / "uploads" / f"{inspection_id}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    with get_conn() as conn:
        row = conn.execute("SELECT report_json FROM real_labels WHERE inspection_id = ?", (inspection_id,)).fetchone()
    if row is None:
        raise ValueError("Inspection not found (uploads are cleared when the server redeploys). Run it again.")
    return json.loads(row["report_json"])


def score_against_truth(report: dict[str, Any], labels: dict[str, Any]) -> dict[str, Any]:
    """Score one inspection against a person's true answers, item by item, per category."""
    items: list[dict[str, Any]] = []
    true_counts = labels.get("true_counts") or {}
    for key in COUNT_KEYS:
        if key not in true_counts or true_counts[key] is None:
            continue
        truth, pred = int(true_counts[key]), int((report.get("counts") or {}).get(key, 0))
        items.append({"category": "object_counting", "item": f"{key} count", "truth": truth, "predicted": pred, "correct": truth == pred})

    detections = {d["id"]: d for d in report.get("detections") or [] if d.get("label") == "worker"}
    real_workers = 0
    false_positives = 0
    abstentions = 0
    truth_missing_ppe = 0
    pred_missing_ppe = 0
    for w in labels.get("workers") or []:
        det = detections.get(str(w.get("id")))
        if det is None:
            continue
        if w.get("is_worker") is False:
            false_positives += 1
            continue
        real_workers += 1
        pred_missing_ppe += "no" in (det.get("helmet"), det.get("vest"))
        missing = False
        for attr in ("helmet", "vest"):
            truth = str(w.get(attr) or "unclear").lower()
            if truth not in TRUTH:
                truth = "unclear"
            if truth == "no":
                missing = True
            if truth == "unclear":
                continue  # the person can't tell either: not a fair test of the model
            pred = det.get(attr)
            abstentions += pred == "cannot_determine"
            items.append(
                {
                    "category": "attribute_recognition",
                    "item": f"{det['id']} {'hard hat' if attr == 'helmet' else 'hi-vis vest'}",
                    "truth": truth,
                    "predicted": pred,
                    "correct": pred == truth,
                }
            )
        truth_missing_ppe += missing

    if real_workers:
        # Compare over the workers the person labeled, so partial labeling stays fair.
        pred_missing = pred_missing_ppe
        items.append(
            {
                "category": "safety_violation_detection",
                "item": "workers missing PPE",
                "truth": truth_missing_ppe,
                "predicted": pred_missing,
                "correct": truth_missing_ppe == pred_missing,
            }
        )

    true_workers = true_counts.get("workers")
    missed = max(0, int(true_workers) - real_workers) if true_workers is not None else None
    by_cat: dict[str, list[bool]] = defaultdict(list)
    for i in items:
        by_cat[i["category"]].append(i["correct"])
    return {
        "items": items,
        "category_correct": {c: sum(v) for c, v in by_cat.items()},
        "category_total": {c: len(v) for c, v in by_cat.items()},
        "false_positive_workers": false_positives,
        "missed_workers": missed,
        "abstentions": abstentions,
    }


def save_labels(inspection_id: str, labels: dict[str, Any]) -> dict[str, Any]:
    report = load_inspection(inspection_id)
    if report.get("is_mock"):
        raise ValueError("Demo-mode inspections have no model answers to validate. Run a real model first.")
    if report.get("error"):
        raise ValueError("This inspection failed, so there is nothing to validate. Run it again.")
    score = score_against_truth(report, labels)
    with get_conn() as conn:
        conn.execute(
            """INSERT OR REPLACE INTO real_labels
               (inspection_id, provider, model_name, image_url, labels_json, report_json, score_json, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                inspection_id,
                report.get("provider", ""),
                report.get("model_name", ""),
                report.get("image_url"),
                json.dumps(labels),
                json.dumps(report),
                json.dumps(score),
                datetime.now(timezone.utc).isoformat(),
            ),
        )
    return {"inspection_id": inspection_id, **score}


def _synthetic_accuracy(model_name: str) -> dict[str, Any] | None:
    """Per-category accuracy of the same model on the synthetic benchmark (latest clean-image run)."""
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT summary_json FROM eval_runs
               WHERE model_name = ? AND is_mock = 0 AND provider != 'human' AND status = 'completed'
               ORDER BY created_at DESC""",
            (model_name,),
        ).fetchall()
    for r in rows:
        s = EvalRunSummary.model_validate_json(r["summary_json"])
        if not s.config.blind and not s.config.perturbation and s.evaluated_tasks > 0:
            return {
                "run_id": s.config.run_id,
                "overall": s.overall_accuracy,
                "category_accuracy": s.category_accuracy,
                "evaluated_tasks": s.evaluated_tasks,
            }
    return None


def validation_summary() -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM real_labels ORDER BY created_at DESC").fetchall()

    photos = []
    per_model: dict[str, dict[str, Any]] = {}
    for r in rows:
        score = json.loads(r["score_json"])
        photos.append(
            {
                "inspection_id": r["inspection_id"],
                "model_name": r["model_name"],
                "provider": r["provider"],
                "image_url": r["image_url"],
                "created_at": r["created_at"],
                "category_correct": score["category_correct"],
                "category_total": score["category_total"],
                "false_positive_workers": score["false_positive_workers"],
                "missed_workers": score["missed_workers"],
            }
        )
        m = per_model.setdefault(
            r["model_name"],
            {"model_name": r["model_name"], "provider": r["provider"], "photos": 0, "correct": defaultdict(int), "total": defaultdict(int), "false_positive_workers": 0, "missed_workers": 0},
        )
        m["photos"] += 1
        m["false_positive_workers"] += score["false_positive_workers"]
        m["missed_workers"] += score["missed_workers"] or 0
        for c, n in score["category_total"].items():
            m["total"][c] += n
            m["correct"][c] += score["category_correct"].get(c, 0)

    models = []
    for m in per_model.values():
        synth = _synthetic_accuracy(m["model_name"])
        cats = []
        for c in sorted(m["total"]):
            real_acc = m["correct"][c] / m["total"][c] if m["total"][c] else None
            synth_acc = (synth or {}).get("category_accuracy", {}).get(c)
            cats.append(
                {
                    "category": c,
                    "real_correct": m["correct"][c],
                    "real_total": m["total"][c],
                    "real_accuracy": round(real_acc, 4) if real_acc is not None else None,
                    "synthetic_accuracy": synth_acc,
                    "gap": round(real_acc - synth_acc, 4) if real_acc is not None and synth_acc is not None else None,
                }
            )
        total = sum(m["total"].values())
        models.append(
            {
                "model_name": m["model_name"],
                "provider": m["provider"],
                "photos": m["photos"],
                "real_overall": round(sum(m["correct"].values()) / total, 4) if total else None,
                "synthetic_overall": (synth or {}).get("overall"),
                "synthetic_run_id": (synth or {}).get("run_id"),
                "categories": cats,
                "false_positive_workers": m["false_positive_workers"],
                "missed_workers": m["missed_workers"],
            }
        )
    return {"photos": photos, "models": models}


def export_validation_set() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM real_labels ORDER BY created_at").fetchall()
    return [
        {
            "inspection_id": r["inspection_id"],
            "model_name": r["model_name"],
            "labels": json.loads(r["labels_json"]),
            "score": json.loads(r["score_json"]),
            "report": json.loads(r["report_json"]),
            "created_at": r["created_at"],
        }
        for r in rows
    ]
