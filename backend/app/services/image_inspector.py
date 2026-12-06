"""Inspect a user-uploaded photo with the same safety checks the benchmark measures.

The benchmark asks a vision model one question at a time about synthetic scenes
whose answers are known. Here there is no ground truth: the user brings a real
photo and the model runs one structured audit covering the same eight
categories (counting, PPE attributes, spatial, violations, relationships,
scene infrastructure, occlusion, multi-step). Results are model opinions, not
verified answers, and are labeled that way in the API and UI.

Uploads are letterboxed onto the benchmark's 1280x720 canvas so the dashboard's
existing bounding-box overlay can draw detections without any rescaling.
"""

from __future__ import annotations

import base64
import binascii
import io
import json
import re
import uuid
from typing import Any

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import get_settings
from app.evaluators.runner import get_adapter

CANVAS_W, CANVAS_H = 1280, 720
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
PAD_COLOR = (28, 28, 30)

DETECTION_LABELS = (
    "worker",
    "forklift",
    "pallet",
    "storage_rack",
    "fire_extinguisher",
    "emergency_exit",
    "hazard",
    "other",
)
TRISTATE = ("yes", "no", "cannot_determine")
RISK_LEVELS = ("low", "medium", "high")

# Same eight capability families the benchmark evaluates, phrased for a real photo.
CHECKS: list[tuple[str, str]] = [
    ("object_counting", "How many workers, forklifts and pallets are visible?"),
    ("attribute_recognition", "How many visible workers wear BOTH a hard hat and a high-visibility vest?"),
    ("spatial_reasoning", "Which worker is closest to a forklift or moving vehicle? Answer with the worker id, or 'None'."),
    ("safety_violation_detection", "How many workers are missing a hard hat or a hi-vis vest, and is any emergency exit blocked?"),
    ("object_relationships", "Is any worker standing in a vehicle path or directly next to operating equipment?"),
    ("scene_understanding", "Is a fire extinguisher visible, and is it accessible (not blocked)?"),
    ("occlusion_and_visibility", "Are any workers too occluded to judge their PPE? Say 'Cannot be determined' where it applies."),
    ("multi_step_reasoning", "How many workers who are near a forklift or in a vehicle lane are also missing PPE?"),
]


def _build_prompt() -> str:
    checks = "\n".join(f'  - "{cat}": {q}' for cat, q in CHECKS)
    labels = ", ".join(DETECTION_LABELS)
    return (
        "You are an industrial workplace safety (EHS) inspector reviewing a single photo.\n"
        "Report ONLY what is visually observable. If a detail is hidden or too small to see, "
        "say \"cannot_determine\" rather than guessing. The photo may have dark padding bars; ignore them.\n\n"
        "1. Detect every relevant object. For each give a short id (W1, W2... for workers, F1... for "
        "forklifts, P1... pallets, R1... racks, E1... extinguishers, X1... exits, H1... other hazards), "
        f"a label from: {labels}, and a bounding box \"box_2d\" as [ymin, xmin, ymax, xmax] "
        "normalized to 0-1000 over the full image.\n"
        "   For workers also give \"helmet\", \"vest\" and \"hands_visible\" as yes / no / cannot_determine.\n"
        "2. Answer each of these checks:\n"
        f"{checks}\n"
        "3. List concrete safety violations with a severity of low / medium / high.\n"
        "4. Give an overall risk level (low / medium / high) and a 1-2 sentence summary.\n\n"
        "Respond ONLY with valid JSON in exactly this shape:\n"
        "{\n"
        '  "detections": [{"id": "W1", "label": "worker", "box_2d": [ymin, xmin, ymax, xmax], '
        '"helmet": "yes", "vest": "no", "hands_visible": "yes", "notes": "short note"}],\n'
        '  "counts": {"workers": 0, "forklifts": 0, "pallets": 0, "storage_racks": 0, '
        '"fire_extinguishers": 0, "emergency_exits": 0},\n'
        '  "checks": [{"category": "object_counting", "answer": "short answer", "reasoning": "1 sentence"}],\n'
        '  "violations": [{"type": "missing_ppe", "severity": "high", "description": "...", "object_ids": ["W1"]}],\n'
        '  "overall_risk": "medium",\n'
        '  "summary": "..."\n'
        "}\n"
        "Include one entry in \"checks\" for every category listed above, in the same order."
    )


def _decode_image(image_base64: str) -> Image.Image:
    data = image_base64.strip()
    if data.startswith("data:"):
        data = data.split(",", 1)[-1]
    try:
        raw = base64.b64decode(data, validate=False)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("The uploaded image is not valid base64 data.") from exc
    if not raw:
        raise ValueError("The uploaded image is empty.")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise ValueError("The image is larger than 10 MB. Please upload a smaller photo.")
    try:
        img = Image.open(io.BytesIO(raw))
        img.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("Could not read the file as an image (use JPG, PNG or WebP).") from exc
    img = ImageOps.exif_transpose(img)
    return img.convert("RGB")


def _letterbox(img: Image.Image) -> tuple[Image.Image, list[int]]:
    """Fit the photo inside the 1280x720 canvas; return canvas + content rect [x1,y1,x2,y2]."""
    scale = min(CANVAS_W / img.width, CANVAS_H / img.height)
    w, h = max(1, round(img.width * scale)), max(1, round(img.height * scale))
    resized = img.resize((w, h), Image.LANCZOS)
    canvas = Image.new("RGB", (CANVAS_W, CANVAS_H), PAD_COLOR)
    ox, oy = (CANVAS_W - w) // 2, (CANVAS_H - h) // 2
    canvas.paste(resized, (ox, oy))
    return canvas, [ox, oy, ox + w, oy + h]


def _extract_json(raw_text: str) -> dict[str, Any] | None:
    if not raw_text or not raw_text.strip():
        return None
    text = raw_text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    if fence:
        text = fence.group(1)
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            return None
        try:
            parsed = json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            return None
    return parsed if isinstance(parsed, dict) else None


def _tristate(value: Any) -> str | None:
    if value is None:
        return None
    low = str(value).strip().lower().replace(" ", "_")
    if low in ("yes", "true", "present", "wearing"):
        return "yes"
    if low in ("no", "false", "absent", "missing", "not_wearing"):
        return "no"
    if "determin" in low or low in ("unknown", "unclear", "occluded", "n/a", "na"):
        return "cannot_determine"
    return None


def _to_int(value: Any) -> int:
    try:
        return max(0, int(float(value)))
    except (TypeError, ValueError):
        return 0


def _box_to_pixels(box: Any) -> list[float] | None:
    """Convert [ymin, xmin, ymax, xmax] on a 0-1000 grid to [x1, y1, x2, y2] canvas pixels."""
    if not isinstance(box, (list, tuple)) or len(box) != 4:
        return None
    try:
        ymin, xmin, ymax, xmax = (float(v) for v in box)
    except (TypeError, ValueError):
        return None
    # Some models return 0-1 fractions instead of the 0-1000 grid.
    if max(ymin, xmin, ymax, xmax) <= 1.0:
        ymin, xmin, ymax, xmax = (v * 1000.0 for v in (ymin, xmin, ymax, xmax))
    clamp = lambda v: min(1000.0, max(0.0, v))  # noqa: E731
    ymin, xmin, ymax, xmax = map(clamp, (ymin, xmin, ymax, xmax))
    y1, y2 = sorted((ymin, ymax))
    x1, x2 = sorted((xmin, xmax))
    if x2 - x1 < 1 or y2 - y1 < 1:
        return None
    return [
        round(x1 / 1000.0 * CANVAS_W, 1),
        round(y1 / 1000.0 * CANVAS_H, 1),
        round(x2 / 1000.0 * CANVAS_W, 1),
        round(y2 / 1000.0 * CANVAS_H, 1),
    ]


def normalize_report(parsed: dict[str, Any]) -> dict[str, Any]:
    """Coerce a model's free-form JSON into the stable shape the dashboard renders."""
    detections: list[dict[str, Any]] = []
    for i, d in enumerate(parsed.get("detections") or []):
        if not isinstance(d, dict):
            continue
        label = str(d.get("label") or "other").strip().lower().replace(" ", "_")
        if label not in DETECTION_LABELS:
            label = "other"
        det: dict[str, Any] = {
            "id": str(d.get("id") or f"O{i + 1}")[:12],
            "label": label,
            "box": _box_to_pixels(d.get("box_2d") or d.get("box")),
            "notes": str(d.get("notes") or "")[:300] or None,
        }
        if label == "worker":
            det["helmet"] = _tristate(d.get("helmet"))
            det["vest"] = _tristate(d.get("vest"))
            det["hands_visible"] = _tristate(d.get("hands_visible"))
        detections.append(det)

    counts_raw = parsed.get("counts") if isinstance(parsed.get("counts"), dict) else {}
    count_keys = ("workers", "forklifts", "pallets", "storage_racks", "fire_extinguishers", "emergency_exits")
    label_for_key = {
        "workers": "worker",
        "forklifts": "forklift",
        "pallets": "pallet",
        "storage_racks": "storage_rack",
        "fire_extinguishers": "fire_extinguisher",
        "emergency_exits": "emergency_exit",
    }
    counts = {}
    for key in count_keys:
        detected = sum(1 for d in detections if d["label"] == label_for_key[key])
        counts[key] = _to_int(counts_raw.get(key)) if key in counts_raw else detected

    by_cat: dict[str, dict[str, Any]] = {}
    for c in parsed.get("checks") or []:
        if isinstance(c, dict) and c.get("category"):
            by_cat[str(c["category"]).strip().lower()] = c
    checks = []
    for cat, question in CHECKS:
        c = by_cat.get(cat, {})
        answer = c.get("answer")
        checks.append(
            {
                "category": cat,
                "question": question,
                "answer": str(answer)[:300] if answer is not None else None,
                "reasoning": str(c.get("reasoning") or "")[:500] or None,
            }
        )

    violations = []
    for v in parsed.get("violations") or []:
        if not isinstance(v, dict):
            continue
        sev = str(v.get("severity") or "medium").strip().lower()
        violations.append(
            {
                "type": str(v.get("type") or "violation")[:60],
                "severity": sev if sev in RISK_LEVELS else "medium",
                "description": str(v.get("description") or "")[:500],
                "object_ids": [str(o)[:12] for o in (v.get("object_ids") or []) if o is not None][:20],
            }
        )

    risk = str(parsed.get("overall_risk") or "").strip().lower()
    if risk not in RISK_LEVELS:
        severities = {v["severity"] for v in violations}
        risk = "high" if "high" in severities else "medium" if violations else "low"

    workers = [d for d in detections if d["label"] == "worker"]
    compliant = sum(1 for w in workers if w.get("helmet") == "yes" and w.get("vest") == "yes")
    missing = sum(1 for w in workers if "no" in (w.get("helmet"), w.get("vest")))
    ppe = {
        "workers_detected": len(workers),
        "compliant": compliant,
        "missing_ppe": missing,
        "undetermined": len(workers) - compliant - missing,
    }

    return {
        "summary": str(parsed.get("summary") or "")[:800] or None,
        "overall_risk": risk,
        "counts": counts,
        "ppe": ppe,
        "detections": detections,
        "checks": checks,
        "violations": violations,
    }


def _demo_report() -> dict[str, Any]:
    report = normalize_report({})
    report["overall_risk"] = None  # no model looked at the photo, so no verdict
    report["summary"] = (
        "[DEMO MODE] No vision model was called. Add a GEMINI_API_KEY (or OpenAI / Anthropic key) "
        "and pick that provider to get a real inspection of this photo."
    )
    for c in report["checks"]:
        c["answer"] = "Demo mode"
        c["reasoning"] = "Placeholder: the demo provider does not look at images."
    return report


def inspect_image(image_base64: str, provider: str, model_name: str | None = None) -> dict[str, Any]:
    """Save the upload, run one structured safety audit with the chosen model, return the report."""
    img = _decode_image(image_base64)
    original_size = [img.width, img.height]
    canvas, content_rect = _letterbox(img)

    settings = get_settings()
    upload_dir = settings.data_dir / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    inspection_id = f"insp_{uuid.uuid4().hex[:12]}"
    image_path = upload_dir / f"{inspection_id}.png"
    canvas.save(image_path, format="PNG", optimize=True)

    adapter = get_adapter(provider, model_name)
    base: dict[str, Any] = {
        "inspection_id": inspection_id,
        "image_url": f"/static/datasets/uploads/{image_path.name}",
        "canvas": [CANVAS_W, CANVAS_H],
        "content_rect": content_rect,
        "original_size": original_size,
        "provider": adapter.provider_name,
        "model_name": adapter.model_name,
        "is_mock": adapter.is_mock,
        "latency_ms": None,
        "input_tokens": None,
        "output_tokens": None,
        "estimated_cost_usd": None,
        "error": None,
        "raw_text": None,
    }

    if adapter.is_mock:
        result = {**base, **_demo_report(), "latency_ms": 0.0}
    else:
        resp = adapter.predict(image_path, _build_prompt(), temperature=0.0)
        base.update(
            latency_ms=resp.latency_ms,
            input_tokens=resp.input_tokens,
            output_tokens=resp.output_tokens,
            estimated_cost_usd=resp.estimated_cost_usd,
            raw_text=(resp.raw_text or "")[:20_000] or None,
        )
        if resp.error:
            result = {**base, **normalize_report({}), "error": resp.error, "overall_risk": None}
        else:
            parsed = _extract_json(resp.raw_text)
            if parsed is None:
                result = {
                    **base,
                    **normalize_report({}),
                    "overall_risk": None,
                    "error": "The model reply was not valid JSON. See raw_text.",
                }
            else:
                result = {**base, **normalize_report(parsed)}

    (upload_dir / f"{inspection_id}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result
