"""Camera-realism stress tests: degrade benchmark images the way real CCTV does.

The synthetic scenes are clean. Real safety cameras are not: footage is blurred,
heavily compressed, noisy, dark, and low resolution. Evaluating the *same tasks*
on degraded copies of the images measures how quickly a model's visual
understanding collapses as image quality drops, a question about real-world
deployment that clean renders alone can't answer.

The reference answers do not change: every degradation keeps the evidence visible
to a person. Each one is deterministic, seeded by the image filename.
"""

from __future__ import annotations

import hashlib
import io
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

PERTURBATIONS: dict[str, str] = {
    "blur": "Gaussian blur, radius 2.5 px (out-of-focus or motion-smeared camera)",
    "jpeg": "JPEG quality 12 (heavily compressed video stream)",
    "noise": "Gaussian sensor noise, sigma 18 (night gain / cheap sensor)",
    "lowlight": "Brightness x0.4 plus noise sigma 8 (poorly lit aisle)",
    "lowres": "Downscaled to 480x270 then back up (low-resolution camera)",
    "cctv": "Combined: 640x360 resample, slight blur, desaturation, noise, JPEG q25",
}


def _rng_for(name: str) -> np.random.Generator:
    seed = int(hashlib.sha256(name.encode("utf-8")).hexdigest()[:8], 16)
    return np.random.default_rng(seed)


def _add_noise(img: Image.Image, sigma: float, rng: np.random.Generator) -> Image.Image:
    arr = np.asarray(img, dtype=np.float32)
    arr = arr + rng.normal(0.0, sigma, size=arr.shape)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def _jpeg(img: Image.Image, quality: int) -> Image.Image:
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality)
    buf.seek(0)
    return Image.open(buf).convert("RGB")


def apply_perturbation(img: Image.Image, kind: str, key: str = "") -> Image.Image:
    """Return a degraded copy of ``img``. ``key`` seeds any randomness."""
    if kind not in PERTURBATIONS:
        raise ValueError(f"Unknown perturbation '{kind}'. Choose from: {', '.join(PERTURBATIONS)}")
    rng = _rng_for(f"{kind}:{key}")
    img = img.convert("RGB")
    w, h = img.size

    if kind == "blur":
        return img.filter(ImageFilter.GaussianBlur(radius=2.5))
    if kind == "jpeg":
        return _jpeg(img, 12)
    if kind == "noise":
        return _add_noise(img, 18.0, rng)
    if kind == "lowlight":
        return _add_noise(ImageEnhance.Brightness(img).enhance(0.4), 8.0, rng)
    if kind == "lowres":
        return img.resize((480, 270), Image.BILINEAR).resize((w, h), Image.BILINEAR)
    # cctv
    out = img.resize((640, 360), Image.BILINEAR).resize((w, h), Image.BILINEAR)
    out = out.filter(ImageFilter.GaussianBlur(radius=1.0))
    out = ImageEnhance.Color(out).enhance(0.65)
    out = _add_noise(out, 7.0, rng)
    return _jpeg(out, 25)


def _overlay_mask(marked: Image.Image, clean: Image.Image) -> Image.Image:
    """Pixels where the marked render differs from the clean one: the [A]/[B] badges."""
    diff = np.abs(np.asarray(marked.convert("RGB"), dtype=np.int16) - np.asarray(clean.convert("RGB"), dtype=np.int16))
    mask = Image.fromarray(((diff.max(axis=2) > 0) * 255).astype(np.uint8))
    return mask.filter(ImageFilter.MaxFilter(3))  # include anti-aliased badge edges


def perturbed_image_path(src: Path, kind: str, cache_dir: Path) -> Path:
    """Write (once) and return the degraded copy of ``src`` for this perturbation.

    Marker badges are an annotation overlay, not part of the camera image, so
    for ``*_marked`` images the clean render is degraded and the crisp badges
    are composited back on top; otherwise questions about "worker [A]" would
    become unanswerable rather than harder.
    """
    out_dir = cache_dir / kind
    out_dir.mkdir(parents=True, exist_ok=True)
    dst = out_dir / (src.stem + ".png")
    if dst.exists():
        return dst
    clean_src = src.with_name(src.stem.removesuffix("_marked") + src.suffix)
    if src.stem.endswith("_marked") and clean_src.exists():
        marked = Image.open(src).convert("RGB")
        clean = Image.open(clean_src).convert("RGB")
        degraded = apply_perturbation(clean, kind, key=clean_src.name)
        Image.composite(marked, degraded, _overlay_mask(marked, clean)).save(dst)
    else:
        apply_perturbation(Image.open(src), kind, key=src.name).save(dst)
    return dst
