"""High-detail 2x supersampled procedural RGBA sprite generators for industrial assets.

Every sprite function returns:
- rgba_1x: PIL Image (RGBA) at target 1x resolution
- part_masks_1x: dict[str, np.ndarray] of boolean masks for sub-regions (e.g. head/torso/hands)
"""

from __future__ import annotations

from dataclasses import dataclass
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from app.schemas.scene import ObjectClass


@dataclass
class RenderedSprite:
    """Downsampled sprite image plus optional sub-region boolean masks."""

    image: Image.Image
    alpha_mask: np.ndarray
    part_masks: dict[str, np.ndarray]


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in ("arialbd.ttf", "arial.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(candidate, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def _finalize_sprite(
    hi_img: Image.Image,
    hi_parts: dict[str, Image.Image] | None = None,
    scale_factor: int = 2,
) -> RenderedSprite:
    w1 = max(8, hi_img.width // scale_factor)
    h1 = max(8, hi_img.height // scale_factor)
    img_1x = hi_img.resize((w1, h1), Image.Resampling.LANCZOS)
    alpha_arr = np.array(img_1x.getchannel("A")) > 35

    parts_1x: dict[str, np.ndarray] = {}
    if hi_parts:
        for name, pimg in hi_parts.items():
            p1 = pimg.resize((w1, h1), Image.Resampling.NEAREST)
            parts_1x[name] = np.array(p1) > 127

    return RenderedSprite(image=img_1x, alpha_mask=alpha_arr, part_masks=parts_1x)


def draw_worker_sprite(
    scale: float = 1.0,
    helmet: bool = True,
    vest: bool = True,
    gloves: bool = False,
    pose: str = "standing",
    skin_tone: tuple[int, int, int] = (218, 172, 138),
    shirt_color: tuple[int, int, int] = (58, 92, 132),
    headwear: str | None = None,
) -> RenderedSprite:
    """Render an industrial worker with articulated PPE layers and body-part masks.

    ``headwear="cap"`` draws a yellow knit cap on a worker WITHOUT a helmet: same
    colour family as a hard hat, but no brim and no crown ridge (a fair confuser).
    """
    sf = 2
    w = int(96 * scale * sf)
    h = int(196 * scale * sf)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    head_mask = Image.new("L", (w, h), 0)
    torso_mask = Image.new("L", (w, h), 0)
    hands_mask = Image.new("L", (w, h), 0)
    d_head = ImageDraw.Draw(head_mask)
    d_torso = ImageDraw.Draw(torso_mask)
    d_hands = ImageDraw.Draw(hands_mask)

    cx = w // 2
    s = scale * sf

    # Ground drop shadow
    draw.ellipse(
        [cx - 28 * s, h - 18 * s, cx + 28 * s, h - 4 * s],
        fill=(15, 20, 28, 105),
    )

    # Boots & legs (slight stride if walking)
    stride = int(7 * s) if pose == "walking" else 0
    leg_color = (42, 52, 68, 255)
    boot_color = (35, 28, 24, 255)
    # Left leg
    draw.rounded_rectangle(
        [cx - 17 * s - stride, int(112 * s), cx - 3 * s - stride, int(172 * s)],
        radius=int(5 * s),
        fill=leg_color,
    )
    draw.rounded_rectangle(
        [cx - 21 * s - stride, int(166 * s), cx - 1 * s - stride, int(184 * s)],
        radius=int(4 * s),
        fill=boot_color,
    )
    # Right leg
    draw.rounded_rectangle(
        [cx + 3 * s + stride, int(112 * s), cx + 17 * s + stride, int(172 * s)],
        radius=int(5 * s),
        fill=leg_color,
    )
    draw.rounded_rectangle(
        [cx + 1 * s + stride, int(166 * s), cx + 21 * s + stride, int(184 * s)],
        radius=int(4 * s),
        fill=boot_color,
    )

    # Torso & shirt
    torso_box = [cx - 24 * s, int(52 * s), cx + 24 * s, int(118 * s)]
    draw.rounded_rectangle(torso_box, radius=int(10 * s), fill=(*shirt_color, 255))
    d_torso.rounded_rectangle(torso_box, radius=int(10 * s), fill=255)

    # High-visibility safety vest
    if vest:
        vest_color = (232, 245, 36, 255)
        draw.rounded_rectangle(
            [cx - 24 * s, int(52 * s), cx + 24 * s, int(114 * s)],
            radius=int(9 * s),
            fill=vest_color,
        )
        # Center zip gap
        draw.rectangle([cx - 3 * s, int(54 * s), cx + 3 * s, int(114 * s)], fill=(*shirt_color, 255))
        # Reflective silver horizontal & shoulder stripes
        stripe = (235, 242, 248, 255)
        draw.rectangle([cx - 24 * s, int(84 * s), cx + 24 * s, int(92 * s)], fill=stripe)
        draw.rectangle([cx - 24 * s, int(100 * s), cx + 24 * s, int(107 * s)], fill=stripe)
        draw.rectangle([cx - 17 * s, int(53 * s), cx - 10 * s, int(84 * s)], fill=stripe)
        draw.rectangle([cx + 10 * s, int(53 * s), cx + 17 * s, int(84 * s)], fill=stripe)

    # Arms
    arm_reach = int(10 * s) if pose == "operating" else 0
    # Left arm
    draw.rounded_rectangle(
        [cx - 34 * s, int(56 * s), cx - 20 * s, int(106 * s - arm_reach)],
        radius=int(6 * s),
        fill=(*shirt_color, 255),
    )
    # Right arm
    draw.rounded_rectangle(
        [cx + 20 * s, int(56 * s), cx + 34 * s, int(106 * s - arm_reach)],
        radius=int(6 * s),
        fill=(*shirt_color, 255),
    )

    # Hands / Protective Gloves
    hand_fill = (242, 118, 34, 255) if gloves else (*skin_tone, 255)
    hand_outline = (170, 72, 12, 255) if gloves else (160, 115, 88, 255)
    for hx1, hx2 in ((cx - 35 * s, cx - 19 * s), (cx + 19 * s, cx + 35 * s)):
        hy1 = int(102 * s - arm_reach)
        hy2 = int(120 * s - arm_reach)
        draw.ellipse([hx1, hy1, hx2, hy2], fill=hand_fill, outline=hand_outline, width=max(1, int(2 * s)))
        d_hands.ellipse([hx1 - 2 * s, hy1 - 2 * s, hx2 + 2 * s, hy2 + 2 * s], fill=255)

    # Neck & Head
    draw.rectangle([cx - 6 * s, int(42 * s), cx + 6 * s, int(55 * s)], fill=(*skin_tone, 255))
    head_box = [cx - 16 * s, int(14 * s), cx + 16 * s, int(48 * s)]
    draw.ellipse(head_box, fill=(*skin_tone, 255), outline=(145, 102, 78, 255), width=max(1, int(1.5 * s)))
    d_head.ellipse([cx - 19 * s, int(6 * s), cx + 19 * s, int(48 * s)], fill=255)

    # Hair / Hard hat
    if helmet:
        # Bright safety yellow/orange hard hat with dome + brim
        hat_color = (248, 200, 24, 255)
        hat_shade = (205, 158, 12, 255)
        draw.chord(
            [cx - 19 * s, int(6 * s), cx + 19 * s, int(38 * s)],
            start=180,
            end=360,
            fill=hat_color,
            outline=hat_shade,
            width=max(1, int(2 * s)),
        )
        # Crown ridge
        draw.rounded_rectangle(
            [cx - 4 * s, int(5 * s), cx + 4 * s, int(22 * s)],
            radius=int(2 * s),
            fill=(255, 224, 90, 255),
        )
        # Brim
        draw.rounded_rectangle(
            [cx - 23 * s, int(20 * s), cx + 23 * s, int(26 * s)],
            radius=int(3 * s),
            fill=hat_shade,
        )
    elif headwear == "cap":
        # Soft knit cap: rounded crown hugging the head, ribbed fold band, no brim / ridge
        cap_color = (236, 204, 58, 255)
        band_color = (214, 178, 40, 255)
        draw.chord([cx - 16 * s, int(10 * s), cx + 16 * s, int(36 * s)], start=180, end=360, fill=cap_color)
        draw.rectangle([cx - 16 * s, int(21 * s), cx + 16 * s, int(27 * s)], fill=band_color)
        for rx in range(-12, 13, 6):
            draw.line([cx + rx * s, int(21 * s), cx + rx * s, int(27 * s)], fill=(190, 156, 30, 255), width=max(1, int(s)))
    else:
        # Dark hair cap
        draw.chord([cx - 16 * s, int(13 * s), cx + 16 * s, int(34 * s)], start=180, end=360, fill=(45, 36, 32, 255))

    # Subtle facial eyes for visual realism
    draw.ellipse([cx - 7 * s, int(29 * s), cx - 3 * s, int(33 * s)], fill=(35, 35, 40, 255))
    draw.ellipse([cx + 3 * s, int(29 * s), cx + 7 * s, int(33 * s)], fill=(35, 35, 40, 255))

    return _finalize_sprite(
        img,
        hi_parts={"head": head_mask, "torso": torso_mask, "hands": hands_mask},
        scale_factor=sf,
    )


def draw_forklift_sprite(scale: float = 1.0, facing: str = "right", carrying_pallet: bool = False) -> RenderedSprite:
    """Render an industrial counterbalance forklift."""
    sf = 2
    w = int(210 * scale * sf)
    h = int(170 * scale * sf)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    s = scale * sf

    # Drop shadow
    draw.ellipse([18 * s, h - 24 * s, w - 22 * s, h - 4 * s], fill=(15, 20, 28, 110))

    # Counterweight & body (orange-amber industrial paint)
    body_orange = (232, 128, 22, 255)
    body_dark = (176, 86, 14, 255)
    steel = (64, 74, 86, 255)
    steel_light = (128, 142, 158, 255)

    # Rear counterweight
    draw.rounded_rectangle([18 * s, 82 * s, 122 * s, 134 * s], radius=int(14 * s), fill=body_orange, outline=body_dark, width=max(1, int(2 * s)))
    # Hazard stripe on rear
    draw.rectangle([20 * s, 114 * s, 52 * s, 126 * s], fill=(35, 38, 42, 255))
    for k in range(3):
        x0 = 24 * s + k * 9 * s
        draw.polygon([(x0, 126 * s), (x0 + 5 * s, 126 * s), (x0 + 9 * s, 114 * s), (x0 + 4 * s, 114 * s)], fill=(240, 196, 24, 255))

    # Overhead ROPS safety cage
    draw.line([(40 * s, 84 * s), (48 * s, 32 * s)], fill=steel, width=max(2, int(6 * s)))
    draw.line([(114 * s, 84 * s), (110 * s, 32 * s)], fill=steel, width=max(2, int(6 * s)))
    draw.rounded_rectangle([42 * s, 26 * s, 116 * s, 36 * s], radius=int(4 * s), fill=steel)
    # Amber warning beacon on roof
    draw.ellipse([72 * s, 16 * s, 86 * s, 28 * s], fill=(255, 195, 20, 255), outline=(180, 100, 10, 255), width=max(1, int(2 * s)))
    # Seat inside cab
    draw.rounded_rectangle([58 * s, 60 * s, 78 * s, 84 * s], radius=int(4 * s), fill=(40, 44, 52, 255))

    # Vertical mast & forks
    draw.rectangle([124 * s, 20 * s, 136 * s, 136 * s], fill=steel, outline=steel_light, width=max(1, int(2 * s)))
    draw.rectangle([136 * s, 116 * s, 194 * s, 126 * s], fill=steel_light)
    draw.rectangle([136 * s, 128 * s, 190 * s, 135 * s], fill=steel)

    if carrying_pallet:
        draw.rectangle([140 * s, 102 * s, 192 * s, 116 * s], fill=(176, 132, 76, 255), outline=(112, 80, 42, 255), width=max(1, int(2 * s)))
        draw.rectangle([146 * s, 66 * s, 186 * s, 102 * s], fill=(196, 158, 108, 255), outline=(136, 102, 62, 255), width=max(1, int(2 * s)))

    # Tires
    for wx, wr in ((42 * s, 20 * s), (114 * s, 23 * s)):
        draw.ellipse([wx - wr, 136 * s - wr, wx + wr, 136 * s + wr], fill=(28, 30, 34, 255))
        draw.ellipse([wx - wr * 0.45, 136 * s - wr * 0.45, wx + wr * 0.45, 136 * s + wr * 0.45], fill=(165, 172, 180, 255))

    if facing == "left":
        img = img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)

    return _finalize_sprite(img, scale_factor=sf)


def draw_rack_sprite(scale: float = 1.0, tiers: int = 3) -> RenderedSprite:
    """Render heavy-duty industrial pallet racking stocked with boxes."""
    sf = 2
    w = int(200 * scale * sf)
    h = int(220 * scale * sf)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    s = scale * sf

    draw.rectangle([10 * s, h - 16 * s, w - 10 * s, h - 4 * s], fill=(15, 20, 28, 95))

    upright = (48, 86, 148, 255)
    beam = (232, 118, 30, 255)
    # Vertical steel uprights
    for ux in (12 * s, w - 24 * s, w // 2 - 5 * s):
        draw.rectangle([ux, 14 * s, ux + 10 * s, h - 10 * s], fill=upright)

    tier_ys = [int((34 + i * 58) * s) for i in range(tiers)]
    box_colors = [(192, 152, 102, 255), (172, 134, 88, 255), (146, 116, 82, 255)]
    for idx, ty in enumerate(tier_ys):
        # Boxes resting on shelf beam
        for bx in (24 * s, 68 * s, 114 * s, 152 * s):
            if bx + 32 * s < w - 14 * s:
                col = box_colors[(int(bx) + idx) % len(box_colors)]
                bh = 36 * s
                draw.rectangle([bx, ty - bh, bx + 34 * s, ty], fill=col, outline=(112, 84, 52, 255), width=max(1, int(2 * s)))
                # Packing tape
                draw.rectangle([bx + 13 * s, ty - bh, bx + 21 * s, ty - bh + 8 * s], fill=(224, 202, 165, 255))
        # Horizontal orange beam
        draw.rectangle([12 * s, ty, w - 14 * s, ty + 9 * s], fill=beam, outline=(170, 78, 12, 255), width=max(1, int(1.5 * s)))

    return _finalize_sprite(img, scale_factor=sf)


def draw_pallet_sprite(scale: float = 1.0, loaded: bool = True) -> RenderedSprite:
    """Render a wooden shipping pallet (empty or stacked with cartons)."""
    sf = 2
    w = int(124 * scale * sf)
    h = int(96 * scale * sf)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    s = scale * sf

    draw.ellipse([8 * s, h - 16 * s, w - 8 * s, h - 3 * s], fill=(15, 20, 28, 90))
    wood = (182, 136, 78, 255)
    wood_dark = (128, 90, 44, 255)
    # Pallet deck
    draw.rectangle([10 * s, h - 28 * s, w - 10 * s, h - 18 * s], fill=wood, outline=wood_dark, width=max(1, int(2 * s)))
    # Pallet stringer blocks
    for bx in (14 * s, w // 2 - 8 * s, w - 30 * s):
        draw.rectangle([bx, h - 18 * s, bx + 16 * s, h - 8 * s], fill=wood_dark)

    if loaded:
        draw.rectangle([16 * s, h - 66 * s, 60 * s, h - 28 * s], fill=(198, 160, 108, 255), outline=(126, 94, 58, 255), width=max(1, int(2 * s)))
        draw.rectangle([62 * s, h - 58 * s, w - 16 * s, h - 28 * s], fill=(180, 142, 94, 255), outline=(126, 94, 58, 255), width=max(1, int(2 * s)))
        draw.rectangle([32 * s, h - 88 * s, 88 * s, h - 58 * s], fill=(208, 172, 120, 255), outline=(126, 94, 58, 255), width=max(1, int(2 * s)))

    return _finalize_sprite(img, scale_factor=sf)


def draw_box_stack_sprite(scale: float = 1.0, height_boxes: int = 2) -> RenderedSprite:
    """Render a stack of cardboard cargo boxes (can serve as visual occluder)."""
    sf = 2
    w = int(96 * scale * sf)
    h = int((50 + height_boxes * 38) * scale * sf)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    s = scale * sf

    draw.ellipse([6 * s, h - 14 * s, w - 6 * s, h - 2 * s], fill=(15, 20, 28, 95))
    base_y = h - 10 * s
    for i in range(height_boxes):
        by2 = base_y - i * 38 * s
        by1 = by2 - 38 * s
        inset = (i % 2) * 4 * s
        col = (196 - i * 10, 156 - i * 8, 104 - i * 6, 255)
        draw.rectangle([8 * s + inset, by1, w - 8 * s - inset, by2], fill=col, outline=(120, 88, 52, 255), width=max(1, int(2 * s)))
        draw.rectangle([w // 2 - 6 * s, by1, w // 2 + 6 * s, by1 + 10 * s], fill=(228, 210, 178, 255))
        # Shipping label
        draw.rectangle([16 * s + inset, by1 + 12 * s, 36 * s + inset, by1 + 24 * s], fill=(242, 242, 238, 255))

    return _finalize_sprite(img, scale_factor=sf)


def draw_safety_barrier_sprite(scale: float = 1.0) -> RenderedSprite:
    """Render a yellow/black industrial safety guardrail barrier."""
    sf = 2
    w = int(136 * scale * sf)
    h = int(78 * scale * sf)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    s = scale * sf

    yellow = (242, 198, 26, 255)
    dark = (38, 42, 48, 255)
    # Posts
    draw.rectangle([14 * s, 12 * s, 26 * s, h - 6 * s], fill=yellow, outline=dark, width=max(1, int(2 * s)))
    draw.rectangle([w - 26 * s, 12 * s, w - 14 * s, h - 6 * s], fill=yellow, outline=dark, width=max(1, int(2 * s)))
    # Top & middle rails
    draw.rectangle([10 * s, 14 * s, w - 10 * s, 28 * s], fill=yellow, outline=dark, width=max(1, int(2 * s)))
    draw.rectangle([14 * s, 40 * s, w - 14 * s, 50 * s], fill=yellow, outline=dark, width=max(1, int(1.5 * s)))
    # Hazard black stripes on top rail
    for x in range(int(18 * s), int(w - 24 * s), int(22 * s)):
        draw.polygon([(x, 28 * s), (x + 10 * s, 28 * s), (x + 16 * s, 14 * s), (x + 6 * s, 14 * s)], fill=dark)

    return _finalize_sprite(img, scale_factor=sf)


def draw_emergency_exit_sprite(scale: float = 1.0) -> RenderedSprite:
    """Render a wall-mounted green industrial emergency exit door."""
    sf = 2
    w = int(112 * scale * sf)
    h = int(146 * scale * sf)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    s = scale * sf

    # Door frame
    draw.rectangle([10 * s, 26 * s, w - 10 * s, h - 2 * s], fill=(64, 72, 82, 255))
    # Green safety door leaf
    draw.rectangle([16 * s, 32 * s, w - 16 * s, h - 4 * s], fill=(32, 134, 78, 255), outline=(22, 92, 54, 255), width=max(1, int(2 * s)))
    # Vision window
    draw.rectangle([w // 2 - 14 * s, 44 * s, w // 2 + 14 * s, 72 * s], fill=(164, 206, 224, 255), outline=(38, 52, 62, 255), width=max(1, int(2 * s)))
    # Horizontal panic push bar
    draw.rectangle([22 * s, 88 * s, w - 22 * s, 96 * s], fill=(224, 228, 232, 255), outline=(90, 96, 104, 255), width=max(1, int(1.5 * s)))
    # Illuminated EXIT sign above door
    draw.rounded_rectangle([w // 2 - 28 * s, 4 * s, w // 2 + 28 * s, 22 * s], radius=int(3 * s), fill=(22, 168, 86, 255), outline=(210, 255, 226, 255), width=max(1, int(2 * s)))
    font = _load_font(max(10, int(12 * s)))
    draw.text((w // 2 - 17 * s, 6 * s), "EXIT", fill=(255, 255, 255, 255), font=font)

    return _finalize_sprite(img, scale_factor=sf)


def draw_fire_extinguisher_sprite(scale: float = 1.0) -> RenderedSprite:
    """Render a wall-mounted red fire extinguisher with safety placard."""
    sf = 2
    w = int(60 * scale * sf)
    h = int(102 * scale * sf)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    s = scale * sf
    cx = w // 2

    # Red mounting backboard
    draw.rounded_rectangle([8 * s, 6 * s, w - 8 * s, h - 6 * s], radius=int(5 * s), fill=(242, 244, 246, 255), outline=(200, 38, 38, 255), width=max(1, int(2 * s)))
    # Cylinder
    draw.rounded_rectangle([cx - 12 * s, 32 * s, cx + 12 * s, h - 14 * s], radius=int(8 * s), fill=(212, 32, 32, 255), outline=(142, 18, 18, 255), width=max(1, int(2 * s)))
    # Nozzle & valve
    draw.rectangle([cx - 5 * s, 22 * s, cx + 5 * s, 32 * s], fill=(42, 46, 52, 255))
    draw.line([(cx + 5 * s, 26 * s), (cx + 16 * s, 40 * s), (cx + 15 * s, 64 * s)], fill=(30, 34, 38, 255), width=max(2, int(4 * s)))
    # White label band
    draw.rectangle([cx - 10 * s, 46 * s, cx + 10 * s, 64 * s], fill=(248, 248, 248, 255))

    return _finalize_sprite(img, scale_factor=sf)


def draw_warning_sign_sprite(scale: float = 1.0, sign_type: str = "forklift") -> RenderedSprite:
    """Render a yellow triangular industrial hazard warning sign."""
    sf = 2
    w = int(64 * scale * sf)
    h = int(64 * scale * sf)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    s = scale * sf
    cx = w // 2

    pts = [(cx, 6 * s), (w - 6 * s, h - 8 * s), (6 * s, h - 8 * s)]
    draw.polygon(pts, fill=(246, 206, 28, 255), outline=(28, 30, 34, 255), width=max(2, int(4 * s)))
    # Exclamation or icon inside
    draw.rectangle([cx - 3 * s, 22 * s, cx + 3 * s, 40 * s], fill=(28, 30, 34, 255))
    draw.ellipse([cx - 3.5 * s, 44 * s, cx + 3.5 * s, 51 * s], fill=(28, 30, 34, 255))

    return _finalize_sprite(img, scale_factor=sf)


def render_object_sprite(object_class: ObjectClass, size_scale: float, attributes: dict) -> RenderedSprite:
    """Dispatch sprite generation for any SceneObject class."""
    if object_class == ObjectClass.WORKER:
        return draw_worker_sprite(
            scale=size_scale,
            helmet=bool(attributes.get("helmet", True)),
            vest=bool(attributes.get("vest", True)),
            gloves=bool(attributes.get("gloves", False)),
            pose=str(attributes.get("pose", "standing")),
            skin_tone=tuple(attributes.get("skin_tone", (218, 172, 138))),
            shirt_color=tuple(attributes.get("shirt_color", (58, 92, 132))),
            headwear=attributes.get("headwear"),
        )
    if object_class == ObjectClass.FORKLIFT:
        return draw_forklift_sprite(
            scale=size_scale,
            facing=str(attributes.get("facing", "right")),
            carrying_pallet=bool(attributes.get("carrying_pallet", False)),
        )
    if object_class == ObjectClass.RACK:
        return draw_rack_sprite(scale=size_scale, tiers=int(attributes.get("tiers", 3)))
    if object_class == ObjectClass.PALLET:
        return draw_pallet_sprite(scale=size_scale, loaded=bool(attributes.get("loaded", True)))
    if object_class == ObjectClass.BOX_STACK:
        return draw_box_stack_sprite(scale=size_scale, height_boxes=int(attributes.get("height_boxes", 2)))
    if object_class == ObjectClass.SAFETY_BARRIER:
        return draw_safety_barrier_sprite(scale=size_scale)
    if object_class == ObjectClass.EMERGENCY_EXIT:
        return draw_emergency_exit_sprite(scale=size_scale)
    if object_class == ObjectClass.FIRE_EXTINGUISHER:
        return draw_fire_extinguisher_sprite(scale=size_scale)
    if object_class == ObjectClass.WARNING_SIGN:
        return draw_warning_sign_sprite(scale=size_scale, sign_type=str(attributes.get("sign_type", "forklift")))
    raise ValueError(f"Unsupported object class: {object_class}")
