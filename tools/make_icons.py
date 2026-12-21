"""Generate the app and browser-extension icons.

Run from the project root:  python tools/make_icons.py

Large sizes show a play triangle with a green download badge. At 24 px and
below the badge would be a blur, so those sizes use a single bold arrow.
Every icon is drawn at 1024 px and downscaled for clean anti-aliasing.
"""

from __future__ import annotations

import os

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = 1024  # master canvas size

TOP_LEFT = (59, 130, 246)  # blue-500
BOTTOM_RIGHT = (67, 56, 202)  # indigo-700
BADGE = (34, 197, 94)  # green-500
WHITE = (255, 255, 255, 255)


def _background() -> Image.Image:
    """Rounded square with a diagonal blue-to-indigo gradient."""
    gradient = Image.new("RGBA", (S, S))
    px = gradient.load()
    for y in range(S):
        for x in range(S):
            t = (x + y) / (2 * (S - 1))
            px[x, y] = tuple(
                round(a + (b - a) * t) for a, b in zip(TOP_LEFT, BOTTOM_RIGHT)
            ) + (255,)
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, S - 1, S - 1), radius=int(S * 0.225), fill=255
    )
    out = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    out.paste(gradient, (0, 0), mask)
    return out


def _rounded_triangle(draw: ImageDraw.ImageDraw, pts: list[tuple[float, float]], r: float) -> None:
    """Filled triangle with rounded corners: polygon plus a thick curved outline."""
    draw.polygon(pts, fill=WHITE)
    draw.line(pts + [pts[0]], fill=WHITE, width=int(r * 2), joint="curve")
    for x, y in pts:
        draw.ellipse((x - r, y - r, x + r, y + r), fill=WHITE)


def _arrow(draw: ImageDraw.ImageDraw, cx: float, top: float, bottom: float, w: float, color) -> None:
    """Down arrow: shaft from ``top`` and a head ending at ``bottom``."""
    head_h = (bottom - top) * 0.5
    shaft_w = w * 0.38
    draw.rounded_rectangle(
        (cx - shaft_w / 2, top, cx + shaft_w / 2, bottom - head_h + 2),
        radius=shaft_w * 0.3,
        fill=color,
    )
    draw.polygon(
        [(cx - w / 2, bottom - head_h), (cx + w / 2, bottom - head_h), (cx, bottom)],
        fill=color,
    )


def detailed_icon() -> Image.Image:
    bg = _background()
    img = bg.copy()
    d = ImageDraw.Draw(img)

    # Play triangle, up and left of centre to leave room for the badge.
    _rounded_triangle(
        d,
        [(S * 0.28, S * 0.21), (S * 0.28, S * 0.65), (S * 0.64, S * 0.43)],
        r=S * 0.04,
    )

    # Download badge. A gap of background colour (not a white ring) keeps it
    # visually separate from the triangle.
    cx, cy, rad = S * 0.73, S * 0.73, S * 0.19
    gap = S * 0.045
    cut = Image.new("L", (S, S), 0)
    ImageDraw.Draw(cut).ellipse(
        (cx - rad - gap, cy - rad - gap, cx + rad + gap, cy + rad + gap), fill=255
    )
    img.paste(bg, (0, 0), cut)
    d = ImageDraw.Draw(img)
    d.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=BADGE + (255,))
    _arrow(d, cx, cy - rad * 0.55, cy + rad * 0.58, rad * 0.95, WHITE)
    return img


def simple_icon() -> Image.Image:
    img = _background()
    d = ImageDraw.Draw(img)
    _arrow(d, S / 2, S * 0.17, S * 0.70, S * 0.62, WHITE)
    # Tray line under the arrow.
    d.rounded_rectangle((S * 0.20, S * 0.77, S * 0.80, S * 0.87), radius=S * 0.05, fill=WHITE)
    return img


def render(size: int, detailed: Image.Image, simple: Image.Image) -> Image.Image:
    source = detailed if size > 24 else simple
    return source.resize((size, size), Image.LANCZOS)


def main() -> None:
    detailed = detailed_icon()
    simple = simple_icon()

    assets = os.path.join(ROOT, "assets")
    ext_icons = os.path.join(ROOT, "browser-extension", "icons")

    render(256, detailed, simple).save(os.path.join(assets, "icon.png"))

    ico_sizes = [16, 24, 32, 48, 64, 128, 256]
    frames = [render(n, detailed, simple) for n in ico_sizes]
    frames[-1].save(
        os.path.join(assets, "icon.ico"),
        format="ICO",
        sizes=[(n, n) for n in ico_sizes],
        append_images=frames[:-1],
    )

    for n in (16, 48, 128):
        render(n, detailed, simple).save(os.path.join(ext_icons, f"icon{n}.png"))

    print("Icons written to assets/ and browser-extension/icons/")


if __name__ == "__main__":
    main()
