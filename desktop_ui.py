"""Desktop appearance and the event-driven floating transfer display."""
from __future__ import annotations

import sys
import tkinter as tk
from time import monotonic

import customtkinter as ctk

import ui_theme as ui

# Pair light and dark accents with their hover and selected-surface colours.
PALETTES = {
    "violet": (ui.ACCENT, ui.ACCENT_HOVER, ui.SEG_SELECTED),
    "blue": (("#125EBB", "#80BFFF"), ("#104F9D", "#A2D4FF"), ("#FFFFFF", "#314F73")),
    "mint": (("#08705F", "#68DFC0"), ("#03594A", "#91ECD5"), ("#FFFFFF", "#275750")),
    "rose": (("#B12D65", "#FF96BC"), ("#93204E", "#FFB1CB"), ("#FFFFFF", "#693954")),
    "amber": (("#99500D", "#FFBE66"), ("#813D06", "#FFD49B"), ("#FFFFFF", "#644931")),
}
MATERIALS = {"solid": 1, "mica": 2, "acrylic": 3}


def preferences(raw: dict) -> dict:
    """Validate the nested appearance settings, including older config files."""
    if not isinstance(raw, dict):
        raw = {}
    def choice(key, choices, default):
        value = raw.get(key)
        return value if type(value) is type(default) and value in choices else default

    return {
        "accent": choice("accent", PALETTES, "violet"),
        "material": choice("material", MATERIALS, "mica"),
        "opacity": choice("opacity", (80, 85, 90, 95, 100), 100),
        "radius": choice("radius", (8, 16, 24), 24),
        "motion": choice("motion", (True, False), True),
        "island": choice("island", (True, False), True),
    }


def supports_glass():
    return sys.platform == "win32" and sys.getwindowsversion().build >= 22621


def apply_backdrop(window, material):
    """Request a Windows 11 system backdrop on Tk's native wrapper window."""
    if not supports_glass():
        return False
    import ctypes as c
    from ctypes import wintypes
    try:
        dwm = c.windll.dwmapi
        wrapper = c.windll.user32.GetAncestor
        wrapper.argtypes = (wintypes.HWND, wintypes.UINT)
        wrapper.restype = wintypes.HWND
        hwnd = wintypes.HWND(wrapper(window.winfo_id(), 2))
        def attribute(key, value):
            data = c.c_int(value)
            return dwm.DwmSetWindowAttribute(hwnd, key, c.byref(data), c.sizeof(data))

        attribute(20, int(ctk.get_appearance_mode() == "Dark"))
        attribute(33, 2)  # DWMWCP_ROUND
        if attribute(38, MATERIALS[material]) != 0:
            return False
        # Tk paints opaque GDI controls. Extending glass underneath those
        # brightens their colours, so reserve the native title bar and outermost pixel.
        scale = window._get_window_scaling() if material != "solid" else 0
        edge = round(1 * scale)
        margins = (c.c_int * 4)(edge, edge, edge, edge)
        return dwm.DwmExtendFrameIntoClientArea(hwnd, c.byref(margins)) == 0
    except (AttributeError, OSError):
        return False


class Tween:
    """One cancellable transition, with no timer when the UI is resting."""
    def __init__(self, owner):
        self.owner = owner
        self.timer = None

    def stop(self):
        if self.timer is not None:
            self.owner.after_cancel(self.timer)
            self.timer = None

    def start(self, enabled, draw, duration=0.17):
        self.stop()
        if not enabled:
            draw(1.0)
            return
        start = monotonic()
        def step():
            self.timer = None
            t = min(1.0, (monotonic() - start) / duration)
            draw(1 - (1 - t) ** 3)
            if t < 1:
                self.timer = self.owner.after(16, step)
        step()


def button_motion(button, app):
    """Short colour transition using the current palette, stopped on leave."""
    tween = Tween(button)

    resting = None

    def enter(_event):
        nonlocal resting
        if not app.appearance["motion"]:
            return
        base = resting or button.cget("fg_color")
        target = button.cget("hover_color")
        if not isinstance(base, tuple) or not isinstance(target, tuple):
            return
        def paint(t):
            def mix(a, b):
                channels = (round(int(a[i:i+2], 16)*(1-t) + int(b[i:i+2], 16)*t)
                            for i in (1, 3, 5))
                return "#" + "".join(f"{v:02x}" for v in channels)
            button.configure(fg_color=tuple(mix(a, b) for a, b in zip(base, target)))
        resting = base
        tween.start(True, paint, 0.12)

    def leave(_event):
        nonlocal resting
        tween.stop()
        if resting is not None:
            button.configure(fg_color=resting)
            resting = None

    button.bind("<Enter>", enter)
    button.bind("<Leave>", leave)


def tint(pair):
    return pair[int(ctk.get_appearance_mode() == "Dark")]


class Ring(tk.Canvas):
    def __init__(self, parent, scale):
        self.side = round(52 * scale)
        super().__init__(parent, width=self.side, height=self.side, highlightthickness=0)
        inset = round(4 * scale)
        bounds = (inset, inset, self.side - inset, self.side - inset)
        self.track = self.create_oval(*bounds, width=inset)
        self.arc = self.create_arc(*bounds, start=90, style="arc", width=inset)
        self.label = self.create_text(self.side / 2, self.side / 2,
                                      font=(ui.FONT_FAMILY, -round(11 * scale), "bold"))
        self.last = None

    def set(self, fraction, accent):
        percent = round(100 * min(1, max(0, fraction)))
        key = (percent, tint(accent), tint(ui.SURFACE_2))
        if key == self.last:
            return
        self.last = key
        self.configure(bg=tint(ui.SURFACE_2))
        self.itemconfigure(self.track, outline=tint(ui.BORDER_STRONG))
        self.itemconfigure(self.arc, outline=tint(accent), extent=-min(359.99, 3.6 * percent))
        self.itemconfigure(self.label, text=f"{percent}%", fill=tint(ui.TEXT))


class TransferIsland:
    """A small, independent window. The main Tk loop owns all updates."""
    def __init__(self, app):
        self.app = app
        self.window = None
        self.tween = Tween(app)
        self.expanded = False
        self.dismissed = False
        self.position = None
        self.origin = None
        self.last = None

    def close(self):
        self.origin = None
        self.tween.stop()
        if self.window is not None:
            self.window.destroy()
            self.window = None
        self.last = None
        self.expanded = False

    def _create(self):
        w = self.window = tk.Toplevel(self.app)
        w.withdraw()
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        self.base = "#010203" if sys.platform == "win32" else tint(ui.BG)
        if sys.platform == "win32":
            w.attributes("-transparentcolor", self.base)
        self.canvas = tk.Canvas(w, bg=self.base, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<ButtonPress-1>", self._down)
        self.canvas.bind("<B1-Motion>", self._drag)
        self.canvas.bind("<ButtonRelease-1>", self._up)
        w.bind("<Escape>", lambda _: self._dismiss())
        self.scale = self.app._get_window_scaling()
        self.size = (230, 46)
        if self.position is None:
            self.position = (w.winfo_screenwidth() // 2, round(22 * self.scale))
        self._resize(*self.size)
        w.deiconify()

    def _down(self, event):
        self.origin = (event.x_root, event.y_root, *self.position)
        self.moved = False

    def _drag(self, event):
        if self.origin is None:
            return
        x, y, cx, top = self.origin
        dx, dy = event.x_root - x, event.y_root - y
        if abs(dx) + abs(dy) > 4:
            self.moved = True
            self.position = (cx + dx, top + dy)
            self._resize(*self.size)

    def _up(self, event):
        if self.origin is None:
            return
        self.origin = None
        if self.moved:
            return
        x = event.x / self.scale
        if x >= self.size[0] - 34 and event.y / self.scale <= 44:
            self._dismiss()
        elif self.expanded and event.y / self.scale > 48:
            self.app._show_transfers()
        else:
            self.expanded = not self.expanded
            self._animate()

    def _dismiss(self):
        self.dismissed = True
        self.close()

    def _animate(self):
        a, b = self.size
        rows = len(self.data[2])
        row_height = 48 if rows > 1 else 28
        width, height = (376, 82 + rows * row_height) if self.expanded else (290, 46)
        self.tween.start(self.app.appearance["motion"], lambda t: self._resize(
            round(a + (width - a) * t), round(b + (height - b) * t)))

    def _resize(self, width, height):
        self.size = (width, height)
        w = self.window
        x, y = self.position
        sw, sh = w.winfo_screenwidth(), w.winfo_screenheight()
        pw, ph = round(width * self.scale), round(height * self.scale)
        x = max(0, min(sw - pw, x - pw // 2))
        y = max(0, min(sh - ph, y))
        w.geometry(f"{pw}x{ph}+{x}+{y}")
        self._draw()

    def sync(self):
        app = self.app
        jobs = list(app._jobs.values())
        if not jobs:
            self.dismissed = False
        if not jobs or self.dismissed or not app.appearance["island"]:
            self.close()
            return
        percent = round(100 * sum(j.percent for j in jobs) / len(jobs))
        name = jobs[0].title if len(jobs) == 1 else app._t("active_count", count=len(jobs))
        rows = tuple(
            (round(100 * job.percent), job.title, app._job_row_text(job)) for job in jobs
        )
        self.data = (percent, name, rows, app._t("open_queue"),
                     app.accent[1], app.appearance["radius"], app.appearance["opacity"])
        if self.window is None:
            self._create()
            self._animate()
        elif self.expanded and self.last and len(rows) != len(self.last[2]):
            self._animate()
        if self.last != self.data:
            previous = self.last
            self.last = self.data
            if not previous or previous[-1] != self.data[-1]:
                self.window.attributes("-alpha", self.data[-1] / 100)
            # The closed pill has no speed/ETA labels. Avoid a repaint on
            # every network block when only those hidden details changed.
            if self.expanded or not previous or previous[:2] != self.data[:2] or previous[4:] != self.data[4:]:
                self._draw()

    def _draw(self):
        c = self.canvas
        c.delete("all")
        s = self.scale
        w, h = self.size
        pct, name, rows, action, accent, radius, _ = self.data
        r = min(radius, h / 2)
        def pill(x, y, width, height, radius, color):
            c.create_line((x+radius)*s, (y+height/2)*s, (x+width-radius)*s,
                          (y+height/2)*s, width=height*s, capstyle="round", fill=color)
        def label(x, y, text, size, color, bold=False, limit=None):
            text = " ".join(text.split())[:70]
            item = c.create_text(x*s, y*s, anchor="w", text=text, fill=color,
                font=(ui.FONT_FAMILY, -round(size*s), "bold" if bold else "normal"))
            if limit:
                if c.bbox(item)[2] > limit*s:
                    lo, hi = 0, len(text)
                    while lo < hi:
                        mid = (lo + hi + 1) // 2
                        c.itemconfigure(item, text=text[:mid]+"…")
                        if c.bbox(item)[2] <= limit*s:
                            lo = mid
                        else:
                            hi = mid - 1
                    c.itemconfigure(item, text=text[:lo]+"…")
        bg = "#17172C"
        # Round the four corners independently of the current height.
        c.create_rectangle(r*s, 0, (w-r)*s, h*s, fill=bg, outline="")
        c.create_rectangle(0, r*s, w*s, (h-r)*s, fill=bg, outline="")
        for x in (r, w-r):
            for y in (r, h-r):
                c.create_oval((x-r)*s, (y-r)*s, (x+r)*s, (y+r)*s, fill=bg, outline="")
        label(16, 22, f"{pct}%", 14, accent, True)
        label(65, 22, name, 13, "#FAFAFF", True, w-42)
        label(w-26, 21, "×", 18, "#CAC9DD")
        if h > 65:
            pill(18, 44, w-36, 4, 2, "#3B3B57")
            if pct:
                pill(18, 44, max(5,(w-36)*pct/100), 4, 2, accent)
            y = 65
            for percent, title, detail in rows:
                if len(rows) > 1:
                    label(18, y, f"{percent}%", 12, accent, True)
                    label(62, y, title, 12, "#FAFAFF", True, w-14)
                    y += 20
                label(18, y, detail, 12, "#DCDCEF", limit=w-14)
                y += 28
            label(18, y-4, action+"  ›", 12, accent, True)


def appearance_dialog(app):
    """Stage edits until Apply so closing the dialog cancels the changes."""
    tr = app._t
    dialog = ctk.CTkToplevel(app)
    dialog.title(tr("appearance"))
    dialog.transient(app)
    dialog.resizable(False, False)
    dialog.grid_columnconfigure(1, weight=1)
    dialog.geometry(f"+{max(0, app.winfo_rootx()+40)}+{max(0, app.winfo_rooty()+30)}")
    settings = app.appearance.copy()
    accent, hover, selected = PALETTES[settings["accent"]]

    def caption(row, key):
        ctk.CTkLabel(dialog, text=tr(key), anchor="w").grid(
            row=row, column=0, sticky="w", padx=(22, 14), pady=9)

    ctk.CTkLabel(dialog, text=tr("appearance"), font=ui.font(19, "bold")).grid(
        row=0, column=0, columnspan=2, padx=22, pady=(18, 8), sticky="w")
    caption(1, "accent")
    palette = ctk.CTkFrame(dialog, fg_color="transparent")
    palette.grid(row=1, column=1, sticky="w", padx=(0, 20))
    swatches = {}
    def select(name):
        settings["accent"] = name
        for key, button in swatches.items():
            button.configure(text="✓" if key == name else "")
    for name, (shade, over, _) in PALETTES.items():
        button = ctk.CTkButton(palette, text="", width=34, height=34, corner_radius=17,
            fg_color=shade, hover_color=over, command=lambda n=name: select(n))
        button.pack(side="left", padx=4)
        swatches[name] = button
    select(settings["accent"])

    def options(row, key, mapping):
        caption(row, key)
        selector = ctk.CTkSegmentedButton(dialog, values=list(mapping), selected_color=selected,
            command=lambda name: settings.update({key: mapping[name]}))
        selector.set(next(k for k, v in mapping.items() if v == settings[key]))
        selector.grid(row=row, column=1, padx=(0, 22), sticky="ew")

    materials = {tr("solid"): "solid"}
    if supports_glass():
        materials.update({"Mica": "mica", "Acrylic": "acrylic"})
    else:
        settings["material"] = "solid"
    options(2, "material", materials)
    options(3, "opacity", {f"{v}%": v for v in (80, 85, 90, 95, 100)})
    options(4, "radius", {f"{v} px": v for v in (8, 16, 24)})
    for row, key in enumerate(("motion", "island"), 5):
        var = ctk.BooleanVar(dialog, value=settings[key])
        ctk.CTkSwitch(dialog, text=tr(key), variable=var, progress_color=accent,
            command=lambda k=key, v=var: settings.update({k: v.get()})).grid(
                row=row, column=0, columnspan=2, sticky="w", padx=22, pady=6)
    ctk.CTkLabel(dialog, text=tr("glass_note"), wraplength=390, justify="left",
                 text_color=ui.TEXT_MUTED, font=ui.font(12)).grid(
                     row=7, column=0, columnspan=2, padx=22, pady=8, sticky="w")
    def apply():
        dialog.destroy()
        app._apply_preferences(settings)
    ctk.CTkButton(dialog, text=tr("apply_style"), command=apply, height=36,
                  fg_color=accent, hover_color=hover).grid(
        row=8, column=0, columnspan=2, padx=22, pady=(6, 20), sticky="ew")
    dialog.bind("<Escape>", lambda _: dialog.destroy())
    dialog.grab_set()


class ActivityTabs(ctk.CTkFrame):
    """A full-width switch above one visible page, without floating tab borders."""
    def __init__(self, parent, names):
        super().__init__(parent, fg_color=ui.SURFACE, corner_radius=0)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self.pages = {}
        self.selector = ctk.CTkSegmentedButton(
            self, values=list(names), command=self.set, font=ui.font(13, "bold"),
            height=38, corner_radius=12, border_width=4, dynamic_resizing=False,
        )
        self.selector.grid(row=0, column=0, sticky="ew", pady=(0, 12))

    def add(self, name):
        page = ctk.CTkFrame(self, fg_color=ui.SURFACE, corner_radius=0)
        self.pages[name] = page
        return page

    def get(self):
        return self.selector.get()

    def set(self, name):
        for key, page in self.pages.items():
            if key == name:
                page.grid(row=1, column=0, sticky="nsew")
            else:
                page.grid_remove()
        self.selector.set(name)

    def rename(self, old, new):
        self.pages = {new if k == old else k: v for k, v in self.pages.items()}
        self.selector.configure(values=list(self.pages))
