"""Generate the Lanka Strangers welcome banner (bot profile photo).

The banner is square so it works both as the round chat avatar and as the wide
cover shown on Telegram's "What can this bot do?" screen; the key content sits
in the central horizontal band. Run:  python scripts/make_welcome_banner.py
"""

from __future__ import annotations

import math
import random
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

SIZE = 1024
OUT = Path(__file__).resolve().parent.parent / "assets" / "welcome_banner.jpg"
FONT_BOLD = "C:/Windows/Fonts/segoeuib.ttf"
FONT_BLACK = "C:/Windows/Fonts/impact.ttf"
FONT_REGULAR = "C:/Windows/Fonts/segoeui.ttf"


def lerp(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))  # type: ignore[return-value]


def vertical_gradient(size: int, stops: list[tuple[int, tuple[int, int, int]]]) -> Image.Image:
    """Create a vertical gradient from (y, (r, g, b)) stops."""
    img = Image.new("RGB", (size, size))
    px = img.load()
    for y in range(size):
        for i in range(len(stops) - 1):
            y0, c0 = stops[i]
            y1, c1 = stops[i + 1]
            if y0 <= y <= y1:
                t = (y - y0) / max(1, y1 - y0)
                color = lerp(c0, c1, t)
                break
        else:
            color = stops[-1][1]
        for x in range(size):
            px[x, y] = color
    return img


def draw_tracked_text(
    draw: ImageDraw.ImageDraw,
    center_x: int,
    y: int,
    text: str,
    font: ImageFont.FreeTypeFont,
    fill,
    tracking: int = 0,
    stroke_width: int = 0,
    stroke_fill=None,
) -> tuple[int, int, int, int]:
    """Draw text centred on center_x with extra letter spacing; returns bbox."""
    widths = [draw.textlength(ch, font=font) for ch in text]
    total = sum(widths) + tracking * (len(text) - 1)
    x = center_x - total / 2
    bbox = (10**9, 10**9, -10**9, -10**9)
    for ch, w in zip(text, widths, strict=True):
        draw.text(
            (x, y),
            ch,
            font=font,
            fill=fill,
            stroke_width=stroke_width,
            stroke_fill=stroke_fill,
            anchor="ls",
        )
        b = draw.textbbox((x, y), ch, font=font, anchor="ls", stroke_width=stroke_width)
        bbox = (min(bbox[0], b[0]), min(bbox[1], b[1]), max(bbox[2], b[2]), max(bbox[3], b[3]))
        x += w + tracking
    return bbox


def gradient_text(
    canvas: Image.Image,
    center_x: int,
    y: int,
    text: str,
    font: ImageFont.FreeTypeFont,
    top_color: tuple[int, int, int],
    bottom_color: tuple[int, int, int],
    tracking: int = 0,
    stroke_width: int = 0,
    stroke_fill: tuple[int, int, int] | None = None,
    glow: tuple[int, int, int] | None = None,
    glow_radius: int = 18,
) -> None:
    """Draw text with a vertical gradient fill, optional glow and outline."""
    mask = Image.new("L", canvas.size, 0)
    mask_draw = ImageDraw.Draw(mask)
    bbox = draw_tracked_text(mask_draw, center_x, y, text, font, 255, tracking=tracking)
    if glow is not None:
        glow_mask = mask.filter(ImageFilter.GaussianBlur(glow_radius))
        glow_layer = Image.new("RGB", canvas.size, glow)
        canvas.paste(glow_layer, (0, 0), glow_mask.point(lambda v: int(v * 0.85)))
    if stroke_width and stroke_fill is not None:
        outline = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        outline_draw = ImageDraw.Draw(outline)
        draw_tracked_text(
            outline_draw,
            center_x,
            y,
            text,
            font,
            (0, 0, 0, 0),
            tracking=tracking,
            stroke_width=stroke_width,
            stroke_fill=(*stroke_fill, 255),
        )
        canvas.paste(outline, (0, 0), outline)
    # Gradient fill clipped to the glyph mask.
    top, bottom = int(bbox[1]), int(bbox[3])
    left, right = int(bbox[0]), int(bbox[2])
    grad = Image.new("RGB", canvas.size)
    gpx = grad.load()
    for yy in range(max(0, top), min(canvas.size[1], bottom + 1)):
        t = (yy - top) / max(1, bottom - top)
        color = lerp(top_color, bottom_color, t)
        for xx in range(max(0, left - 4), min(canvas.size[0], right + 4)):
            gpx[xx, yy] = color
    canvas.paste(grad, (0, 0), mask)


def palm_silhouette(draw: ImageDraw.ImageDraw, base_x: int, base_y: int, height: int, lean: int, color):
    """Simple palm tree silhouette leaning left/right."""
    top_x = base_x + lean
    top_y = base_y - height
    # Trunk as a tapered curve.
    segments = 28
    left_pts, right_pts = [], []
    for i in range(segments + 1):
        t = i / segments
        x = base_x + (top_x - base_x) * t + math.sin(t * math.pi) * (lean * 0.15)
        y = base_y + (top_y - base_y) * t
        half = 16 * (1 - t) + 5
        left_pts.append((x - half, y))
        right_pts.append((x + half, y))
    draw.polygon(left_pts + right_pts[::-1], fill=color)
    # Fronds.
    for angle_deg in (-165, -135, -105, -75, -45, -15):
        angle = math.radians(angle_deg)
        length = height * 0.42
        tip_x = top_x + math.cos(angle) * length
        tip_y = top_y + math.sin(angle) * length * 0.62 + length * 0.18
        ctrl_x = top_x + math.cos(angle) * length * 0.55
        ctrl_y = top_y + math.sin(angle) * length * 0.75 - length * 0.16
        pts = []
        for i in range(21):
            t = i / 20
            x = (1 - t) ** 2 * top_x + 2 * (1 - t) * t * ctrl_x + t**2 * tip_x
            y = (1 - t) ** 2 * top_y + 2 * (1 - t) * t * ctrl_y + t**2 * tip_y
            width = 15 * math.sin(math.pi * min(1.0, t * 1.15)) + 2
            pts.append((x, y, width))
        upper = [(x, y - w) for x, y, w in pts]
        lower = [(x, y + w) for x, y, w in pts]
        draw.polygon(upper + lower[::-1], fill=color)


def lotus(draw: ImageDraw.ImageDraw, cx: int, cy: int, scale: float, petal, core):
    for angle_deg in range(-70, 71, 20):
        angle = math.radians(angle_deg - 90)
        length = 54 * scale
        tip_x = cx + math.cos(angle) * length
        tip_y = cy + math.sin(angle) * length * 0.85
        mid_x = cx + math.cos(angle - 0.25) * length * 0.55
        mid_y = cy + math.sin(angle - 0.25) * length * 0.5
        mid2_x = cx + math.cos(angle + 0.25) * length * 0.55
        mid2_y = cy + math.sin(angle + 0.25) * length * 0.5
        draw.polygon(
            [(cx, cy), (mid_x, mid_y), (tip_x, tip_y), (mid2_x, mid2_y)], fill=petal
        )
    draw.ellipse(
        (cx - 11 * scale, cy - 8 * scale, cx + 11 * scale, cy + 8 * scale), fill=core
    )


def build() -> Image.Image:
    rng = random.Random(7)

    # ---------------------------------------------------------------- sky/sea
    base = vertical_gradient(
        SIZE,
        [
            (0, (18, 10, 52)),
            (240, (48, 22, 96)),
            (430, (124, 38, 122)),
            (560, (214, 78, 108)),
            (628, (255, 146, 92)),
            (668, (255, 186, 118)),
            (700, (54, 32, 96)),
            (860, (24, 20, 66)),
            (1024, (12, 12, 40)),
        ],
    )
    canvas = base.copy()

    # Stars in the upper sky.
    stars = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(stars)
    for _ in range(170):
        x = rng.randint(0, SIZE)
        y = rng.randint(0, 430)
        r = rng.choice([1, 1, 1, 2, 2, 3])
        alpha = rng.randint(90, 230)
        sdraw.ellipse((x - r, y - r, x + r, y + r), fill=(255, 250, 235, alpha))
    # A few bigger sparkles.
    for x, y in [(150, 120), (840, 90), (760, 250), (240, 260), (900, 330)]:
        sdraw.line((x - 9, y, x + 9, y), fill=(255, 245, 220, 210), width=2)
        sdraw.line((x, y - 9, x, y + 9), fill=(255, 245, 220, 210), width=2)
    canvas = Image.alpha_composite(canvas.convert("RGBA"), stars)

    # Sun glow + disc at the horizon.
    glow = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse((512 - 260, 640 - 260, 512 + 260, 640 + 260), fill=(255, 150, 90, 120))
    glow = glow.filter(ImageFilter.GaussianBlur(90))
    canvas = Image.alpha_composite(canvas, glow)

    sun = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    sun_draw = ImageDraw.Draw(sun)
    for r in range(118, 0, -1):
        t = 1 - r / 118
        color = lerp((255, 236, 190), (255, 130, 84), t)
        sun_draw.ellipse((512 - r, 640 - r, 512 + r, 640 + r), fill=(*color, 255))
    canvas = Image.alpha_composite(canvas, sun)

    draw = ImageDraw.Draw(canvas, "RGBA")

    # Distant hills.
    hill_color = (70, 28, 92, 255)
    draw.polygon(
        [(0, 690), (120, 640), (260, 668), (380, 636), (520, 668), (700, 630), (860, 664), (1024, 628), (1024, 720), (0, 720)],
        fill=hill_color,
    )
    # Sigiriya-style rock on the left, a stupa on the right (both silhouettes).
    rock = (46, 20, 74, 255)
    draw.polygon(
        [(70, 700), (120, 640), (150, 600), (165, 560), (190, 548), (230, 556), (255, 590), (300, 640), (350, 700)],
        fill=rock,
    )
    draw.rounded_rectangle((735, 610, 865, 700), radius=46, fill=(52, 22, 78, 255))
    draw.ellipse((786, 566, 814, 616), fill=(52, 22, 78, 255))
    draw.rectangle((795, 540, 805, 600), fill=(52, 22, 78, 255))

    # Water shimmer below the horizon.
    for i in range(46):
        y = 705 + i * 6
        width = max(10, int(210 - i * 4.2 + rng.randint(-14, 14)))
        alpha = max(0, 150 - i * 3)
        x0 = 512 - width // 2 + rng.randint(-12, 12)
        draw.line((x0, y, x0 + width, y), fill=(255, 196, 130, alpha), width=2)

    # Dark foreground shoreline with palms.
    draw.polygon(
        [(0, 780), (160, 760), (330, 800), (512, 790), (690, 806), (860, 764), (1024, 782), (1024, 1024), (0, 1024)],
        fill=(16, 10, 40, 255),
    )
    palm_silhouette(draw, 105, 900, 420, 40, (14, 9, 36, 255))
    palm_silhouette(draw, 925, 910, 400, -36, (14, 9, 36, 255))

    # Lotus flowers in the bottom corners.
    lotus(draw, 180, 952, 1.15, (255, 150, 190, 255), (255, 220, 130, 255))
    lotus(draw, 852, 958, 1.05, (255, 160, 200, 255), (255, 220, 130, 255))
    lotus(draw, 512, 990, 0.7, (240, 140, 190, 230), (255, 220, 130, 240))

    # ----------------------------------------------------------- centre band
    # Soft dark plate behind the text for readability over the sunset.
    plate = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    pdraw = ImageDraw.Draw(plate)
    pdraw.rounded_rectangle((70, 372, 954, 672), radius=56, fill=(10, 8, 34, 120))
    plate = plate.filter(ImageFilter.GaussianBlur(22))
    canvas = Image.alpha_composite(canvas, plate)

    # WELCOME — big glowing teal gradient wordmark (anchor="ls" → baseline y).
    welcome_font = ImageFont.truetype(FONT_BLACK, 196)
    gradient_text(
        canvas,
        512,
        520,
        "WELCOME",
        welcome_font,
        (168, 255, 244),
        (28, 190, 232),
        tracking=10,
        stroke_width=7,
        stroke_fill=(8, 22, 60),
        glow=(64, 224, 236),
        glow_radius=20,
    )

    draw = ImageDraw.Draw(canvas, "RGBA")
    # Divider lines with a small diamond in the middle.
    draw.line((250, 552, 470, 552), fill=(255, 214, 140, 220), width=3)
    draw.line((554, 552, 774, 552), fill=(255, 214, 140, 220), width=3)
    draw.polygon([(512, 543), (522, 552), (512, 561), (502, 552)], fill=(255, 214, 140, 255))

    subtitle_font = ImageFont.truetype(FONT_BOLD, 58)
    draw_tracked_text(
        draw,
        512,
        620,
        "LANKA STRANGERS",
        subtitle_font,
        (255, 255, 255, 255),
        tracking=9,
        stroke_width=2,
        stroke_fill=(12, 16, 52),
    )
    tagline_font = ImageFont.truetype(FONT_REGULAR, 30)
    draw_tracked_text(
        draw,
        512,
        662,
        "Anonymous chat for Sri Lankans",
        tagline_font,
        (224, 248, 255, 255),
        tracking=2,
        stroke_width=2,
        stroke_fill=(10, 14, 48),
    )

    # Vignette for a finished, premium look.
    vignette = Image.new("L", (SIZE, SIZE), 0)
    vdraw = ImageDraw.Draw(vignette)
    vdraw.ellipse((-160, -160, SIZE + 160, SIZE + 160), fill=255)
    vignette = vignette.filter(ImageFilter.GaussianBlur(140))
    inverted = ImageChops.invert(vignette).point(lambda v: int(v * 0.55))
    dark = Image.new("RGBA", (SIZE, SIZE), (4, 4, 18, 255))
    canvas = Image.alpha_composite(
        canvas, Image.merge("RGBA", (*dark.split()[:3], inverted))
    )
    return canvas.convert("RGB")


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    image = build()
    image.save(OUT, "JPEG", quality=93, optimize=True, progressive=True)
    print(f"Saved {OUT} ({image.size[0]}x{image.size[1]})")


if __name__ == "__main__":
    main()
