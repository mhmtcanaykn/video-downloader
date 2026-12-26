"""Visual design tokens and CustomTkinter theme for the desktop app.

Every colour is a (light, dark) pair, the form CustomTkinter accepts for
appearance-aware widgets. Widget defaults are written straight into
``ThemeManager.theme`` so no theme JSON has to ship with the executable.
"""

from __future__ import annotations

import sys

import customtkinter as ctk

# ── Palette ──────────────────────────────────────────────────────────────
# Light and dark tints for the individual floating panels.
BG = ("#E9E8F1", "#141526")
SURFACE = BG
DOCK = ("#F4F3F8", "#25243A")
SURFACE_2 = ("#DEDEE9", "#36364B")
INPUT = ("#DADAE6", "#303045")
BORDER = ("#D1D1DF", "#35364D")
BORDER_STRONG = ("#BBBCCC", "#4D4F67")

TEXT = ("#1B1B34", "#F6F5FF")
TEXT_MUTED = ("#525771", "#C2C2D8")
TEXT_FAINT = ("#636881", "#AAA9BC")
ON_ACCENT = ("#FFFFFF", "#14112A")
ON_SOLID = ("#FFFFFF", "#FFFFFF")

ACCENT = ("#5C48C5", "#998AFF")
ACCENT_HOVER = ("#4937AE", "#AEA2FF")
ACCENT_SOFT = ("#E5DFFF", "#3E3669")

SUCCESS = ("#15803D", "#4ADE80")
SUCCESS_SOFT = ("#DCFCE7", "#12261A")
WARN = ("#B45309", "#FBBF24")
WARN_SOFT = ("#FEF3C7", "#2A2110")
WARN_SOLID = ("#AE5108", "#AE5108")
WARN_SOLID_HOVER = ("#B45309", "#B45309")
DANGER = ("#DC2626", "#F87171")
DANGER_SOFT = ("#FEE2E2", "#2C1517")
DANGER_SOLID = ("#DC2626", "#DC2626")
DANGER_SOLID_HOVER = ("#B91C1C", "#B91C1C")

SWITCH_OFF = ("#ADB2CC", "#565976")

# Segmented controls: a recessed track with a raised selected pill.
SEG_TRACK = ("#E4E6F3", "#25263B")
SEG_SELECTED = ("#FFFFFF", "#49475F")
SEG_HOVER = ("#D9DBEE", "#414460")

RADIUS_CARD = 24
RADIUS_CONTROL = 14

if sys.platform.startswith("win"):
    FONT_FAMILY = "Segoe UI"
elif sys.platform == "darwin":
    FONT_FAMILY = "SF Pro Text"
else:
    FONT_FAMILY = "Roboto"


def font(size: int = 13, weight: str = "normal") -> ctk.CTkFont:
    return ctk.CTkFont(family=FONT_FAMILY, size=size, weight=weight)


# CustomTkinter polls the OS theme every 30 ms and the DPI every 100 ms, even
# when the window is hidden in the tray. Once a second is plenty for both.
TRACKER_INTERVAL_MS = 1000


def apply_theme() -> None:
    """Load the built-in theme as a base, then override it with our tokens."""
    from customtkinter.windows.widgets.appearance_mode.appearance_mode_tracker import (
        AppearanceModeTracker,
    )
    from customtkinter.windows.widgets.scaling.scaling_tracker import ScalingTracker

    AppearanceModeTracker.update_loop_interval = TRACKER_INTERVAL_MS
    ScalingTracker.update_loop_interval = TRACKER_INTERVAL_MS
    ctk.set_default_color_theme("blue")
    theme = ctk.ThemeManager.theme

    def put(widget: str, **values: object) -> None:
        theme.setdefault(widget, {}).update(values)

    put("CTk", fg_color=BG)
    put("CTkToplevel", fg_color=BG)
    put(
        "CTkFrame",
        corner_radius=RADIUS_CARD,
        border_width=0,
        fg_color=SURFACE,
        top_fg_color=SURFACE_2,
        border_color=BORDER,
    )
    put(
        "CTkButton",
        corner_radius=RADIUS_CONTROL,
        border_width=0,
        fg_color=ACCENT,
        hover_color=ACCENT_HOVER,
        border_color=BORDER_STRONG,
        text_color=ON_ACCENT,
        text_color_disabled=TEXT_FAINT,
    )
    put("CTkLabel", text_color=TEXT)
    put(
        "CTkEntry",
        corner_radius=RADIUS_CONTROL,
        border_width=1,
        fg_color=INPUT,
        border_color=BORDER,
        text_color=TEXT,
        placeholder_text_color=TEXT_FAINT,
    )
    put(
        "CTkCheckBox",
        corner_radius=5,
        border_width=2,
        fg_color=ACCENT,
        border_color=BORDER_STRONG,
        hover_color=ACCENT_HOVER,
        checkmark_color=ON_ACCENT,
        text_color=TEXT,
        text_color_disabled=TEXT_FAINT,
    )
    put(
        "CTkSwitch",
        corner_radius=1000,
        border_width=3,
        button_length=0,
        fg_color=SWITCH_OFF,
        progress_color=ACCENT,
        button_color=("#FFFFFF", "#F4F4F7"),
        button_hover_color=("#FFFFFF", "#FFFFFF"),
        text_color=TEXT,
        text_color_disabled=TEXT_FAINT,
    )
    put(
        "CTkProgressBar",
        corner_radius=1000,
        border_width=0,
        fg_color=SURFACE_2,
        progress_color=ACCENT,
    )
    put(
        "CTkOptionMenu",
        corner_radius=RADIUS_CONTROL,
        fg_color=SURFACE_2,
        button_color=SURFACE_2,
        button_hover_color=BORDER,
        text_color=TEXT,
        text_color_disabled=TEXT_FAINT,
    )
    put(
        "CTkScrollbar",
        corner_radius=1000,
        border_spacing=4,
        fg_color="transparent",
        button_color=BORDER_STRONG,
        button_hover_color=TEXT_FAINT,
    )
    put(
        "CTkSegmentedButton",
        corner_radius=RADIUS_CONTROL,
        border_width=3,
        fg_color=SEG_TRACK,
        selected_color=SEG_SELECTED,
        selected_hover_color=SEG_SELECTED,
        unselected_color=SEG_TRACK,
        unselected_hover_color=SEG_HOVER,
        text_color=TEXT,
        text_color_disabled=TEXT_FAINT,
    )
    put(
        "CTkTextbox",
        corner_radius=RADIUS_CONTROL,
        border_width=0,
        fg_color=INPUT,
        text_color=TEXT,
        scrollbar_button_color=BORDER_STRONG,
        scrollbar_button_hover_color=TEXT_FAINT,
    )
    put("CTkScrollableFrame", label_fg_color=SURFACE_2)
    put("DropdownMenu", fg_color=SURFACE, hover_color=SURFACE_2, text_color=TEXT)
    theme["CTkFont"] = {"family": FONT_FAMILY, "size": 13, "weight": "normal"}


def secondary_button() -> dict:
    """Filled, low-emphasis button."""
    return {
        "fg_color": SURFACE_2,
        "hover_color": SEG_HOVER,
        "border_width": 0,
        "border_color": BORDER_STRONG,
        "text_color": TEXT,
    }


def ghost_button(text_color: tuple[str, str] = TEXT_MUTED, hover=SURFACE_2) -> dict:
    """Borderless button that only shows a background on hover."""
    return {
        "fg_color": "transparent",
        "hover_color": hover,
        "border_width": 0,
        "text_color": text_color,
    }


def badge(kind: str) -> dict:
    """Soft-tinted pill colours for status badges."""
    pairs = {
        "accent": (ACCENT_SOFT, ACCENT),
        "success": (SUCCESS_SOFT, SUCCESS),
        "warn": (WARN_SOFT, WARN),
        "danger": (DANGER_SOFT, DANGER),
        "neutral": (SURFACE_2, TEXT_MUTED),
    }
    bg, fg = pairs.get(kind, pairs["neutral"])
    return {"fg_color": bg, "text_color": fg}


def add_focus_ring(entry: ctk.CTkEntry) -> None:
    """Tint an entry's border with the accent while it has keyboard focus."""
    def highlight(_event):
        entry.configure(border_color=getattr(entry.winfo_toplevel(), "accent", ACCENT))

    entry.bind("<FocusIn>", highlight, add="+")
    entry.bind("<FocusOut>", lambda _e: entry.configure(border_color=BORDER), add="+")
