"""Line icons for the desktop UI, drawn with Pillow.

Icons are defined on a 24-unit grid with a 2-unit stroke, round caps and
round joins (the same conventions as common open-source line icon sets),
rendered at 4x and downscaled so they stay crisp at 14-20 px. Each icon is
returned as a CTkImage with a light- and a dark-theme colour.
"""

from __future__ import annotations

import math
from functools import lru_cache
from typing import Callable

import customtkinter as ctk
from PIL import Image, ImageDraw

import ui_theme as ui

GRID = 24
OVERSAMPLE = 4
Point = tuple[float, float]


class _Pen:
    """Draws on a 24-unit grid scaled to the target canvas."""

    def __init__(self, size: int, color: str, stroke: float = 2.0) -> None:
        self.k = size * OVERSAMPLE / GRID
        self.img = Image.new("RGBA", (size * OVERSAMPLE,) * 2, (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)
        self.color = color
        self.w = stroke * self.k

    def _p(self, p: Point) -> Point:
        return (p[0] * self.k, p[1] * self.k)

    def _cap(self, p: Point) -> None:
        x, y = self._p(p)
        r = self.w / 2
        self.d.ellipse((x - r, y - r, x + r, y + r), fill=self.color)

    def line(self, *pts: Point) -> None:
        self.d.line([self._p(p) for p in pts], fill=self.color, width=round(self.w), joint="curve")
        for p in pts:
            self._cap(p)

    def poly(self, *pts: Point) -> None:
        """Closed outline."""
        self.line(*pts, pts[0])

    def fill(self, *pts: Point) -> None:
        self.d.polygon([self._p(p) for p in pts], fill=self.color)
        self.poly(*pts)

    def rect(self, x0: float, y0: float, x1: float, y1: float, r: float = 2) -> None:
        self.d.rounded_rectangle(
            (*self._p((x0, y0)), *self._p((x1, y1))),
            radius=r * self.k,
            outline=self.color,
            width=round(self.w),
        )

    def erase_rect(self, x0: float, y0: float, x1: float, y1: float) -> None:
        """Clear an area (ImageDraw writes RGBA pixels without blending)."""
        self.d.rectangle((*self._p((x0, y0)), *self._p((x1, y1))), fill=(0, 0, 0, 0))

    def arc_arrow(self, cx: float, cy: float, r: float, start: float, end: float, head: float = 3.2) -> None:
        """Clockwise arc (degrees, y down) with an arrowhead at ``end``."""
        self.arc(cx, cy, r, start, end)
        t = math.radians(end)
        tip = (cx + r * math.cos(t), cy + r * math.sin(t))
        direction = (-math.sin(t), math.cos(t))
        perp = (-direction[1], direction[0])
        back = (tip[0] - direction[0] * head, tip[1] - direction[1] * head)
        self.line(
            (back[0] + perp[0] * head, back[1] + perp[1] * head),
            tip,
            (back[0] - perp[0] * head, back[1] - perp[1] * head),
        )

    def circle(self, cx: float, cy: float, r: float, filled: bool = False) -> None:
        box = (*self._p((cx - r, cy - r)), *self._p((cx + r, cy + r)))
        if filled:
            self.d.ellipse(box, fill=self.color)
        else:
            self.d.ellipse(box, outline=self.color, width=round(self.w))

    def arc(self, cx: float, cy: float, r: float, start: float, end: float) -> None:
        """Arc in degrees, clockwise from 3 o'clock, with round caps."""
        box = (*self._p((cx - r, cy - r)), *self._p((cx + r, cy + r)))
        self.d.arc(box, start, end, fill=self.color, width=round(self.w))
        for a in (start, end):
            t = math.radians(a)
            self._cap((cx + r * math.cos(t), cy + r * math.sin(t)))


def _download(p: _Pen) -> None:
    p.line((12, 4), (12, 15))
    p.line((7, 10.5), (12, 15.5), (17, 10.5))
    p.line((5, 20), (19, 20))


def _settings(p: _Pen) -> None:
    # Sliders: three tracks with knobs at different positions.
    for y, x in ((6, 15), (12, 8), (18, 13)):
        p.line((4, y), (x - 2.5, y))
        p.line((x + 2.5, y), (20, y))
        p.circle(x, y, 2.2)


def _link(p: _Pen) -> None:
    p.arc(8, 16, 4.5, 45, 225)
    p.arc(16, 8, 4.5, 225, 405)
    p.line((4.8, 12.8), (8, 9.6))
    p.line((11.2, 19.2), (14.4, 16))
    p.line((12.8, 4.8), (9.6, 8))
    p.line((19.2, 11.2), (16, 14.4))
    p.line((9, 15), (15, 9))


def _paste(p: _Pen) -> None:
    p.rect(5, 4.5, 19, 21, 2.5)
    p.erase_rect(7.5, 1, 16.5, 8.5)
    p.rect(9, 2.5, 15, 7, 1.5)


def _close(p: _Pen) -> None:
    p.line((6, 6), (18, 18))
    p.line((18, 6), (6, 18))


def _refresh(p: _Pen) -> None:
    p.arc_arrow(12, 12, 7.5, 340, 640, head=2.8)


def _plus(p: _Pen) -> None:
    p.line((12, 5), (12, 19))
    p.line((5, 12), (19, 12))


def _folder(p: _Pen) -> None:
    p.poly((3, 6.5), (3, 18.5), (21, 18.5), (21, 8.5), (12, 8.5), (10, 5.5), (4, 5.5))


def _external(p: _Pen) -> None:
    p.line((13, 4), (20, 4), (20, 11))
    p.line((20, 4), (11, 13))
    p.line((17, 14), (17, 19), (5, 19), (5, 7), (10, 7))


def _chevron_right(p: _Pen) -> None:
    p.line((9.5, 6), (15.5, 12), (9.5, 18))


def _chevron_down(p: _Pen) -> None:
    p.line((6, 9.5), (12, 15.5), (18, 9.5))


def _arrow_up(p: _Pen) -> None:
    p.line((12, 19), (12, 5))
    p.line((6.5, 10.5), (12, 5), (17.5, 10.5))


def _arrow_down(p: _Pen) -> None:
    p.line((12, 5), (12, 19))
    p.line((6.5, 13.5), (12, 19), (17.5, 13.5))


def _play(p: _Pen) -> None:
    p.fill((8, 5.5), (18.5, 12), (8, 18.5))


def _trash(p: _Pen) -> None:
    p.line((4, 7), (20, 7))
    p.line((9.5, 7), (9.5, 4.5), (14.5, 4.5), (14.5, 7))
    p.line((6.5, 7), (7.5, 20), (16.5, 20), (17.5, 7))


def _list(p: _Pen) -> None:
    for y in (6, 12, 18):
        p.circle(5, y, 0.9, filled=True)
        p.line((9, y), (20, y))


def _stop(p: _Pen) -> None:
    p.rect(6, 6, 18, 18, 2.5)


def _rotate(p: _Pen) -> None:
    # Retry: the refresh arrow, mirrored in render() to run counter-clockwise.
    _refresh(p)


_DRAW: dict[str, Callable[[_Pen], None]] = {
    "download": _download,
    "settings": _settings,
    "link": _link,
    "paste": _paste,
    "close": _close,
    "refresh": _refresh,
    "plus": _plus,
    "folder": _folder,
    "external": _external,
    "chevron_right": _chevron_right,
    "chevron_down": _chevron_down,
    "arrow_up": _arrow_up,
    "arrow_down": _arrow_down,
    "play": _play,
    "trash": _trash,
    "list": _list,
    "stop": _stop,
    "retry": _rotate,
}


_MIRRORED = {"retry"}


def render(name: str, size: int, color: str, stroke: float = 2.0) -> Image.Image:
    pen = _Pen(size, color, stroke)
    _DRAW[name](pen)
    img = pen.img
    if name in _MIRRORED:
        img = img.transpose(Image.FLIP_LEFT_RIGHT)
    return img.resize((size, size), Image.LANCZOS)


@lru_cache(maxsize=None)
def get(
    name: str,
    size: int = 16,
    color: tuple[str, str] = ui.TEXT,
    stroke: float = 2.0,
) -> ctk.CTkImage:
    """CTkImage for ``name`` in the given (light, dark) colour pair."""
    light = render(name, size, color[0], stroke)
    dark = render(name, size, color[1], stroke)
    return ctk.CTkImage(light_image=light, dark_image=dark, size=(size, size))


def names() -> list[str]:
    return sorted(_DRAW)
