"""2.5D warehouse scene composer, pixel-exact visibility tracker, and lighting renderer."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from app.renderers.sprites import RenderedSprite, render_object_sprite
from app.schemas.scene import (
    BBox,
    EnvironmentType,
    FloorZone,
    FloorZoneType,
    LightingCondition,
    ObjectClass,
    RegionVisibility,
    SceneMetadata,
    SceneObject,
    SceneRepresentation,
)


ENV_PALETTES = {
    EnvironmentType.WAREHOUSE: {
        "wall": (68, 76, 88),
        "wall_trim": (46, 52, 62),
        "floor": (122, 128, 136),
        "floor_joint": (96, 102, 110),
    },
    EnvironmentType.LOADING_DOCK: {
        "wall": (74, 82, 86),
        "wall_trim": (52, 58, 62),
        "floor": (110, 114, 118),
        "floor_joint": (84, 88, 92),
    },
    EnvironmentType.ASSEMBLY_ZONE: {
        "wall": (78, 86, 98),
        "wall_trim": (50, 58, 70),
        "floor": (104, 118, 130),
        "floor_joint": (82, 94, 106),
    },
}


@dataclass
class RenderResult:
    """Output of rendering a scene: clean image, optional marked image, and updated scene."""

    clean_image: Image.Image
    marked_image: Image.Image | None
    scene: SceneRepresentation


def _load_badge_font(size: int = 16) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in ("arialbd.ttf", "arial.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(candidate, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def compute_dhash(image: Image.Image, hash_size: int = 8) -> str:
    """Compute a 64-bit difference hash to detect near-duplicate scenes."""
    gray = image.convert("L").resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
    pixels = np.asarray(gray, dtype=np.int16)
    diff = pixels[:, 1:] > pixels[:, :-1]
    bits = "".join("1" if val else "0" for val in diff.flatten())
    return f"{int(bits, 2):016x}"


def _draw_environment_backdrop(
    canvas: Image.Image,
    metadata: SceneMetadata,
    floor_zones: list[FloorZone],
) -> None:
    """Draw back wall, concrete floor joints, and marked safety zones."""
    w, h = metadata.width, metadata.height
    horizon_y = int(metadata.wall_horizon_y * h)
    pal = ENV_PALETTES[metadata.environment]
    draw = ImageDraw.Draw(canvas, "RGBA")

    # Back wall & floor base
    draw.rectangle([0, 0, w, horizon_y], fill=pal["wall"])
    draw.rectangle([0, horizon_y - 8, w, horizon_y], fill=pal["wall_trim"])
    draw.rectangle([0, horizon_y, w, h], fill=pal["floor"])

    # Architectural wall panels / loading bay shutters
    if metadata.environment == EnvironmentType.LOADING_DOCK:
        for bx in (120, 480, 840):
            draw.rectangle([bx, 18, bx + 220, horizon_y - 10], fill=(92, 98, 106), outline=(54, 58, 64), width=3)
            for slat in range(32, horizon_y - 12, 16):
                draw.line([(bx + 4, slat), (bx + 216, slat)], fill=(70, 76, 84), width=2)
    else:
        for px in range(0, w, 160):
            draw.line([(px, 0), (px, horizon_y - 8)], fill=pal["wall_trim"], width=2)
        # Overhead wall stripe
        draw.rectangle([0, 26, w, 34], fill=(214, 166, 36, 180))

    # Concrete floor expansion grid with subtle perspective taper
    for gx in range(80, w, 160):
        offset = int((gx - w / 2) * 0.18)
        draw.line([(gx, horizon_y), (gx + offset, h)], fill=pal["floor_joint"], width=2)
    for gy in (int(h * 0.36), int(h * 0.54), int(h * 0.74), int(h * 0.90)):
        draw.line([(0, gy), (w, gy)], fill=pal["floor_joint"], width=2)

    # Marked floor zones
    for zone in floor_zones:
        zx1, zy1, zx2, zy2 = zone.bbox.x1, zone.bbox.y1, zone.bbox.x2, zone.bbox.y2
        if zone.zone_type == FloorZoneType.FORKLIFT_LANE:
            draw.rectangle([zx1, zy1, zx2, zy2], fill=(235, 190, 32, 62), outline=(240, 198, 28, 225), width=4)
            # Dashed centerline
            mid_y = (zy1 + zy2) // 2
            for dx in range(zx1 + 14, zx2 - 20, 36):
                draw.line([(dx, mid_y), (min(dx + 18, zx2 - 8), mid_y)], fill=(248, 212, 48, 210), width=4)
        elif zone.zone_type == FloorZoneType.HAZARD_ZONE:
            draw.rectangle([zx1, zy1, zx2, zy2], fill=(215, 58, 42, 55), outline=(228, 62, 44, 225), width=4)
        elif zone.zone_type == FloorZoneType.EXIT_CLEARANCE:
            draw.rectangle([zx1, zy1, zx2, zy2], fill=(38, 166, 91, 58), outline=(46, 204, 113, 225), width=3)
        elif zone.zone_type == FloorZoneType.SAFE_WALKWAY:
            draw.rectangle([zx1, zy1, zx2, zy2], fill=(52, 132, 214, 52), outline=(68, 152, 232, 215), width=3)


def _apply_lighting(image: Image.Image, lighting: LightingCondition, seed: int) -> Image.Image:
    """Apply subtle realistic industrial lighting variation."""
    if lighting == LightingCondition.NORMAL:
        return image

    if lighting == LightingCondition.DIM:
        darkened = ImageEnhance.Brightness(image).enhance(0.68)
        darkened = ImageEnhance.Contrast(darkened).enhance(1.08)
        # Overhead warm industrial ceiling pool lights
        overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(overlay)
        w, h = image.size
        for cx in (int(w * 0.28), int(w * 0.72)):
            d.ellipse([cx - 220, 90, cx + 220, h - 40], fill=(255, 240, 205, 36))
        overlay = overlay.filter(ImageFilter.GaussianBlur(radius=38))
        return Image.alpha_composite(darkened.convert("RGBA"), overlay).convert("RGB")

    if lighting == LightingCondition.GLARE:
        bright = ImageEnhance.Brightness(image).enhance(1.12)
        overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(overlay)
        w, h = image.size
        gx = int(w * (0.25 if seed % 2 == 0 else 0.75))
        d.ellipse([gx - 280, -40, gx + 280, int(h * 0.65)], fill=(255, 250, 235, 72))
        overlay = overlay.filter(ImageFilter.GaussianBlur(radius=48))
        return Image.alpha_composite(bright.convert("RGBA"), overlay).convert("RGB")

    return image


def _draw_marker_badges(image: Image.Image, objects: list[SceneObject]) -> Image.Image:
    """Draw clean visual callout badges [A], [B], ... onto a copy of the image."""
    marked = image.copy().convert("RGBA")
    draw = ImageDraw.Draw(marked)
    font = _load_badge_font(15)

    for obj in objects:
        if not obj.marker_label:
            continue
        bx = max(16, min(image.width - 28, (obj.bbox.x1 + obj.bbox.x2) // 2))
        by = max(18, obj.bbox.y1 - 14)
        r = 13
        draw.ellipse([bx - r, by - r, bx + r, by + r], fill=(15, 23, 42, 235), outline=(56, 189, 248, 255), width=2)
        draw.text((bx - 5, by - 9), obj.marker_label, fill=(248, 250, 252, 255), font=font)

    return marked.convert("RGB")


def render_scene(
    metadata: SceneMetadata,
    floor_zones: list[FloorZone],
    objects: list[SceneObject],
    render_marked: bool = True,
) -> RenderResult:
    """Composite a full 2.5D industrial scene and measure exact pixel visibility.

    Returns updated SceneObjects (with exact rendered bboxes, region_visibility,
    occluded_by lists) alongside the clean RGB image and optional marked image.
    """
    w, h = metadata.width, metadata.height
    canvas = Image.new("RGBA", (w, h), (30, 34, 40, 255))
    _draw_environment_backdrop(canvas, metadata, floor_zones)

    # Sort objects back-to-front by z_index
    ordered = sorted(objects, key=lambda o: o.z_index)
    id_mask = np.zeros((h, w), dtype=np.int32)

    placed_records: list[tuple[int, SceneObject, RenderedSprite, int, int, np.ndarray, dict[str, np.ndarray]]] = []

    for idx, obj in enumerate(ordered, start=1):
        # Perspective scale amplification slightly with floor depth
        depth_factor = 1.0
        if obj.object_class not in (ObjectClass.EMERGENCY_EXIT, ObjectClass.FIRE_EXTINGUISHER, ObjectClass.WARNING_SIGN):
            depth_factor = 0.86 + 0.28 * max(0.0, (obj.position.y - metadata.wall_horizon_y) / (1.0 - metadata.wall_horizon_y))

        sprite = render_object_sprite(obj.object_class, obj.size_scale * depth_factor, obj.attributes)
        sw, sh = sprite.image.size

        # Position anchor is bottom-center of object on the floor (or wall center for wall signs)
        cx = int(obj.position.x * w)
        by = int(obj.position.y * h)
        x0 = cx - sw // 2
        y0 = by - sh

        # Clip sprite to canvas bounds
        src_x1 = max(0, -x0)
        src_y1 = max(0, -y0)
        dst_x1 = max(0, x0)
        dst_y1 = max(0, y0)
        dst_x2 = min(w, x0 + sw)
        dst_y2 = min(h, y0 + sh)

        if dst_x2 <= dst_x1 or dst_y2 <= dst_y1:
            continue

        src_x2 = src_x1 + (dst_x2 - dst_x1)
        src_y2 = src_y1 + (dst_y2 - dst_y1)

        crop_sprite = sprite.image.crop((src_x1, src_y1, src_x2, src_y2))
        canvas.alpha_composite(crop_sprite, dest=(dst_x1, dst_y1))

        alpha_patch = sprite.alpha_mask[src_y1:src_y2, src_x1:src_x2]
        # Stamp object ID onto global pixel mask (later/closer objects overwrite earlier ones)
        mask_slice = id_mask[dst_y1:dst_y2, dst_x1:dst_x2]
        mask_slice[alpha_patch] = idx

        # Save cropped sub-region masks for exact visibility math
        cropped_parts = {
            pname: pmask[src_y1:src_y2, src_x1:src_x2]
            for pname, pmask in sprite.part_masks.items()
        }
        placed_records.append((idx, obj, sprite, dst_x1, dst_y1, alpha_patch, cropped_parts))

    # Compute exact post-compositing pixel visibility & bounding boxes
    id_to_obj_id = {rec[0]: rec[1].object_id for rec in placed_records}
    updated_objects: list[SceneObject] = []

    for idx, obj, _sprite, dx1, dy1, alpha_patch, cropped_parts in placed_records:
        dh, dw = alpha_patch.shape
        dx2, dy2 = dx1 + dw, dy1 + dh
        region_id_slice = id_mask[dy1:dy2, dx1:dx2]

        total_px = int(alpha_patch.sum())
        visible_mask = (region_id_slice == idx) & alpha_patch
        visible_px = int(visible_mask.sum())
        whole_ratio = round(visible_px / total_px, 3) if total_px > 0 else 0.0

        # Identify which objects actually occluded pixels of this object
        overwriting_ids = set(np.unique(region_id_slice[alpha_patch & (region_id_slice != idx)]).tolist())
        overwriting_ids.discard(0)
        occluders = [id_to_obj_id[oid] for oid in sorted(overwriting_ids) if oid in id_to_obj_id]

        # Tight visible bbox if at least 1 pixel visible, else nominal bbox
        if visible_px > 0:
            ys, xs = np.where(visible_mask)
            bx1 = max(0, dx1 + int(xs.min()))
            by1 = max(0, dy1 + int(ys.min()))
            bx2 = min(w, dx1 + int(xs.max()) + 1)
            by2 = min(h, dy1 + int(ys.max()) + 1)
        else:
            bx1, by1, bx2, by2 = dx1, dy1, max(dx1 + 1, dx2), max(dy1 + 1, dy2)

        part_vis: dict[str, float | None] = {"head": None, "torso": None, "hands": None}
        part_bboxes: dict[str, list[int]] = {}
        for pname in ("head", "torso", "hands"):
            pmask = cropped_parts.get(pname)
            if pmask is not None:
                ptot = int(pmask.sum())
                if ptot > 0:
                    pvis_mask = (region_id_slice == idx) & pmask
                    pvis = int(pvis_mask.sum())
                    part_vis[pname] = round(pvis / ptot, 3)
                    pys, pxs = np.where(pmask)
                    part_bboxes[pname] = [
                        dx1 + int(pxs.min()),
                        dy1 + int(pys.min()),
                        dx1 + int(pxs.max()) + 1,
                        dy1 + int(pys.max()) + 1,
                    ]

        updated_objects.append(
            obj.model_copy(
                update={
                    "bbox": BBox(x1=bx1, y1=by1, x2=bx2, y2=by2),
                    "region_visibility": RegionVisibility(
                        whole=whole_ratio,
                        head=part_vis["head"],
                        torso=part_vis["torso"],
                        hands=part_vis["hands"],
                    ),
                    "occluded_by": occluders,
                    "region_bboxes": part_bboxes,
                }
            )
        )

    clean_rgb = _apply_lighting(canvas.convert("RGB"), metadata.lighting, metadata.seed)
    visual_hash = compute_dhash(clean_rgb)

    final_meta = metadata.model_copy(update={"visual_hash": visual_hash})
    final_scene = SceneRepresentation(
        metadata=final_meta,
        floor_zones=floor_zones,
        objects=updated_objects,
        relationships=[],
    )

    marked_rgb = _draw_marker_badges(clean_rgb, updated_objects) if render_marked else None
    return RenderResult(clean_image=clean_rgb, marked_image=marked_rgb, scene=final_scene)


def save_render_outputs(result: RenderResult, output_dir: Path) -> tuple[Path, Path | None]:
    """Save clean (and optional marked) PNG images into output_dir."""
    output_dir.mkdir(parents=True, exist_ok=True)
    clean_path = output_dir / result.scene.metadata.image_filename
    result.clean_image.save(clean_path, format="PNG")

    marked_path: Path | None = None
    if result.marked_image is not None:
        marked_name = clean_path.stem + "_marked.png"
        marked_path = output_dir / marked_name
        result.marked_image.save(marked_path, format="PNG")

    return clean_path, marked_path
