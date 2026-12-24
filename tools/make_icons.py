"""Generate the app and browser-extension icons.

Run from the project root:  python tools/make_icons.py

The mark is a rounded, downward-pointing play triangle resting on a
baseline: "media" and "download" in one shape. It is simple enough to stay
legible at 16 px, so every size uses the same drawing. The background is a
violet squircle that matches the app's accent colour (see ui_theme.py).
Everything is drawn on a 1024 px canvas and downscaled for clean edges.
"""

from __future__ import annotations

import math
import os

from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = 1024  # master canvas size

TOP = (142, 128, 255)  # light violet
BOTTOM = (84, 62, 226)  # deep indigo-violet
WHITE = (255, 255, 255, 255)


def _squircle_mask(size: int, radius_ratio: float = 0.235) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, size - 1, size - 1), radius=int(size * radius_ratio), fill=255
    )
    return mask


def _background() -> Image.Image:
    """Vertical-diagonal violet gradient with a soft top highlight."""
    grad = Image.new("RGB", (S, S))
    px = grad.load()
    for y in range(S):
        for x in range(S):
            # Mostly vertical, slightly diagonal.
            t = min(1.0, max(0.0, (0.8 * y + 0.2 * x) / (S - 1)))
            t = t * t * (3 - 2 * t)  # smoothstep for a gentler midtone
            px[x, y] = tuple(round(a + (b - a) * t) for a, b in zip(TOP, BOTTOM))
    img = grad.convert("RGBA")

    # Soft light from the top edge gives the tile some depth.
    glow = Image.new("L", (S, S), 0)
    ImageDraw.Draw(glow).ellipse((-S * 0.3, -S * 0.75, S * 1.3, S * 0.45), fill=70)
    glow = glow.filter(ImageFilter.GaussianBlur(S * 0.08))
    img = Image.composite(Image.new("RGBA", (S, S), WHITE), img, glow)

    out = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    out.paste(img, (0, 0), _squircle_mask(S))
    return out


def _rounded_polygon(pts: list[tuple[float, float]], r: float, steps: int = 24) -> list[tuple[float, float]]:
    """Polygon outline with every corner replaced by a circular arc of radius r."""
    out: list[tuple[float, float]] = []
    n = len(pts)
    for i in range(n):
        p0, p1, p2 = pts[i - 1], pts[i], pts[(i + 1) % n]
        v1 = (p0[0] - p1[0], p0[1] - p1[1])
        v2 = (p2[0] - p1[0], p2[1] - p1[1])
        l1, l2 = math.hypot(*v1), math.hypot(*v2)
        u1 = (v1[0] / l1, v1[1] / l1)
        u2 = (v2[0] / l2, v2[1] / l2)
        angle = math.acos(max(-1.0, min(1.0, u1[0] * u2[0] + u1[1] * u2[1])))
        dist = r / math.tan(angle / 2)
        a = (p1[0] + u1[0] * dist, p1[1] + u1[1] * dist)
        b = (p1[0] + u2[0] * dist, p1[1] + u2[1] * dist)
        bis = (u1[0] + u2[0], u1[1] + u2[1])
        bl = math.hypot(*bis)
        centre_dist = r / math.sin(angle / 2)
        c = (p1[0] + bis[0] / bl * centre_dist, p1[1] + bis[1] / bl * centre_dist)
        start = math.atan2(a[1] - c[1], a[0] - c[0])
        end = math.atan2(b[1] - c[1], b[0] - c[0])
        sweep = end - start
        while sweep > math.pi:
            sweep -= 2 * math.pi
        while sweep < -math.pi:
            sweep += 2 * math.pi
        for k in range(steps + 1):
            t = start + sweep * k / steps
            out.append((c[0] + r * math.cos(t), c[1] + r * math.sin(t)))
    return out


def _mark(draw: ImageDraw.ImageDraw, color) -> None:
    """Down-pointing play triangle above a pill-shaped baseline."""
    tri = [(S * 0.265, S * 0.235), (S * 0.735, S * 0.235), (S * 0.50, S * 0.600)]
    draw.polygon(_rounded_polygon(tri, S * 0.07), fill=color)
    draw.rounded_rectangle(
        (S * 0.265, S * 0.680, S * 0.735, S * 0.775), radius=S * 0.0475, fill=color
    )


def master_icon() -> Image.Image:
    img = _background()
    # A faint shadow under the mark lifts it off the gradient.
    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    _mark(ImageDraw.Draw(shadow), (30, 16, 90, 90))
    shadow = shadow.transform(
        (S, S), Image.AFFINE, (1, 0, 0, 0, 1, -S * 0.018)
    ).filter(ImageFilter.GaussianBlur(S * 0.02))
    img = Image.alpha_composite(img, shadow)
    # Keep the shadow inside the tile.
    clipped = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    clipped.paste(img, (0, 0), _squircle_mask(S))
    _mark(ImageDraw.Draw(clipped), WHITE)
    return clipped


def render(master: Image.Image, size: int) -> Image.Image:
    return master.resize((size, size), Image.LANCZOS)


def main() -> None:
    master = master_icon()
    assets = os.path.join(ROOT, "assets")
    ext_icons = os.path.join(ROOT, "browser-extension", "icons")

    render(master, 512).save(os.path.join(assets, "logo.png"))
    render(master, 256).save(os.path.join(assets, "icon.png"))

    ico_sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    frames = [render(master, n) for n in ico_sizes]
    frames[-1].save(
        os.path.join(assets, "icon.ico"),
        format="ICO",
        sizes=[(n, n) for n in ico_sizes],
        append_images=frames[:-1],
    )

    for n in (16, 32, 48, 128):
        render(master, n).save(os.path.join(ext_icons, f"icon{n}.png"))

    print("Icons written to assets/ and browser-extension/icons/")


if __name__ == "__main__":
    main()
