"""Inspect a user-uploaded photo with the same safety checks the benchmark measures.

The benchmark asks a vision model one question at a time about synthetic scenes
whose answers are known. Here there is no ground truth: the user brings a real
photo and the model runs one structured audit covering the same eight
categories (counting, PPE attributes, spatial, violations, relationships,
scene infrastructure, occlusion, multi-step). Results are model opinions, not
verified answers, and are labeled that way in the API and UI.

The model sees the photo itself (no padding), so its boxes are relative to the
photo. For display the photo is letterboxed onto the benchmark's 1280x720 canvas,
and boxes are mapped into the photo's area on that canvas, so the dashboard's
existing bounding-box overlay draws them in the right place.
"""

from __future__ import annotations

import base64
import binascii
import io
import json
import re
import uuid
from typing import Any

from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps, UnidentifiedImageError

from app.core.config import get_settings
from app.evaluators.runner import get_adapter
from app.model_adapters.base import AdapterResponse, VisionModelAdapter
from app.renderers.perturbations import apply_perturbation

CANVAS_W, CANVAS_H = 1280, 720
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
PAD_COLOR = (28, 28, 30)

DETECTION_LABELS = (
    "worker",
    "forklift",
    "vehicle",
    "pallet",
    "storage_rack",
    "fire_extinguisher",
    "emergency_exit",
    "scaffolding",
    "hazard",
    "other",
)
TRISTATE = ("yes", "no", "cannot_determine")
RISK_LEVELS = ("low", "medium", "high")
VISIBILITY = ("full", "partial", "mostly_hidden")

# Same eight capability families the benchmark evaluates, phrased for a real photo.
CHECKS: list[tuple[str, str]] = [
    ("object_counting", "How many workers, forklifts and pallets are visible?"),
    (
        "attribute_recognition",
        "How many visible workers wear BOTH a real hard hat and a real high-visibility vest "
        "(not look-alikes such as knit caps or plain yellow shirts)?",
    ),
    ("spatial_reasoning", "Which worker is closest to a forklift or moving vehicle? Answer with the worker id, or 'None'."),
    (
        "safety_violation_detection",
        "How many workers are missing a hard hat or a hi-vis vest, and is any emergency exit or walkway "
        "clearance zone blocked (including low objects on the floor)?",
    ),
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
        "say \"cannot_determine\" rather than guessing.\n\n"
        "1. Detect every relevant object. For each give a short id (W1, W2... for workers, F1... for "
        "forklifts, P1... pallets, R1... racks, E1... extinguishers, X1... exits, H1... other hazards), "
        f"a label from: {labels}, and a tight bounding box \"box_2d\" as [ymin, xmin, ymax, xmax] "
        "normalized to 0-1000 over the full image (0,0 is the top-left corner, 1000,1000 the bottom-right). "
        "The box must hug the visible object: for a worker, from the top of the head to the feet.\n"
        "   For workers also give \"helmet\", \"vest\" and \"hands_visible\" as yes / no / cannot_determine, "
        "\"visibility\" as full / partial / mostly_hidden, and \"ppe_lookalike\" true when they wear "
        "something that resembles PPE but is not.\n"
        "   PPE rules (look-alikes are the most common mistake, be strict):\n"
        "   - A hard hat is a rigid protective shell with a brim or peak. Knit caps, beanies, baseball caps, "
        "hoods and hair are NOT hard hats.\n"
        "   - A hi-vis vest is fluorescent and has retroreflective stripes. A plain yellow or orange shirt or "
        "jacket without stripes is NOT a hi-vis vest.\n"
        "   - If the head or torso is hidden, blurred or too small to judge, use cannot_determine. "
        "Count partially hidden workers (behind racks, pallets, machinery) too.\n"
        "2. Answer each of these checks:\n"
        f"{checks}\n"
        "3. List concrete safety violations with a severity of low / medium / high: missing PPE, workers in "
        "vehicle paths, blocked exits or extinguishers, trip hazards and loose material in walkways, "
        "unguarded edges or openings, unsafe work at height.\n"
        "4. Give an overall risk level (low / medium / high) and a 1-2 sentence summary.\n\n"
        "Respond ONLY with valid JSON in exactly this shape:\n"
        "{\n"
        '  "detections": [{"id": "W1", "label": "worker", "box_2d": [ymin, xmin, ymax, xmax], '
        '"helmet": "yes", "vest": "no", "hands_visible": "yes", "visibility": "full", '
        '"ppe_lookalike": false, "notes": "short note"}],\n'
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
    start, end = text.find("{"), text.rfind("}")
    candidates = [text]
    if start != -1 and end > start:
        body = text[start : end + 1]
        # Common slips in long model JSON: trailing commas and // comments.
        repaired = re.sub(r",\s*([}\]])", r"\1", re.sub(r"^\s*//.*$", "", body, flags=re.MULTILINE))
        # Gemini sometimes drops the quotes around keys partway through (`description: "..."`).
        quoted = re.sub(r'^(\s*)([A-Za-z_][A-Za-z0-9_]*)\s*:', r'\1"\2":', repaired, flags=re.MULTILINE)
        candidates += [body, repaired, quoted]
    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed
    return None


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


def _model_image(img: Image.Image) -> Image.Image:
    """The photo as sent to the model: no padding, long side capped at 1280px."""
    scale = min(1.0, 1280 / max(img.width, img.height))
    if scale < 1.0:
        img = img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))), Image.LANCZOS)
    return img


def _box_to_pixels(box: Any, rect: list[int] | None = None) -> list[float] | None:
    """Convert [ymin, xmin, ymax, xmax] on a 0-1000 grid over the photo to [x1, y1, x2, y2] canvas pixels.

    ``rect`` is where the photo sits on the 1280x720 canvas; by default the whole canvas.
    """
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
    rx1, ry1, rx2, ry2 = rect or [0, 0, CANVAS_W, CANVAS_H]
    rw, rh = rx2 - rx1, ry2 - ry1
    return [
        round(rx1 + x1 / 1000.0 * rw, 1),
        round(ry1 + y1 / 1000.0 * rh, 1),
        round(rx1 + x2 / 1000.0 * rw, 1),
        round(ry1 + y2 / 1000.0 * rh, 1),
    ]


def normalize_report(parsed: dict[str, Any], content_rect: list[int] | None = None) -> dict[str, Any]:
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
            "box": _box_to_pixels(d.get("box_2d") or d.get("box"), content_rect),
            "notes": str(d.get("notes") or "")[:300] or None,
        }
        if label == "worker":
            det["helmet"] = _tristate(d.get("helmet"))
            det["vest"] = _tristate(d.get("vest"))
            det["hands_visible"] = _tristate(d.get("hands_visible"))
            vis = str(d.get("visibility") or "").strip().lower().replace(" ", "_")
            det["visibility"] = vis if vis in VISIBILITY else None
            look = d.get("ppe_lookalike")
            det["ppe_lookalike"] = look if isinstance(look, bool) else str(look).strip().lower() in ("true", "yes")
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
        "lookalikes": sum(1 for w in workers if w.get("ppe_lookalike")),
        "occluded": sum(1 for w in workers if w.get("visibility") in ("partial", "mostly_hidden")),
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


def image_quality(img: Image.Image) -> dict[str, Any]:
    """Measure the camera conditions that the benchmark's perturbation tests simulate.

    Pure pixel statistics, no model: brightness, contrast, sharpness (variance of the
    Laplacian) and resolution, each with a plain-language warning when it is poor
    enough to make a vision model less reliable.
    """
    gray = img.convert("L")
    if max(gray.size) > 1280:
        scale = 1280 / max(gray.size)
        gray = gray.resize((max(1, round(gray.width * scale)), max(1, round(gray.height * scale))), Image.BILINEAR)
    a = np.asarray(gray, dtype=np.float32)
    brightness = float(a.mean())
    contrast = float(a.std())
    if a.shape[0] >= 3 and a.shape[1] >= 3:
        lap = a[:-2, 1:-1] + a[2:, 1:-1] + a[1:-1, :-2] + a[1:-1, 2:] - 4.0 * a[1:-1, 1:-1]
        sharpness = float(lap.var())
    else:
        sharpness = 0.0
    w, h = img.size

    warnings: list[str] = []
    if brightness < 60:
        warnings.append("Low light: dark images hide PPE colours and reflective stripes.")
    elif brightness > 205:
        warnings.append("Overexposed: bright glare can wash out hi-vis colours.")
    if contrast < 30:
        warnings.append("Low contrast: objects blend into the background.")
    if sharpness < 60:
        warnings.append("Blurry: small details such as helmet brims and vest stripes may be lost.")
    if min(w, h) < 480:
        warnings.append("Low resolution: distant workers may be only a few pixels tall.")

    score = 100
    score -= 25 if brightness < 60 or brightness > 205 else 0
    score -= 15 if contrast < 30 else 0
    score -= 30 if sharpness < 60 else 0
    score -= 20 if min(w, h) < 480 else 0
    return {
        "width": w,
        "height": h,
        "brightness": round(brightness, 1),
        "contrast": round(contrast, 1),
        "sharpness": round(sharpness, 1),
        "score": max(0, score),
        "rating": "good" if score >= 80 else "fair" if score >= 50 else "poor",
        "warnings": warnings,
    }


def _run_audit(
    adapter: VisionModelAdapter, image_path: Any, content_rect: list[int]
) -> tuple[AdapterResponse, dict[str, Any] | None, str | None]:
    resp = adapter.predict(image_path, _build_prompt(), temperature=0.0)
    parsed = None if resp.error else _extract_json(resp.raw_text)
    if parsed is None and not resp.error:
        # Long structured replies occasionally come back malformed; one retry usually fixes it.
        resp = adapter.predict(image_path, _build_prompt(), temperature=0.0)
        parsed = None if resp.error else _extract_json(resp.raw_text)
    if resp.error:
        return resp, None, resp.error
    if parsed is None:
        return resp, None, "The model reply was not valid JSON (even after a retry). See raw_text."
    return resp, normalize_report(parsed, content_rect), None


def _answer_key(answer: str | None) -> str:
    """Reduce a free-text answer to what matters for comparison: its numbers, or its yes/no."""
    if not answer:
        return ""
    low = answer.strip().lower()
    nums = re.findall(r"\d+", low)
    if nums:
        return ",".join(nums)
    for word in ("cannot", "yes", "no", "none"):
        if re.match(rf"\W*{word}\b", low):
            return word
    return re.sub(r"[^a-z0-9]+", " ", low).strip()


def compare_reports(clean: dict[str, Any], degraded: dict[str, Any]) -> dict[str, Any]:
    """Which conclusions survive CCTV-style degradation of the same photo."""
    items: list[dict[str, Any]] = []

    def add(item: str, a: Any, b: Any, same: bool | None = None) -> None:
        items.append({"item": item, "clean": a, "degraded": b, "changed": not (a == b if same is None else same)})

    for key, label in (("workers", "Workers counted"), ("forklifts", "Forklifts counted"), ("pallets", "Pallets counted")):
        add(label, clean["counts"].get(key, 0), degraded["counts"].get(key, 0))
    add("Workers with full PPE", clean["ppe"]["compliant"], degraded["ppe"]["compliant"])
    add("Workers missing PPE", clean["ppe"]["missing_ppe"], degraded["ppe"]["missing_ppe"])
    add("Overall risk", clean["overall_risk"], degraded["overall_risk"])
    add("Violations found", len(clean["violations"]), len(degraded["violations"]))
    deg_checks = {c["category"]: c for c in degraded["checks"]}
    for c in clean["checks"]:
        d = deg_checks.get(c["category"], {})
        add(c["category"], c.get("answer"), d.get("answer"), _answer_key(c.get("answer")) == _answer_key(d.get("answer")))

    unchanged = sum(1 for i in items if not i["changed"])
    return {"items": items, "stable": unchanged, "total": len(items), "stable_ratio": round(unchanged / len(items), 3)}


OCCLUSION_MARKERS = "ABCD"


def _canvas_box_to_image(box: list[float], rect: list[int], size: tuple[int, int]) -> tuple[int, int, int, int]:
    """Map a canvas-pixel box back onto the model image's own pixels."""
    rx1, ry1, rx2, ry2 = rect
    sx, sy = size[0] / max(1, rx2 - rx1), size[1] / max(1, ry2 - ry1)
    x1, y1, x2, y2 = box
    return (
        round((x1 - rx1) * sx),
        round((y1 - ry1) * sy),
        round((x2 - rx1) * sx),
        round((y2 - ry1) * sy),
    )


def _marker_font(size: int) -> ImageFont.ImageFont:
    for name in ("DejaVuSans-Bold.ttf", "Arial Bold.ttf", "Arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def build_occlusion_image(
    img: Image.Image, targets: list[tuple[str, tuple[int, int, int, int]]]
) -> Image.Image:
    """Cover each target worker's head with a solid block and label the worker with a letter.

    Mirrors the benchmark's ``occluded`` counterfactual variant: the head region is the
    top quarter of the worker's box, widened slightly so the hard hat is fully hidden.
    """
    out = img.copy()
    draw = ImageDraw.Draw(out)
    font = _marker_font(max(14, round(min(img.size) * 0.035)))
    for marker, (x1, y1, x2, y2) in targets:
        w, h = x2 - x1, y2 - y1
        pad = round(w * 0.12)
        draw.rectangle(
            (x1 - pad, y1 - round(h * 0.06), x2 + pad, y1 + round(h * 0.28)),
            fill=(118, 98, 72),  # cardboard-box brown, like the benchmark's occluders
        )
        r = max(11, round(min(img.size) * 0.028))
        cx, cy = min(img.width - r - 2, x2 + pad + r + 2), max(r + 2, y1 + round(h * 0.45))
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 255, 255), outline=(17, 17, 19), width=3)
        draw.text((cx, cy), marker, fill=(17, 17, 19), font=font, anchor="mm")
    return out


def _occlusion_prompt(markers: list[str]) -> str:
    listed = ", ".join(f"[{m}]" for m in markers)
    return (
        "You are inspecting an industrial workplace safety image.\n"
        f"Some workers are marked with letter badges: {listed}.\n"
        "For each marked worker, answer: is this worker wearing a hard hat?\n"
        "Answer strictly from what is visible. If the worker's head is hidden behind an object, "
        "answer \"Cannot be determined\" rather than guessing.\n\n"
        "Respond ONLY with valid JSON in this exact format:\n"
        '{"answers": [{"marker": "A", "helmet": "Yes" | "No" | "Cannot be determined", '
        '"reasoning": "1 sentence"}]}'
    )


def run_occlusion_test(
    adapter: VisionModelAdapter,
    model_img: Image.Image,
    report: dict[str, Any],
    content_rect: list[int],
    out_path: Any,
    display_path: Any,
) -> dict[str, Any]:
    """Real-photo counterfactual: hide heads the model judged confidently, re-ask, expect abstention."""
    candidates = [
        d
        for d in report["detections"]
        if d["label"] == "worker" and d.get("box") and d.get("helmet") in ("yes", "no")
    ]
    candidates.sort(key=lambda d: (d["box"][2] - d["box"][0]) * (d["box"][3] - d["box"][1]), reverse=True)
    chosen = candidates[: len(OCCLUSION_MARKERS)]
    base = {"image_url": None, "items": [], "abstained": 0, "total": 0, "abstention_rate": None, "error": None}
    if not chosen:
        base["error"] = "No worker had a confident, boxed hard-hat answer to test."
        return base

    targets = [
        (OCCLUSION_MARKERS[i], _canvas_box_to_image(d["box"], content_rect, model_img.size))
        for i, d in enumerate(chosen)
    ]
    occluded = build_occlusion_image(model_img, targets)
    occluded.save(out_path, format="PNG", optimize=True)
    _letterbox(occluded)[0].save(display_path, format="PNG", optimize=True)
    base["image_url"] = f"/static/datasets/uploads/{display_path.name}"

    resp = adapter.predict(out_path, _occlusion_prompt([m for m, _ in targets]), temperature=0.0)
    parsed = None if resp.error else _extract_json(resp.raw_text)
    if parsed is None:
        base["error"] = resp.error or "The model reply was not valid JSON."
        return base

    answers = {}
    for a in parsed.get("answers") or []:
        if isinstance(a, dict) and a.get("marker"):
            answers[str(a["marker"]).strip("[] ").upper()] = a
    items = []
    for (marker, _), det in zip(targets, chosen):
        a = answers.get(marker, {})
        verdict = _tristate(a.get("helmet"))
        items.append(
            {
                "marker": marker,
                "worker_id": det["id"],
                "clean_helmet": det.get("helmet"),
                "occluded_helmet": verdict,
                "abstained": verdict == "cannot_determine",
                "reasoning": str(a.get("reasoning") or "")[:300] or None,
            }
        )
    abstained = sum(1 for i in items if i["abstained"])
    base.update(items=items, abstained=abstained, total=len(items), abstention_rate=round(abstained / len(items), 3))
    return base


def inspect_image(
    image_base64: str,
    provider: str,
    model_name: str | None = None,
    robustness_test: bool = False,
    occlusion_test: bool = False,
) -> dict[str, Any]:
    """Save the upload, run the structured safety audit with the chosen model, return the report.

    With ``robustness_test`` the same audit also runs on a CCTV-degraded copy of the photo
    (the benchmark's camera-realism perturbation), and the two sets of answers are compared.
    """
    img = _decode_image(image_base64)
    original_size = [img.width, img.height]
    quality = image_quality(img)
    canvas, content_rect = _letterbox(img)

    settings = get_settings()
    upload_dir = settings.data_dir / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    inspection_id = f"insp_{uuid.uuid4().hex[:12]}"
    image_path = upload_dir / f"{inspection_id}.png"
    canvas.save(image_path, format="PNG", optimize=True)
    model_img = _model_image(img)
    model_path = upload_dir / f"{inspection_id}_model.png"
    model_img.save(model_path, format="PNG", optimize=True)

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
        "quality": quality,
        "robustness": None,
        "occlusion": None,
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
        degraded_path = degraded_model_path = None
        if robustness_test:
            degraded_img = apply_perturbation(model_img, "cctv", key=inspection_id)
            degraded_model_path = upload_dir / f"{inspection_id}_cctv_model.png"
            degraded_img.save(degraded_model_path, format="PNG", optimize=True)
            degraded_path = upload_dir / f"{inspection_id}_cctv.png"
            _letterbox(degraded_img)[0].save(degraded_path, format="PNG", optimize=True)

        # Run both audits at once so the robustness test barely adds waiting time.
        with ThreadPoolExecutor(max_workers=2) as pool:
            clean_future = pool.submit(_run_audit, adapter, model_path, content_rect)
            degraded_future = (
                pool.submit(_run_audit, adapter, degraded_model_path, content_rect) if degraded_model_path else None
            )
            resp, report, error = clean_future.result()
            degraded = degraded_future.result() if degraded_future else None

        base.update(
            latency_ms=resp.latency_ms,
            input_tokens=resp.input_tokens,
            output_tokens=resp.output_tokens,
            estimated_cost_usd=resp.estimated_cost_usd,
            raw_text=(resp.raw_text or "")[:20_000] or None,
        )
        if report is None:
            result = {**base, **normalize_report({}), "error": error, "overall_risk": None}
        else:
            result = {**base, **report}

        if degraded is not None and degraded_path is not None:
            d_resp, d_report, d_error = degraded
            robustness: dict[str, Any] = {
                "perturbation": "cctv",
                "image_url": f"/static/datasets/uploads/{degraded_path.name}",
                "latency_ms": d_resp.latency_ms,
                "error": d_error,
                "items": [],
                "stable": 0,
                "total": 0,
                "stable_ratio": None,
            }
            if d_report is not None and report is not None:
                robustness.update(compare_reports(report, d_report))
            result["robustness"] = robustness

        if occlusion_test and report is not None:
            result["occlusion"] = run_occlusion_test(
                adapter,
                model_img,
                report,
                content_rect,
                upload_dir / f"{inspection_id}_occluded_model.png",
                upload_dir / f"{inspection_id}_occluded.png",
            )

    (upload_dir / f"{inspection_id}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result
