from __future__ import annotations

import io
import json
import os
import platform as sys_platform
import re
import subprocess
import sys
import threading
import urllib.request
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from tkinter import PhotoImage, filedialog

import customtkinter as ctk

try:
    import pystray
    from PIL import Image as PILImage

    TRAY_AVAILABLE = True
except Exception:
    pystray = None  # type: ignore[assignment]
    PILImage = None  # type: ignore[assignment]
    TRAY_AVAILABLE = False

from bridge import ALLOWED_MEDIA_TYPES, ALLOWED_QUALITIES, DEFAULT_PORT, LocalBridgeServer
from downloader import (
    ALLOWED_AUDIO_BITRATES,
    ALLOWED_COOKIE_BROWSERS,
    DEFAULT_CONCURRENT_FRAGMENTS,
    DEFAULT_PARALLEL_DOWNLOADS,
    MAX_CONCURRENT_FRAGMENTS,
    MAX_PARALLEL_DOWNLOADS,
    MIN_CONCURRENT_FRAGMENTS,
    MIN_PARALLEL_DOWNLOADS,
    RATE_LIMIT_CHOICES_MBPS,
    DownloadCancelled,
    DownloadOptions,
    MediaInfo,
    ProgressInfo,
    clamp_concurrent_fragments,
    clamp_parallel_downloads,
    clamp_rate_limit_mbps,
    per_download_rate_limit,
    detect_platform,
    download_media,
    fetch_media_info,
    is_ffmpeg_available,
    is_valid_http_url,
    parse_batch_urls,
    parse_timestamp_to_seconds,
)
from i18n import LANGUAGE_CODES, SUPPORTED_LANGUAGES, tr
import icons
import desktop_ui as desktop
import ui_theme as ui

QUALITY_VALUES_CANONICAL = ["En İyi", "2160p", "1440p", "1080p", "720p", "480p", "360p"]
ALLOWED_THEMES = {"dark", "light", "system"}
MAX_LOG_LINES = 500
MAX_HISTORY_ITEMS = 100
# Each history row is ~8 widgets; building all 100 at once took seconds and
# ~20 MB, so rows are shown a page at a time.
HISTORY_PAGE_SIZE = 10
HISTORY_SEARCH_DELAY_MS = 250
THUMBNAIL_SIZE = (264, 148)
MAX_THUMBNAIL_BYTES = 2 * 1024 * 1024


def _ytdlp_version() -> str:
    """yt-dlp's version without importing yt-dlp itself (see downloader._LazyModule)."""
    loaded = sys.modules.get("yt_dlp.version")
    if loaded is not None:
        return str(getattr(loaded, "__version__", "?"))
    try:
        from importlib.metadata import version

        return version("yt-dlp")
    except Exception:
        return "?"


def _format_duration(seconds: int) -> str:
    if seconds <= 0:
        return ""
    mins, secs = divmod(seconds, 60)
    hours, mins = divmod(mins, 60)
    if hours:
        return f"{hours}:{mins:02d}:{secs:02d}"
    return f"{mins}:{secs:02d}"


def _format_filesize(size_bytes: int) -> str:
    if size_bytes <= 0:
        return ""
    units = ("B", "KB", "MB", "GB")
    size = float(size_bytes)
    for unit in units:
        if size < 1024 or unit == units[-1]:
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024
    return ""


def _get_config_dir() -> str:
    if sys_platform.system() == "Windows":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, "VideoIndirici")
    return os.path.join(os.path.expanduser("~"), ".config", "video-downloader")


def _get_settings_path() -> str:
    return os.path.join(_get_config_dir(), "settings.json")


def _get_history_path() -> str:
    return os.path.join(_get_config_dir(), "history.json")


def load_history() -> list[dict]:
    path = _get_history_path()
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if isinstance(raw, list):
            return [item for item in raw if isinstance(item, dict)][:MAX_HISTORY_ITEMS]
    except Exception:
        pass
    return []


def save_history(items: list[dict]) -> None:
    path = _get_history_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(items[:MAX_HISTORY_ITEMS], f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def load_settings(default_output_dir: str) -> dict:
    defaults = {
        "output_dir": default_output_dir,
        "media_type": "mp4",
        "quality": "En İyi",
        "allow_playlist": False,
        "cookies_from_browser": "",
        "subtitles": False,
        "sponsorblock": False,
        "edit_compatible": False,
        "audio_bitrate": "192",
        "concurrent_fragments": DEFAULT_CONCURRENT_FRAGMENTS,
        "parallel_downloads": DEFAULT_PARALLEL_DOWNLOADS,
        "rate_limit_mbps": 0,
        "minimize_to_tray": False,
        "panel_expanded": True,
        "appearance": desktop.preferences({}),
        "language": "tr",
        "theme": "dark",
    }
    path = _get_settings_path()
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if not isinstance(raw, dict):
            return defaults
    except Exception:
        return defaults

    output_dir = str(raw.get("output_dir") or "").strip() or default_output_dir
    media_type = str(raw.get("media_type") or "mp4").lower().strip()
    if media_type not in ALLOWED_MEDIA_TYPES:
        media_type = "mp4"
    quality = str(raw.get("quality") or "En İyi").strip()
    if quality not in ALLOWED_QUALITIES:
        quality = "En İyi"
    allow_playlist = bool(raw.get("allow_playlist", False))
    cookies_browser = str(raw.get("cookies_from_browser") or "").lower().strip()
    if cookies_browser not in ALLOWED_COOKIE_BROWSERS:
        cookies_browser = ""
    subtitles = bool(raw.get("subtitles", False))
    sponsorblock = bool(raw.get("sponsorblock", False))
    edit_compatible = bool(raw.get("edit_compatible", False))
    audio_bitrate = str(raw.get("audio_bitrate") or "192").strip()
    if audio_bitrate not in ALLOWED_AUDIO_BITRATES:
        audio_bitrate = "192"
    concurrent_fragments = clamp_concurrent_fragments(
        raw.get("concurrent_fragments", DEFAULT_CONCURRENT_FRAGMENTS)
    )
    parallel_downloads = clamp_parallel_downloads(
        raw.get("parallel_downloads", DEFAULT_PARALLEL_DOWNLOADS)
    )
    rate_limit_mbps = clamp_rate_limit_mbps(raw.get("rate_limit_mbps", 0))
    minimize_to_tray = bool(raw.get("minimize_to_tray", False))
    panel_expanded = bool(raw.get("panel_expanded", True))
    language = str(raw.get("language") or "tr").lower().strip()
    if language not in SUPPORTED_LANGUAGES:
        language = "tr"
    theme = str(raw.get("theme") or "dark").lower().strip()
    if theme not in ALLOWED_THEMES:
        theme = "dark"

    return {
        "output_dir": output_dir,
        "media_type": media_type,
        "quality": quality,
        "allow_playlist": allow_playlist,
        "cookies_from_browser": cookies_browser,
        "subtitles": subtitles,
        "sponsorblock": sponsorblock,
        "edit_compatible": edit_compatible,
        "audio_bitrate": audio_bitrate,
        "concurrent_fragments": concurrent_fragments,
        "parallel_downloads": parallel_downloads,
        "rate_limit_mbps": rate_limit_mbps,
        "minimize_to_tray": minimize_to_tray,
        "panel_expanded": panel_expanded,
        "appearance": desktop.preferences(raw.get("appearance")),
        "language": language,
        "theme": theme,
    }


def save_settings(data: dict) -> None:
    path = _get_settings_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


@dataclass
class _DownloadJob:
    """One running download and the widgets that show its progress."""

    job_id: int
    options: DownloadOptions
    cancel_event: threading.Event = field(default_factory=threading.Event)
    percent: float = 0.0
    message: str = ""
    speed: str = ""
    eta: str = ""
    title: str = ""
    total_bytes: int = 0
    downloaded_bytes: int = 0
    estimated: bool = False
    phase: str = ""
    art: ctk.CTkImage | None = None
    art_url: str = ""
    row_art: ctk.CTkLabel | None = None
    row_title: ctk.CTkLabel | None = None
    ring: desktop.Ring | None = None
    row_label: object | None = None


class VideoDownloaderApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()

        self.default_output_dir = os.path.join(
            os.path.expanduser("~"), "Downloads", "VideoIndirici"
        )
        self.settings = load_settings(self.default_output_dir)
        self.lang: str = self.settings["language"]
        self.theme: str = self.settings["theme"]
        ctk.set_appearance_mode(self.theme)
        ui.apply_theme()
        self.configure(fg_color=ui.BG)

        self.title(self._t("app_title"))
        self.geometry("824x572")
        self.minsize(720, 560)
        self._apply_window_icon()

        self.history_items: list[dict] = load_history()
        self._is_closing = False
        self._tray_icon = None
        self._jobs: dict[int, _DownloadJob] = {}
        self._next_job_id = 1
        self._last_failed_options: DownloadOptions | None = None
        self._preview_thumb_image = None
        self._log_line_count = 0
        self._info_request_id = 0
        self._preview_after_id: str | None = None
        self._last_previewed_url = ""
        self._tab_names: dict[str, str] = {}
        self._history_limit = HISTORY_PAGE_SIZE
        self._history_rows = []
        self._history_search_after_id: str | None = None
        self._panel_expanded: bool = self.settings["panel_expanded"]
        self._expanded_height = 572
        self.download_queue: deque[DownloadOptions] = deque()

        self.bridge = LocalBridgeServer(
            on_download_request=self._on_bridge_request,
            port=DEFAULT_PORT,
        )

        self.appearance = self.settings["appearance"]
        self.island = desktop.TransferIsland(self)
        self.panel_tween = desktop.Tween(self)
        self._build_ui()
        for button in (self.settings_btn, self.paste_btn, self.download_btn, self.batch_btn):
            desktop.button_motion(button, self)
        self._style_widgets()
        self.after(300, self._apply_glass)
        self._refresh_queue_view()
        # Build the history rows after the first paint so the window shows sooner.
        self.after(10, self._refresh_history_view)
        self._update_ffmpeg_status()
        self._start_bridge()
        if not self._panel_expanded:
            self.after_idle(self._apply_panel_state)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _t(self, key: str, **kwargs: object) -> str:
        return tr(self.lang, key, **kwargs)

    @property
    def is_downloading(self) -> bool:
        return bool(self._jobs)

    @property
    def _slots_full(self) -> bool:
        return len(self._jobs) >= self._get_parallel_downloads()

    def _format_labels(self) -> dict[str, str]:
        return {
            "mp4": self._t("fmt_mp4"),
            "mp3": self._t("fmt_mp3"),
            "wav": self._t("fmt_wav"),
        }

    def _quality_display(self, canonical: str) -> str:
        return self._t("quality_best") if canonical == "En İyi" else canonical

    def _quality_canonical(self, display: str) -> str:
        return "En İyi" if display in ("En İyi", "Best") else display

    def _cookie_labels(self) -> dict[str, str]:
        return {
            self._t("cookie_none"): "",
            "Chrome": "chrome",
            "Edge": "edge",
            "Brave": "brave",
            "Firefox": "firefox",
        }

    def _theme_labels(self) -> dict[str, str]:
        return {
            self._t("theme_dark"): "dark",
            self._t("theme_light"): "light",
            self._t("theme_system"): "system",
        }

    def _on_theme_change(self, selected: str) -> None:
        new_theme = self._theme_labels().get(selected, "dark")
        if new_theme == self.theme:
            return
        self.theme = new_theme
        ctk.set_appearance_mode(self.theme)
        self._apply_glass()
        self._refresh_queue_view()
        self.island.sync()
        self._save_current_settings()

    def _on_language_change(self, selected: str) -> None:
        new_lang = LANGUAGE_CODES.get(selected, "tr")
        if new_lang == self.lang:
            return
        cur_media = self._get_media_type()
        cur_quality = self._get_quality()
        cur_cookie = self._get_cookie_browser()
        cur_theme = self.theme
        self.lang = new_lang
        self._apply_language(cur_media, cur_quality, cur_cookie, cur_theme)
        self._save_current_settings()

    def _apply_language(
        self, cur_media: str, cur_quality: str, cur_cookie: str, cur_theme: str = "dark"
    ) -> None:
        self.title(self._t("app_title"))
        self.title_label.configure(text=self._t("app_title"))
        self._refresh_settings_button()
        self.theme_label.configure(text=self._t("theme_label"))
        self.lang_label.configure(text=self._t("lang_label"))
        self.advanced_btn.configure(
            text=self._t(
                "advanced_hide" if self.advanced_frame.winfo_ismapped() else "advanced_show"
            )
        )
        self.panel_btn.configure(text=self._panel_button_text())
        self.url_hint.configure(text=self._t("url_placeholder"))
        self.info_btn.configure(text=self._t("info_btn"))
        self.paste_btn.configure(text=self._t("paste_btn"))
        self.batch_btn.configure(text=self._t("batch_btn"))
        if not self.url_var.get().strip():
            self.platform_label.configure(text=self._t("url_placeholder"))
            self.preview_label.configure(text=self._t("preview_hint"))

        t_map = self._theme_labels()
        t_rev = {v: k for k, v in t_map.items()}
        self.theme_menu.configure(values=list(t_map.keys()))
        self.theme_menu.set(t_rev.get(cur_theme, self._t("theme_dark")))

        fmt_map = self._format_labels()
        self.format_seg.configure(values=list(fmt_map.values()))
        self.format_seg.set(fmt_map.get(cur_media, fmt_map["mp4"]))

        self.quality_label.configure(text=self._t("quality_label"))
        q_values = [self._quality_display(v) for v in QUALITY_VALUES_CANONICAL]
        self.quality_menu.configure(values=q_values)
        self.quality_menu.set(self._quality_display(cur_quality))

        self.bitrate_label.configure(text=self._t("bitrate_label"))
        self.fragments_label.configure(text=self._t("fragments_label"))
        self.parallel_label.configure(text=self._t("parallel_label"))
        self.rate_label.configure(text=self._t("rate_label"))
        cur_rate = self.settings.get("rate_limit_mbps", 0)
        r_map = self._rate_labels()
        self.rate_menu.configure(values=list(r_map.values()))
        self.rate_menu.set(r_map.get(cur_rate, r_map[0]))
        self.clip_label.configure(text=self._t("clip_label"))
        self.clip_hint_label.configure(text=self._t("clip_hint"))
        self.edit_compat_check.configure(text=self._t("edit_compat"))

        self.browse_btn.configure(text=self._t("browse_btn"))
        self.open_dir_btn.configure(text=self._t("open_btn"))

        self.playlist_check.configure(text=self._t("playlist_check"))
        self.subtitles_check.configure(text=self._t("subtitles_check"))
        self.sponsorblock_check.configure(text=self._t("sponsorblock_check"))
        self.tray_check.configure(text=self._t("tray_check"))
        self.appearance_btn.configure(text=self._t("appearance"))
        self.island.sync()

        self.cookie_label.configure(text=self._t("cookie_label"))
        c_map = self._cookie_labels()
        c_rev = {v: k for k, v in c_map.items()}
        self.cookie_menu.configure(values=list(c_map.keys()))
        self.cookie_menu.set(c_rev.get(cur_cookie, self._t("cookie_none")))

        self.download_btn.configure(
            text=self._t("queue_add") if self._slots_full else self._t("download_start")
        )
        self.retry_btn.configure(text=self._t("retry_btn"))
        self.cancel_btn.configure(text=self._t("cancel_btn"))
        self.clear_log_btn.configure(text=self._t("clear_log_btn"))
        self.clear_history_btn.configure(text=self._t("history_clear"))
        self.history_search_entry.configure(placeholder_text=self._t("history_search_ph"))
        if not self.is_downloading:
            self.status_label.configure(text=self._t("status_ready"))

        current_tab = self.bottom_tabs.get()
        current_key = next(
            (k for k, name in self._tab_names.items() if name == current_tab), "history"
        )
        for key, tr_key in (
            ("log", "tab_log"),
            ("queue", "tab_queue"),
            ("history", "tab_history"),
        ):
            old_name = self._tab_names.get(key)
            new_name = self._t(tr_key)
            if old_name and old_name != new_name:
                try:
                    self.bottom_tabs.rename(old_name, new_name)
                    self._tab_names[key] = new_name
                except Exception:
                    pass
        # Renaming drops the tab view's selection; restore it.
        try:
            self.bottom_tabs.set(self._tab_names[current_key])
        except Exception:
            pass

        if self.bridge.is_running:
            self.bridge_badge.configure(
                text=self._t("bridge_active", port=DEFAULT_PORT)
            )
        else:
            self.bridge_badge.configure(text=self._t("bridge_off"))
        self.ffmpeg_badge.configure(
            text=self._t("ffmpeg_ready") if is_ffmpeg_available() else self._t("ffmpeg_missing")
        )
        self._update_queue_status()
        self._refresh_history_view()

    def _build_ui(self) -> None:
        """One window with a transfer list and a persistent inspector."""
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        top = self.workspace = ctk.CTkFrame(self, fg_color=ui.BG, corner_radius=0)
        top.grid(row=0, column=0, padx=18, pady=16, sticky="nsew")
        top.grid_columnconfigure(0, weight=1)
        top.grid_columnconfigure(1, minsize=306)
        top.grid_rowconfigure(2, weight=1)
        self.activity = ctk.CTkFrame(top, fg_color=ui.BG, corner_radius=0)
        self.activity.grid(row=2, column=0, padx=(0, 14), sticky="nsew")
        self.activity.grid_columnconfigure(0, weight=1)
        self.activity.grid_rowconfigure(0, weight=1)
        secondary = ui.secondary_button()
        muted = ui.TEXT_MUTED
        field_font = ui.font(12)
        switch_style = {"switch_width": 36, "switch_height": 20, "font": ui.font(12)}

        footer = ctk.CTkFrame(top, fg_color="transparent", corner_radius=0)
        footer.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        footer.grid_columnconfigure(1, weight=1)
        header_icon = self._load_header_icon()
        self.title_label = ctk.CTkLabel(
            footer, text=self._t("app_title"), image=header_icon, compound="left",
            font=ui.font(13, "bold"), anchor="w")
        self.title_label.grid(row=0, column=0, padx=(0, 14), sticky="w")

        self.settings_btn = ctk.CTkButton(
            footer,
            text=self._t("settings_btn"),
            image=icons.get("settings"),
            compound="left",
            width=94,
            height=32,
            command=self._toggle_settings,
            **ui.ghost_button(ui.TEXT),
        )
        self.settings_btn.grid(row=0, column=4, sticky="e")

        # ── Settings panel (hidden by default) ────────────────────────────
        self.settings_frame = ctk.CTkFrame(top, fg_color=ui.DOCK)
        self.settings_frame.grid(row=1, column=0, columnspan=2, padx=2, pady=(0, 12), sticky="ew")
        self.settings_frame.grid_columnconfigure(5, weight=1)

        self.theme_label = ctk.CTkLabel(self.settings_frame, text=self._t("theme_label"), font=field_font, text_color=muted)
        self.theme_label.grid(row=0, column=0, padx=(14, 6), pady=(12, 6), sticky="w")
        t_map = self._theme_labels()
        t_rev = {v: k for k, v in t_map.items()}
        self.theme_menu = ctk.CTkOptionMenu(
            self.settings_frame,
            values=list(t_map.keys()),
            width=96,
            command=self._on_theme_change,
        )
        self.theme_menu.set(t_rev.get(self.theme, self._t("theme_dark")))
        self.theme_menu.grid(row=0, column=1, padx=(0, 16), pady=(12, 6), sticky="w")

        self.lang_label = ctk.CTkLabel(self.settings_frame, text=self._t("lang_label"), font=field_font, text_color=muted)
        self.lang_label.grid(row=0, column=2, padx=(0, 6), pady=(12, 6), sticky="w")
        self.lang_menu = ctk.CTkOptionMenu(
            self.settings_frame,
            values=list(SUPPORTED_LANGUAGES.values()),
            width=70,
            command=self._on_language_change,
        )
        self.lang_menu.set(SUPPORTED_LANGUAGES.get(self.lang, "TR"))
        self.lang_menu.grid(row=0, column=3, padx=(0, 16), pady=(12, 6), sticky="w")

        self.minimize_to_tray_var = ctk.BooleanVar(
            value=self.settings["minimize_to_tray"] if TRAY_AVAILABLE else False
        )
        self.tray_check = ctk.CTkSwitch(
            self.settings_frame,
            **switch_style,
            text=self._t("tray_check"),
            variable=self.minimize_to_tray_var,
            state="normal" if TRAY_AVAILABLE else "disabled",
            command=self._save_current_settings,
        )
        self.tray_check.grid(row=0, column=4, pady=(12, 6), sticky="w")

        status_row = ctk.CTkFrame(self.settings_frame, fg_color="transparent")
        status_row.grid(row=1, column=0, columnspan=6, padx=14, pady=(4, 12), sticky="w")
        badge_style = {
            "font": ui.font(11, "bold"),
            "corner_radius": 10,
            "padx": 10,
            "pady": 3,
            **ui.badge("neutral"),
        }
        self.bridge_badge = ctk.CTkLabel(
            status_row, text=self._t("bridge_starting"), **badge_style
        )
        self.bridge_badge.pack(side="left", padx=(0, 6))
        self.ffmpeg_badge = ctk.CTkLabel(status_row, text="FFmpeg: ...", **badge_style)
        self.ffmpeg_badge.pack(side="left", padx=(0, 6))
        ytdlp_ver = _ytdlp_version()
        self.update_ytdlp_btn = ctk.CTkButton(
            status_row,
            text=f"yt-dlp {ytdlp_ver}",
            image=icons.get("refresh", 13),
            compound="left",
            width=130,
            height=26,
            font=ctk.CTkFont(size=11),
            command=self._update_ytdlp,
            **secondary,
        )
        self.update_ytdlp_btn.pack(side="left")
        self.appearance_btn = ctk.CTkButton(
            status_row, text=self._t("appearance"), height=28, width=118,
            command=lambda: desktop.appearance_dialog(self),
        )
        self.appearance_btn.pack(side="left", padx=(10, 0))
        self.settings_frame.grid_remove()

        preview_frame = self.preview_frame = ctk.CTkFrame(top, fg_color=ui.DOCK, corner_radius=18)
        preview_frame.grid(row=2, column=1, sticky="nsew")
        preview_frame.grid_columnconfigure(0, weight=1)
        preview_frame.grid_rowconfigure(0, weight=1)
        center = self.preview_center = ctk.CTkFrame(preview_frame, fg_color="transparent")
        center.grid(row=0, column=0, padx=12, pady=(12, 4))
        self.preview_symbol = icons.get("link", 30, ui.TEXT_MUTED, 1.7)
        self.preview_thumb_label = ctk.CTkLabel(
            center, text="", width=72, height=72, corner_radius=20, image=self.preview_symbol,
            fg_color=ui.SURFACE_2)
        self.preview_thumb_label.pack(pady=(4, 12))
        self.preview_label = ctk.CTkLabel(
            center, text=self._t("preview_hint"), font=ui.font(15, "bold"),
            text_color=ui.TEXT, justify="center", wraplength=260)
        self.preview_label.pack()
        self.platform_label = ctk.CTkLabel(
            center,
            text=self._t("url_placeholder"), wraplength=254,
            font=ctk.CTkFont(size=12),
            text_color=muted,
        )
        self.platform_label.pack(pady=(0, 4))
        controls = ctk.CTkFrame(preview_frame, fg_color="transparent", corner_radius=0)
        controls.grid(row=2, column=0, padx=12, pady=(2, 12), sticky="ew")
        controls.grid_columnconfigure(0, weight=1)

        self.batch_btn = ctk.CTkButton(
            footer,
            text=self._t("batch_btn"),
            image=icons.get("plus", 14),
            compound="left",
            width=104, height=32, font=ui.font(13),
            command=self._open_batch_dialog,
            **ui.ghost_button(ui.TEXT),
        )
        self.batch_btn.grid(row=0, column=3, padx=(0, 2), sticky="e")

        url_row = ctk.CTkFrame(top, fg_color=ui.INPUT, corner_radius=14)
        url_row.grid(row=0, column=0, padx=(0, 12), pady=(0, 12), sticky="ew")
        url_row.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(url_row, text="", width=22, image=icons.get("link", 20, ui.TEXT_MUTED)).grid(
            row=0, column=0, padx=(16, 6))

        self.url_var = ctk.StringVar()
        self.url_var.trace_add("write", self._on_url_change)
        self.url_entry = ctk.CTkEntry(
            url_row,
            textvariable=self.url_var,
            corner_radius=0, border_width=0, height=40,
            font=ui.font(14),
        )
        self.url_entry.grid(row=0, column=1, sticky="ew")
        # CTkEntry suppresses its built-in placeholder with a StringVar.
        self.url_hint = ctk.CTkLabel(
            self.url_entry, text=self._t("url_placeholder"), fg_color=ui.INPUT,
            text_color=ui.TEXT_FAINT, font=ui.font(13), anchor="w", height=24,
        )
        self.url_hint.bind("<Button-1>", lambda _: self.url_entry.focus())
        self.url_entry.bind("<FocusIn>", lambda _: self.url_hint.place_forget(), add="+")
        self.url_entry.bind("<FocusOut>", lambda _: self._sync_url_hint(), add="+")
        ui.add_focus_ring(self.url_entry)
        self.url_entry.bind("<Return>", lambda _event: self._start_download())

        self.clear_btn = ctk.CTkButton(
            url_row, text="", image=icons.get("close", 16), width=30, height=30, corner_radius=15,
            command=self._clear_url, **secondary
        )
        self.clear_btn.grid(row=0, column=2, padx=(6, 0))
        self._sync_url_hint()

        self.paste_btn = ctk.CTkButton(
            url_row,
            text=self._t("paste_btn"),
            image=icons.get("paste"),
            compound="left",
            width=86, corner_radius=11, height=34,
            command=self._paste_url,
            **secondary,
        )
        self.paste_btn.grid(row=0, column=3, padx=6, pady=6)

        self.download_btn = ctk.CTkButton(
            controls,
            text=self._t("download_start"),
            image=icons.get("download", 18, ui.ON_ACCENT, 2.4),
            compound="left",
            width=132, corner_radius=14, height=42,
            font=ui.font(14, "bold"),
            command=self._start_download,
        )
        self.download_btn.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self.info_btn = ctk.CTkButton(
            controls,
            text=self._t("info_btn"),
            image=icons.get("refresh", 14),
            compound="left",
            width=76,
            height=38,
            font=ctk.CTkFont(size=11),
            command=self._show_preview,
            **ui.ghost_button(ui.TEXT),
        )
        self.info_btn.grid(row=0, column=1)
        options = ctk.CTkFrame(top, fg_color="transparent", corner_radius=0)
        options.grid(row=3, column=0, columnspan=2, pady=(10, 0), sticky="ew")
        options.grid_columnconfigure(0, weight=1)
        format_row = ctk.CTkFrame(preview_frame, fg_color="transparent", corner_radius=0)
        format_row.grid(row=1, column=0, padx=16, pady=(10, 8), sticky="ew")

        fmt_map = self._format_labels()
        self.format_seg = ctk.CTkSegmentedButton(
            top,
            values=list(fmt_map.values()),
            command=self._on_format_change,
            width=306, height=46, corner_radius=14, border_width=4, font=ui.font(12, "bold"),
            dynamic_resizing=False,
        )
        initial_format = fmt_map.get(self.settings["media_type"], fmt_map["mp4"])
        self.format_seg.set(initial_format)
        self.format_seg.grid(row=0, column=1, pady=(0, 12), sticky="ew")

        self.quality_label = ctk.CTkLabel(
            format_row, text=self._t("quality_label"), font=field_font, text_color=muted
        )
        self.quality_label.pack(side="left", padx=(0, 8))
        self.quality_menu = ctk.CTkOptionMenu(
            format_row,
            values=[self._quality_display(v) for v in QUALITY_VALUES_CANONICAL],
            width=148, height=32,
            command=lambda _val: self._save_current_settings(),
        )
        self.quality_menu.set(self._quality_display(self.settings["quality"]))
        self.quality_menu.pack(side="right")

        # Folder
        folder_row = ctk.CTkFrame(options, fg_color="transparent")
        folder_row.grid(row=1, column=0, padx=0, pady=(0, 0), sticky="ew")
        folder_row.grid_columnconfigure(1, weight=1)

        self.folder_label = ctk.CTkLabel(
            folder_row, text="", image=icons.get("folder", 18, muted), width=22
        )
        self.folder_label.grid(row=0, column=0, padx=(0, 8), sticky="w")

        self.dir_var = ctk.StringVar(value=self.settings["output_dir"])
        self.dir_entry = ctk.CTkEntry(folder_row, textvariable=self.dir_var, height=34,
            fg_color=ui.BG, text_color=ui.TEXT_MUTED, border_width=0, corner_radius=0)
        self.dir_entry.grid(row=0, column=1, sticky="ew")
        ui.add_focus_ring(self.dir_entry)

        self.browse_btn = ctk.CTkButton(
            folder_row,
            text=self._t("browse_btn"),
            width=86,
            height=32,
            command=self._choose_folder,
            **ui.ghost_button(ui.TEXT),
        )
        self.browse_btn.grid(row=0, column=2, padx=(6, 0))

        self.open_dir_btn = ctk.CTkButton(
            folder_row,
            text=self._t("open_btn"),
            image=icons.get("external"),
            compound="left",
            width=96,
            height=32,
            command=self._open_folder,
            **ui.ghost_button(ui.TEXT),
        )
        self.open_dir_btn.grid(row=0, column=3, padx=(6, 0))

        self.advanced_btn = ctk.CTkButton(
            folder_row,
            text=self._t("advanced_show"),
            image=icons.get("chevron_right", 14, ui.TEXT_MUTED),
            compound="left",
            height=26,
            anchor="w",
            **ui.ghost_button(),
            command=self._toggle_advanced,
        )
        self.advanced_btn.grid(row=0, column=4, padx=(8, 0), sticky="e")

        # ── Advanced panel (hidden by default) ────────────────────────────
        self.advanced_frame = ctk.CTkFrame(options, fg_color="transparent")
        self.advanced_frame.grid(row=3, column=0, padx=14, pady=(0, 12), sticky="ew")

        # Clip range (no textvariable so faint placeholder_text renders!)
        clip_frame = ctk.CTkFrame(self.advanced_frame, fg_color="transparent")
        clip_frame.pack(fill="x", pady=(0, 6))
        self.clip_label = ctk.CTkLabel(
            clip_frame, text=self._t("clip_label"), font=field_font, text_color=muted
        )
        self.clip_label.pack(side="left", padx=(0, 8))
        self.clip_start_entry = ctk.CTkEntry(
            clip_frame,
            placeholder_text=self._t("clip_start_ph"),
            width=96,
            height=30,
        )
        self.clip_start_entry.pack(side="left")
        ui.add_focus_ring(self.clip_start_entry)
        ctk.CTkLabel(clip_frame, text="—", padx=6).pack(side="left")
        self.clip_end_entry = ctk.CTkEntry(
            clip_frame,
            placeholder_text=self._t("clip_end_ph"),
            width=96,
            height=30,
        )
        self.clip_end_entry.pack(side="left", padx=(0, 8))
        ui.add_focus_ring(self.clip_end_entry)
        self.clip_hint_label = ctk.CTkLabel(
            clip_frame, text=self._t("clip_hint"), font=ctk.CTkFont(size=11), text_color=muted
        )
        self.clip_hint_label.pack(side="left")

        tuning_frame = ctk.CTkFrame(self.advanced_frame, fg_color="transparent")
        tuning_frame.pack(fill="x", pady=6)
        self.bitrate_label = ctk.CTkLabel(tuning_frame, text=self._t("bitrate_label"), font=field_font, text_color=muted)
        self.bitrate_label.pack(side="left", padx=(0, 6))
        self.bitrate_menu = ctk.CTkOptionMenu(
            tuning_frame,
            values=["128k", "192k", "320k"],
            width=82,
            command=lambda _val: self._save_current_settings(),
        )
        self.bitrate_menu.set(f"{self.settings['audio_bitrate']}k")
        self.bitrate_menu.pack(side="left", padx=(0, 16))

        self.fragments_label = ctk.CTkLabel(tuning_frame, text=self._t("fragments_label"), font=field_font, text_color=muted)
        self.fragments_label.pack(side="left", padx=(0, 6))
        self.fragments_menu = ctk.CTkOptionMenu(
            tuning_frame,
            values=[
                str(n)
                for n in range(MIN_CONCURRENT_FRAGMENTS, MAX_CONCURRENT_FRAGMENTS + 1)
            ],
            width=64,
            command=lambda _val: self._save_current_settings(),
        )
        self.fragments_menu.set(str(self.settings["concurrent_fragments"]))
        self.fragments_menu.pack(side="left", padx=(0, 16))

        self.cookie_label = ctk.CTkLabel(tuning_frame, text=self._t("cookie_label"), font=field_font, text_color=muted)
        self.cookie_label.pack(side="left", padx=(0, 6))
        c_map = self._cookie_labels()
        c_rev = {v: k for k, v in c_map.items()}
        self.cookie_menu = ctk.CTkOptionMenu(
            tuning_frame,
            values=list(c_map.keys()),
            width=128, height=36,
            command=lambda _val: self._save_current_settings(),
        )
        self.cookie_menu.set(
            c_rev.get(self.settings["cookies_from_browser"], self._t("cookie_none"))
        )
        self.cookie_menu.pack(side="left")

        speed_frame = ctk.CTkFrame(self.advanced_frame, fg_color="transparent")
        speed_frame.pack(fill="x", pady=6)
        self.parallel_label = ctk.CTkLabel(speed_frame, text=self._t("parallel_label"), font=field_font, text_color=muted)
        self.parallel_label.pack(side="left", padx=(0, 6))
        self.parallel_menu = ctk.CTkOptionMenu(
            speed_frame,
            values=[
                str(n)
                for n in range(MIN_PARALLEL_DOWNLOADS, MAX_PARALLEL_DOWNLOADS + 1)
            ],
            width=64,
            command=self._on_parallel_change,
        )
        self.parallel_menu.set(str(self.settings["parallel_downloads"]))
        self.parallel_menu.pack(side="left", padx=(0, 16))

        self.rate_label = ctk.CTkLabel(speed_frame, text=self._t("rate_label"), font=field_font, text_color=muted)
        self.rate_label.pack(side="left", padx=(0, 6))
        r_map = self._rate_labels()
        self.rate_menu = ctk.CTkOptionMenu(
            speed_frame,
            values=list(r_map.values()),
            width=128, height=36,
            command=lambda _val: self._save_current_settings(),
        )
        self.rate_menu.set(r_map[self.settings["rate_limit_mbps"]])
        self.rate_menu.pack(side="left")

        flags_frame = ctk.CTkFrame(self.advanced_frame, fg_color="transparent")
        flags_frame.pack(fill="x", pady=(6, 0))

        self.edit_compat_var = ctk.BooleanVar(value=self.settings["edit_compatible"])
        self.edit_compat_check = ctk.CTkSwitch(
            flags_frame,
            **switch_style,
            text=self._t("edit_compat"),
            variable=self.edit_compat_var,
            command=self._save_current_settings,
        )
        self.edit_compat_check.pack(side="left", padx=(0, 14))

        self.playlist_var = ctk.BooleanVar(value=self.settings["allow_playlist"])
        self.playlist_check = ctk.CTkSwitch(
            flags_frame,
            **switch_style,
            text=self._t("playlist_check"),
            variable=self.playlist_var,
            command=self._save_current_settings,
        )
        self.playlist_check.pack(side="left", padx=(0, 14))

        self.subtitles_var = ctk.BooleanVar(value=self.settings["subtitles"])
        self.subtitles_check = ctk.CTkSwitch(
            flags_frame,
            **switch_style,
            text=self._t("subtitles_check"),
            variable=self.subtitles_var,
            command=self._save_current_settings,
        )
        self.subtitles_check.pack(side="left", padx=(0, 14))

        self.sponsorblock_var = ctk.BooleanVar(value=self.settings["sponsorblock"])
        self.sponsorblock_check = ctk.CTkSwitch(
            flags_frame,
            **switch_style,
            text=self._t("sponsorblock_check"),
            variable=self.sponsorblock_var,
            command=self._save_current_settings,
        )
        self.sponsorblock_check.pack(side="left")

        self.advanced_frame.grid_remove()
        self._sync_format_controls(initial_format)

        # ── Progress: bar, status, contextual cancel / retry ──────────────
        progress_frame = ctk.CTkFrame(footer, fg_color="transparent", corner_radius=0)
        progress_frame.grid(row=0, column=1, sticky="ew")
        progress_frame.grid_columnconfigure(0, weight=1)

        self.progress_bar = ctk.CTkProgressBar(progress_frame, height=4)
        self.progress_bar.set(0)
        self.progress_bar.grid(row=1, column=0, padx=(0, 4), pady=(0, 2), sticky="ew")

        self.progress_bar.grid_remove()
        self.cancel_btn = ctk.CTkButton(
            progress_frame,
            text=self._t("cancel_btn"),
            text_color=ui.ON_SOLID,
            image=icons.get("stop", 14, ui.ON_SOLID, 2.4),
            compound="left",
            width=88,
            height=30,
            fg_color=ui.DANGER_SOLID,
            hover_color=ui.DANGER_SOLID_HOVER,
            state="disabled",
            command=self._cancel_download,
        )
        self.cancel_btn.grid(row=0, column=1, rowspan=2, padx=(10, 0))
        self.cancel_btn.grid_remove()

        self.retry_btn = ctk.CTkButton(
            progress_frame,
            text=self._t("retry_btn"),
            text_color=ui.ON_SOLID,
            image=icons.get("retry", 14, ui.ON_SOLID, 2.4),
            compound="left",
            width=100,
            height=30,
            fg_color=ui.WARN_SOLID,
            hover_color=ui.WARN_SOLID_HOVER,
            state="disabled",
            command=self._retry_last_failed,
        )
        self.retry_btn.grid(row=0, column=2, rowspan=2, padx=(10, 0))
        self.retry_btn.grid_remove()

        self.status_label = ctk.CTkLabel(
            progress_frame,
            text=self._t("status_ready"), width=1,
            font=ui.font(13),
            text_color=muted,
            anchor="w",
        )
        self.status_label.grid(row=0, column=0, padx=(0, 2), pady=0, sticky="ew")

        # ── Collapsible bottom panel: History first, then Queue and Log ───
        self.panel_btn = ctk.CTkButton(
            footer,
            text=self._panel_button_text(),
            image=self._panel_button_icon(),
            compound="left",
            height=34,
            anchor="w",
            font=ui.font(12),
            **ui.ghost_button(),
            command=self._toggle_panel,
        )
        self.panel_btn.grid(row=0, column=2, padx=(4, 2))

        self._tab_names = {
            "history": self._t("tab_history"),
            "queue": self._t("tab_queue"),
            "log": self._t("tab_log"),
        }
        self.bottom_tabs = desktop.ActivityTabs(self.activity, self._tab_names.values())
        self.bottom_tabs.grid(row=0, column=0, sticky="nsew")
        small_btn = {"height": 30, "font": ctk.CTkFont(size=11), **secondary}

        history_tab = self.bottom_tabs.add(self._tab_names["history"])
        history_tab.grid_columnconfigure(0, weight=1)
        history_tab.grid_rowconfigure(1, weight=1)
        hist_toolbar = self.hist_toolbar = ctk.CTkFrame(history_tab, fg_color="transparent")
        hist_toolbar.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        hist_toolbar.grid_columnconfigure(1, weight=1)
        self.history_count_label = ctk.CTkLabel(
            hist_toolbar,
            text=self._t("history_count", count=0),
            font=ctk.CTkFont(size=11),
            text_color=muted,
        )
        self.history_count_label.grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.history_search_entry = ctk.CTkEntry(
            hist_toolbar,
            placeholder_text=self._t("history_search_ph"),
            height=24,
            width=180,
            font=ctk.CTkFont(size=11),
        )
        self.history_search_entry.bind("<KeyRelease>", self._schedule_history_search)
        self.history_search_entry.grid(row=0, column=1, sticky="ew", padx=(0, 8))
        ui.add_focus_ring(self.history_search_entry)
        self.clear_history_btn = ctk.CTkButton(
            hist_toolbar,
            text=self._t("history_clear"),
            image=icons.get("trash", 13),
            compound="left",
            width=110,
            command=self._clear_history,
            **small_btn,
        )
        self.clear_history_btn.grid(row=0, column=2, sticky="e")
        self.history_scroll = ctk.CTkScrollableFrame(history_tab, fg_color="transparent",
            corner_radius=0, scrollbar_button_color=ui.BG, scrollbar_button_hover_color=ui.BORDER_STRONG)
        self.history_scroll.grid(row=1, column=0, sticky="nsew")
        self.history_empty = ctk.CTkFrame(history_tab, fg_color=ui.SURFACE, corner_radius=0)

        queue_tab = self.bottom_tabs.add(self._tab_names["queue"])
        queue_tab.grid_columnconfigure(0, weight=1)
        queue_tab.grid_rowconfigure(1, weight=1)
        self.clear_queue_btn = ctk.CTkButton(
            queue_tab,
            text=self._t("queue_clear"),
            image=icons.get("trash", 13),
            compound="left",
            width=144,
            corner_radius=22,
            state="disabled",
            command=self._clear_queue,
            **small_btn,
        )
        self.clear_queue_btn.grid(row=0, column=0, sticky="e", pady=(0, 4))
        self.queue_scroll = ctk.CTkScrollableFrame(queue_tab, fg_color="transparent",
            corner_radius=0, scrollbar_button_color=ui.BG, scrollbar_button_hover_color=ui.BORDER_STRONG)
        self.queue_scroll.grid(row=1, column=0, sticky="nsew")
        self.queue_empty = ctk.CTkFrame(queue_tab, fg_color=ui.SURFACE, corner_radius=0)

        log_tab = self.bottom_tabs.add(self._tab_names["log"])
        log_tab.grid_columnconfigure(0, weight=1)
        log_tab.grid_rowconfigure(1, weight=1)
        self.clear_log_btn = ctk.CTkButton(
            log_tab,
            text=self._t("clear_log_btn"),
            image=icons.get("trash", 13),
            compound="left",
            width=94,
            command=self._clear_log,
            **small_btn,
        )
        self.clear_log_btn.grid(row=0, column=0, sticky="e", pady=(0, 4))
        self.log_box = ctk.CTkTextbox(log_tab, state="disabled")
        self.log_box.grid(row=1, column=0, sticky="nsew")

        self.bottom_tabs.set(self._tab_names["history"])
        self._style_panels = (url_row, preview_frame, self.settings_frame)

    @property
    def accent(self):
        return desktop.PALETTES[self.appearance["accent"]][0]

    def _style_widgets(self):
        accent, hover, selected = desktop.PALETTES[self.appearance["accent"]]
        for panel in self._style_panels:
            panel.configure(corner_radius=min(self.appearance["radius"], 18))
        for button in (self.download_btn, self.appearance_btn):
            button.configure(fg_color=accent, hover_color=hover)
        for switch in (self.tray_check, self.edit_compat_check, self.playlist_check,
                       self.subtitles_check, self.sponsorblock_check):
            switch.configure(progress_color=accent)
        self.progress_bar.configure(progress_color=accent)
        self.format_seg.configure(selected_color=selected, selected_hover_color=selected)
        self.bottom_tabs.selector.configure(selected_color=selected, selected_hover_color=selected)

    def _apply_glass(self):
        material = self.appearance["material"]
        self.attributes("-alpha", self.appearance["opacity"] / 100)
        if not desktop.apply_backdrop(self, material) and material != "solid" and desktop.supports_glass():
            desktop.apply_backdrop(self, "solid")
            self._append_log(self._t("glass_unavailable"))

    def _apply_preferences(self, prefs):
        if not self.appearance["island"] and prefs.get("island"):
            self.island.dismissed = False
        self.appearance = desktop.preferences(prefs)
        self._style_widgets()
        self._apply_glass()
        self._refresh_queue_view()
        self._refresh_history_view()
        self.island.sync()
        self._save_current_settings()
        self._fit_compact_height()

    def _show_transfers(self):
        self._restore_from_tray()
        if not self._panel_expanded:
            self._toggle_panel()
        self.bottom_tabs.set(self._tab_names["queue"])

    def _panel_button_icon(self) -> ctk.CTkImage:
        name = "chevron_down" if self._panel_expanded else "chevron_right"
        return icons.get(name, 14, ui.TEXT_MUTED)

    def _panel_button_text(self) -> str:
        return self._t("panel_hide" if self._panel_expanded else "panel_show")

    def _toggle_panel(self) -> None:
        if self._panel_expanded and self.panel_tween.timer is None:
            self._expanded_height = self._reverse_window_scaling(self.winfo_height())
        self.panel_tween.stop()
        self._panel_expanded = not self._panel_expanded
        self._apply_panel_state()
        self._save_current_settings()

    def _apply_panel_state(self) -> None:
        """Show the History/Queue/Log panel, or hide it and shrink the window
        to the remaining content for a compact view."""
        self.panel_btn.configure(
            text=self._panel_button_text(), image=self._panel_button_icon()
        )
        start = self._reverse_window_scaling(self.winfo_height())
        if self._panel_expanded:
            self.activity.grid()
            self.preview_frame.grid_configure(column=1, columnspan=1)
            self._sync_preview_space()
            self.resizable(True, True)
            self.minsize(720, 560)
            self.update_idletasks()
            width = self._reverse_window_scaling(self.winfo_width())
            self._animate_height(width, max(self._expanded_height, 560), max(start, 560))
        else:
            self.activity.grid_remove()
            self.preview_center.grid_remove()
            self.preview_frame.grid_configure(column=0, columnspan=2)
            self._fit_compact_height(start if self.winfo_ismapped() else None)

    def _animate_height(self, width, height, start):
        if sys.platform == "win32" and self.state() == "zoomed":
            return
        self.panel_tween.start(self.appearance["motion"] and start != height,
            lambda t: self.geometry(f"{int(width)}x{round(start + (height - start) * t)}"))

    def _fit_compact_height(self, start=None) -> None:
        """In compact mode the window is exactly as tall as its content."""
        if self._panel_expanded:
            return
        self.update_idletasks()
        width = self._reverse_window_scaling(self.winfo_width())
        height = self._reverse_window_scaling(self.winfo_reqheight())
        self.minsize(720, 1)
        self.resizable(True, False)
        self._animate_height(width, height, start or height)

    def _sync_preview_space(self):
        # Leave the controls reachable on short displays with both drawers open.
        if not self._panel_expanded:
            self.preview_center.grid_remove()
        elif self.settings_frame.winfo_manager() and self.advanced_frame.winfo_manager():
            self.preview_center.grid_remove()
        else:
            self.preview_center.grid()

    def _toggle_settings(self) -> None:
        start = self._reverse_window_scaling(self.winfo_height())
        if self.settings_frame.winfo_ismapped():
            self.settings_frame.grid_remove()
        else:
            self.settings_frame.grid()
        self._sync_preview_space()
        self._fit_compact_height(start)

    def _toggle_advanced(self) -> None:
        start = self._reverse_window_scaling(self.winfo_height())
        if self.advanced_frame.winfo_ismapped():
            self.advanced_frame.grid_remove()
            self.advanced_btn.configure(
                text=self._t("advanced_show"),
                image=icons.get("chevron_right", 14, ui.TEXT_MUTED),
            )
        else:
            self.advanced_frame.grid()
            self.advanced_btn.configure(
                text=self._t("advanced_hide"),
                image=icons.get("chevron_down", 14, ui.TEXT_MUTED),
            )
        self._sync_preview_space()
        self._fit_compact_height(start)

    def _load_header_icon(self) -> ctk.CTkImage | None:
        png_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon.png")
        if PILImage is None or not os.path.isfile(png_path):
            return None
        try:
            img = PILImage.open(png_path)
            img.load()
            self._header_icon = ctk.CTkImage(light_image=img, dark_image=img, size=(26, 26))
            return self._header_icon
        except Exception:
            return None

    def _apply_window_icon(self) -> None:
        base_dir = os.path.dirname(os.path.abspath(__file__))
        ico_path = os.path.join(base_dir, "assets", "icon.ico")
        png_path = os.path.join(base_dir, "assets", "icon.png")
        try:
            if sys_platform.system() == "Windows" and os.path.isfile(ico_path):
                self.iconbitmap(ico_path)
            elif os.path.isfile(png_path):
                self._icon_img = PhotoImage(file=png_path)
                self.iconphoto(True, self._icon_img)
        except Exception:
            pass

    def _update_ytdlp(self) -> None:
        self.update_ytdlp_btn.configure(state="disabled", text=self._t("ytdlp_updating"))
        self._append_log("yt-dlp güncellemesi başlatıldı...")

        def worker() -> None:
            try:
                proc = subprocess.run(
                    [sys.executable, "-m", "pip", "install", "-U", "yt-dlp"],
                    capture_output=True,
                    text=True,
                    timeout=180,
                )
                ok = proc.returncode == 0
                out = (proc.stdout or proc.stderr or "").strip()
                last_line = out.splitlines()[-1] if out else ""
                self._safe_after(self._on_ytdlp_updated, ok, last_line)
            except Exception as exc:
                self._safe_after(self._on_ytdlp_updated, False, str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _on_ytdlp_updated(self, ok: bool, detail: str) -> None:
        ytdlp_ver = _ytdlp_version()
        self.update_ytdlp_btn.configure(state="normal", text=f"yt-dlp {ytdlp_ver}")
        if ok:
            self._append_log(
                f"yt-dlp güncellendi ({detail}). Yeni sürüm için uygulamayı yeniden başlatın."
            )
            self.status_label.configure(text=self._t("status_ytdlp_updated"))
        else:
            self._append_log(f"yt-dlp güncellenemedi: {detail}")

    def _start_bridge(self) -> None:
        if self.bridge.start():
            self.bridge_badge.configure(
                text=self._t("bridge_active", port=DEFAULT_PORT),
                **ui.badge("accent"),
            )
            self._append_log(
                f"Tarayıcı eklenti köprüsü aktif (http://127.0.0.1:{DEFAULT_PORT})."
            )
        else:
            self.bridge_badge.configure(
                text=self._t("bridge_off"),
                **ui.badge("neutral"),
            )
            self._append_log(
                f"Uyarı: Port {DEFAULT_PORT} meşgul; tarayıcı köprüsü başlatılamadı."
            )

    def _safe_after(self, callback: object, *args: object) -> None:
        if self._is_closing:
            return
        try:
            self.after(0, callback, *args)  # type: ignore[arg-type]
        except Exception:
            pass

    def _get_cookie_browser(self) -> str:
        return self._cookie_labels().get(self.cookie_menu.get(), "")

    def _get_media_type(self) -> str:
        rev = {v: k for k, v in self._format_labels().items()}
        return rev.get(self.format_seg.get(), "mp4")

    def _get_quality(self) -> str:
        return self._quality_canonical(self.quality_menu.get())

    def _get_audio_bitrate(self) -> str:
        raw = self.bitrate_menu.get().replace("k", "").strip()
        return raw if raw in ALLOWED_AUDIO_BITRATES else "192"

    def _get_concurrent_fragments(self) -> int:
        return clamp_concurrent_fragments(self.fragments_menu.get())

    def _get_parallel_downloads(self) -> int:
        return clamp_parallel_downloads(self.parallel_menu.get())

    def _rate_labels(self) -> dict[int, str]:
        return {
            mbps: (self._t("rate_unlimited") if mbps == 0 else f"{mbps} MB/s")
            for mbps in RATE_LIMIT_CHOICES_MBPS
        }

    def _get_rate_limit_mbps(self) -> int:
        selected = self.rate_menu.get()
        for mbps, label in self._rate_labels().items():
            if label == selected:
                return mbps
        return 0

    def _on_parallel_change(self, _value: str) -> None:
        self._save_current_settings()
        # A higher limit can start waiting items right away.
        self._fill_slots()
        self._sync_busy_ui()

    def _sync_format_controls(self, format_label: str) -> None:
        rev = {v: k for k, v in self._format_labels().items()}
        media_type = rev.get(format_label, "mp4")
        self.quality_menu.configure(state="normal" if media_type == "mp4" else "disabled")
        self.edit_compat_check.configure(
            state="normal" if media_type == "mp4" else "disabled"
        )
        self.bitrate_menu.configure(state="normal" if media_type == "mp3" else "disabled")

    def _save_current_settings(self) -> None:
        output_dir = self.dir_var.get().strip() or self.default_output_dir
        self.settings = {
            "output_dir": output_dir,
            "media_type": self._get_media_type(),
            "quality": self._get_quality(),
            "allow_playlist": bool(self.playlist_var.get()),
            "cookies_from_browser": self._get_cookie_browser(),
            "subtitles": bool(self.subtitles_var.get()),
            "sponsorblock": bool(self.sponsorblock_var.get()),
            "edit_compatible": bool(self.edit_compat_var.get()),
            "audio_bitrate": self._get_audio_bitrate(),
            "concurrent_fragments": self._get_concurrent_fragments(),
            "parallel_downloads": self._get_parallel_downloads(),
            "rate_limit_mbps": self._get_rate_limit_mbps(),
            "minimize_to_tray": bool(self.minimize_to_tray_var.get()),
            "panel_expanded": self._panel_expanded,
            "appearance": self.appearance,
            "language": self.lang,
            "theme": self.theme,
        }
        save_settings(self.settings)

    def _on_bridge_request(
        self,
        url: str,
        media_type: str,
        quality: str,
        auto_start: bool,
        referer: str = "",
        user_agent: str = "",
        origin: str = "",
        fallback_streams: list[tuple[str, str]] | None = None,
        page_title: str = "",
    ) -> None:
        self._safe_after(
            self._handle_bridge_request,
            url,
            media_type,
            quality,
            auto_start,
            referer,
            user_agent,
            origin,
            list(fallback_streams or []),
            page_title,
        )

    def _handle_bridge_request(
        self,
        url: str,
        media_type: str,
        quality: str,
        auto_start: bool,
        referer: str = "",
        user_agent: str = "",
        origin: str = "",
        fallback_streams: list[tuple[str, str]] | None = None,
        page_title: str = "",
    ) -> None:
        output_dir = self.dir_var.get().strip() or self.default_output_dir
        options = DownloadOptions(
            url=url,
            output_dir=output_dir,
            media_type=media_type,
            quality=quality,
            allow_playlist=False,
            referer=referer,
            user_agent=user_agent,
            origin=origin,
            fallback_streams=list(fallback_streams or []),
            page_title=page_title,
            cookies_from_browser=self._get_cookie_browser(),
            subtitles=bool(self.subtitles_var.get()),
            edit_compatible=bool(self.edit_compat_var.get()),
            audio_bitrate=self._get_audio_bitrate(),
            sponsorblock=bool(self.sponsorblock_var.get()),
            concurrent_fragments=self._get_concurrent_fragments(),
        )

        if auto_start and self._slots_full:
            self.download_queue.append(options)
            queue_len = len(self.download_queue)
            self._append_log(
                f"Tarayıcıdan kuyruğa eklendi (#{queue_len}): {url}"
            )
            self._update_queue_status()
            return

        self.url_var.set(url)
        fmt_map = self._format_labels()
        self.format_seg.set(fmt_map.get(media_type, fmt_map["mp4"]))
        self._on_format_change(self.format_seg.get())
        self.quality_menu.set(self._quality_display(quality))

        if auto_start:
            self._append_log(f"Tarayıcı eklentisinden istek alındı: {url}")
            self._begin_download(options)
        else:
            self._append_log(f"Tarayıcı eklentisinden link aktarıldı: {url}")
            self._restore_from_tray()
            self.lift()

    def _update_queue_status(self) -> None:
        count = len(self.download_queue)
        if count > 0:
            self.clear_queue_btn.grid()
            self.clear_queue_btn.configure(
                state="normal", text=self._t("queue_clear_count", count=count)
            )
            current = self.status_label.cget("text")
            queue_suffix = f"  |  {self._t('queue_prefix', count=count)}"
            if "Kuyruk:" in current or "Queue:" in current:
                updated = re.sub(
                    r"\s*\|\s*(?:Kuyruk|Queue):\s*\d+", queue_suffix, current
                )
            else:
                updated = f"{current}{queue_suffix}"
            self.status_label.configure(text=updated)
        else:
            self.clear_queue_btn.grid_remove()
            self.clear_queue_btn.configure(
                state="disabled", text=self._t("queue_clear")
            )
            current = self.status_label.cget("text")
            if "Kuyruk:" in current or "Queue:" in current:
                cleaned = re.sub(r"\s*\|\s*(?:Kuyruk|Queue):\s*\d+", "", current)
                self.status_label.configure(text=cleaned)
        self._refresh_queue_view()

    def _empty_list(self, parent, icon: str, message: str) -> None:
        parent.grid(row=1, column=0, sticky="nsew")
        parent.lift()
        center = ctk.CTkFrame(parent, fg_color="transparent", corner_radius=0)
        center.place(relx=0.5, rely=0.46, anchor="center")
        ctk.CTkLabel(
            center, text="", image=icons.get(icon, 24, self.accent),
            width=52, height=52, corner_radius=18, fg_color=ui.DOCK,
        ).pack(pady=(0, 8))
        ctk.CTkLabel(center, text=message, font=ui.font(14), text_color=ui.TEXT_MUTED).pack()

    def _refresh_queue_view(self) -> None:
        self.queue_empty.grid_remove()
        for child in self.queue_empty.winfo_children():
            child.destroy()
        for child in self.queue_scroll.winfo_children():
            child.destroy()
        for job in self._jobs.values():
            job.row_art = job.row_title = job.ring = None
            job.row_label = None

        if not self.download_queue and not self._jobs:
            self._empty_list(self.queue_empty, "list", self._t("queue_empty"))
            return

        heading_font = ctk.CTkFont(size=11, weight="bold")
        if self._jobs:
            ctk.CTkLabel(
                self.queue_scroll,
                text=self._t("queue_active_heading", count=len(self._jobs)),
                font=heading_font,
            ).pack(anchor="w", padx=8, pady=(4, 0))
        for job in self._jobs.values():
            row = ctk.CTkFrame(self.queue_scroll, fg_color=ui.SURFACE_2,
                               corner_radius=min(16, self.appearance["radius"]))
            row.pack(fill="x", padx=4, pady=4)
            row.grid_columnconfigure(1, weight=1)
            job.row_art = ctk.CTkLabel(row, text="", width=56, height=44, corner_radius=10,
                fg_color=ui.DOCK, image=job.art or icons.get("play", 24, self.accent))
            job.row_art.grid(row=0, column=0, rowspan=2, padx=6, pady=8)
            job.row_title = ctk.CTkLabel(row, text=job.title[:48], anchor="w",
                                         font=ui.font(13, "bold"), width=1)
            job.row_title.grid(row=0, column=1, sticky="sew")
            job.row_label = ctk.CTkLabel(row, text=self._job_row_text(job), anchor="w",
                                         font=ui.font(11), text_color=ui.TEXT_MUTED, width=1, wraplength=224, justify="left")
            job.row_label.grid(row=1, column=1, sticky="new")
            job.ring = desktop.Ring(row, row._get_widget_scaling())
            job.ring.set(job.percent, self.accent)
            job.ring.grid(row=0, column=2, rowspan=2, padx=4)
            ctk.CTkButton(
                row, text="", image=icons.get("close", 16, ui.DANGER), width=30, height=30,
                **ui.ghost_button(ui.DANGER, ui.DANGER_SOFT),
                command=lambda j=job.job_id: self._cancel_job(j),
            ).grid(row=0, column=3, rowspan=2, padx=(0, 10))

        if not self.download_queue:
            return
        if self._jobs:
            ctk.CTkLabel(
                self.queue_scroll,
                text=self._t("queue_waiting_heading", count=len(self.download_queue)),
                font=heading_font,
            ).pack(anchor="w", padx=8, pady=(6, 0))

        items = list(self.download_queue)
        for idx, opt in enumerate(items):
            row = ctk.CTkFrame(self.queue_scroll, fg_color=ui.SURFACE_2, corner_radius=10)
            row.pack(fill="x", padx=4, pady=3)
            row.grid_columnconfigure(0, weight=1)

            clip_tag = (
                f" [{opt.clip_start or '0'}-{opt.clip_end or self._t('clip_end_default')}]"
                if (opt.clip_start or opt.clip_end)
                else ""
            )
            meta = f"#{idx + 1}  {opt.media_type.upper()} ({opt.quality}){clip_tag}  •  {opt.url}"
            ctk.CTkLabel(
                row,
                text=meta[:95] + ("…" if len(meta) > 95 else ""), width=1,
                font=ctk.CTkFont(size=11),
                anchor="w",
            ).grid(row=0, column=0, padx=(8, 6), pady=5, sticky="ew")

            btns = ctk.CTkFrame(row, fg_color="transparent")
            btns.grid(row=0, column=1, padx=(0, 6), pady=4)

            ctk.CTkButton(
                btns,
                text="",
                image=icons.get("arrow_up", 14),
                width=26,
                height=24,
                **ui.ghost_button(ui.TEXT),
                state="normal" if idx > 0 else "disabled",
                command=lambda i=idx: self._move_queue_item(i, -1),
            ).pack(side="left", padx=2)
            ctk.CTkButton(
                btns,
                text="",
                image=icons.get("arrow_down", 14),
                width=26,
                height=24,
                **ui.ghost_button(ui.TEXT),
                state="normal" if idx < len(items) - 1 else "disabled",
                command=lambda i=idx: self._move_queue_item(i, 1),
            ).pack(side="left", padx=2)
            ctk.CTkButton(
                btns,
                text="",
                image=icons.get("close", 14, ui.DANGER),
                width=26,
                height=24,
                **ui.ghost_button(ui.DANGER, ui.DANGER_SOFT),
                command=lambda i=idx: self._remove_queue_item(i),
            ).pack(side="left", padx=(2, 0))

    def _job_row_text(self, job: _DownloadJob) -> str:
        parts = [job.options.media_type.upper()]
        if job.phase in ("processing", "finished"):
            parts.append(self._t("processing"))
        elif not job.phase:
            parts.append(self._t("preparing"))
        if job.total_bytes:
            parts.append(("≈" if job.estimated else "") + _format_filesize(job.total_bytes))
        elif job.downloaded_bytes:
            parts.append(_format_filesize(job.downloaded_bytes))
        if job.speed:
            parts.append(job.speed.strip())
        if job.eta:
            parts.append(self._t("eta_prefix", eta=job.eta.strip()).replace(" ", "\u00a0"))
        return " · ".join(parts)

    def _request_art(self, job, url):
        job.art_url = url

        def fetch():
            image = self._download_thumbnail_pil(url)
            if image is not None:
                self._safe_after(self._set_job_art, job.job_id, url, image)
        threading.Thread(target=fetch, daemon=True).start()

    @staticmethod
    def _card_image(image):
        scale = min(56 / image.width, 42 / image.height, 1)
        size = tuple(max(1, round(x * scale)) for x in image.size)
        return ctk.CTkImage(light_image=image, dark_image=image, size=size)

    def _set_job_art(self, job_id, url, image):
        job = self._jobs.get(job_id)
        if job is None or job.art_url != url:
            return
        job.art = self._card_image(image)
        if job.row_art is not None:
            job.row_art.configure(image=job.art)

    def _move_queue_item(self, index: int, delta: int) -> None:
        items = list(self.download_queue)
        target = index + delta
        if 0 <= index < len(items) and 0 <= target < len(items):
            items[index], items[target] = items[target], items[index]
            self.download_queue = deque(items)
            self._update_queue_status()

    def _remove_queue_item(self, index: int) -> None:
        items = list(self.download_queue)
        if 0 <= index < len(items):
            removed = items.pop(index)
            self.download_queue = deque(items)
            self._append_log(f"Kuyruktan kaldırıldı: {removed.url}")
            self._update_queue_status()

    def _clear_queue(self) -> None:
        count = len(self.download_queue)
        if count == 0:
            return
        self.download_queue.clear()
        self._update_queue_status()
        self._append_log(f"Kuyruktaki {count} indirme temizlendi.")

    def _record_history(self, saved_path: str, options: DownloadOptions | None) -> None:
        if not saved_path or os.path.isdir(saved_path):
            return
        size_bytes = 0
        try:
            if os.path.isfile(saved_path):
                size_bytes = os.path.getsize(saved_path)
        except Exception:
            pass
        entry = {
            "name": os.path.basename(saved_path),
            "path": saved_path,
            "url": options.url if options else "",
            "media_type": options.media_type.upper() if options else "",
            "size": _format_filesize(size_bytes),
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
        self.history_items.insert(0, entry)
        self.history_items = self.history_items[:MAX_HISTORY_ITEMS]
        save_history(self.history_items)
        self._refresh_history_view()

    def _refresh_history_view(self) -> None:
        self._history_rows.clear()
        self.history_empty.grid_remove()
        for child in self.history_empty.winfo_children():
            child.destroy()
        for child in self.history_scroll.winfo_children():
            child.destroy()

        total_count = len(self.history_items)
        self.history_count_label.configure(text=self._t("history_count", count=total_count))
        if total_count == 0:
            self.hist_toolbar.grid_remove()
            self._empty_list(self.history_empty, "download", self._t("history_empty"))
            return

        self.hist_toolbar.grid()
        query = self.history_search_entry.get().strip().lower()
        filtered = [
            item
            for item in self.history_items
            if not query
            or query in str(item.get("name") or "").lower()
            or query in str(item.get("media_type") or "").lower()
            or query in str(item.get("url") or "").lower()
            or query in str(item.get("timestamp") or "").lower()
        ]
        if not filtered:
            ctk.CTkLabel(
                self.history_scroll,
                text=self._t("history_no_match"),
                font=ctk.CTkFont(size=12),
                text_color=ui.TEXT_MUTED,
            ).pack(anchor="w", padx=8, pady=8)
            return

        for item in filtered[: self._history_limit]:
            row = ctk.CTkFrame(self.history_scroll, fg_color=ui.BG, corner_radius=13,
                               border_width=2, border_color=ui.BG)
            row.pack(fill="x", padx=1, pady=1)
            row.grid_columnconfigure(1, weight=1)

            name = str(item.get("name") or "")
            path = str(item.get("path") or "")
            url = str(item.get("url") or "")
            meta_parts = [p for p in (item.get("media_type"), item.get("size"), item.get("timestamp")) if p]
            subtitle = "  •  ".join(meta_parts)

            self._history_rows.append((row, url))
            ctk.CTkButton(
                row, text="", image=icons.get("play", 16, self.accent),
                width=42, height=42, corner_radius=11, **ui.secondary_button(),
                command=lambda p=path: self._open_file(p),
            ).grid(row=0, column=0, padx=(7, 0), pady=6)
            text_box = ctk.CTkFrame(row, fg_color="transparent")
            text_box.grid(row=0, column=1, padx=(10, 6), pady=4, sticky="ew")
            ctk.CTkLabel(
                text_box,
                text=name[:60] + ("…" if len(name) > 60 else ""), width=1,
                font=ui.font(13, "bold"),
                anchor="w", height=22,
            ).pack(fill="x")
            if subtitle:
                ctk.CTkLabel(
                    text_box,
                    text=subtitle, width=1, height=20,
                    font=ui.font(11),
                    text_color=ui.TEXT_MUTED,
                    anchor="w",
                ).pack(fill="x")

            if url:
                for widget in (text_box, *text_box.winfo_children()):
                    widget.configure(cursor="hand2")
                    widget.bind("<Button-1>", lambda _, u=url: self._load_history_url(u))
            ctk.CTkButton(
                row, text="", image=icons.get("folder", 17, ui.TEXT_MUTED),
                width=34, height=34, **ui.ghost_button(),
                command=lambda p=path: self._reveal_in_folder(p),
            ).grid(row=0, column=2, padx=(0, 8))

        self._highlight_history(self.url_var.get().strip())
        remaining = len(filtered) - self._history_limit
        if remaining > 0:
            ctk.CTkButton(
                self.history_scroll,
                text=self._t("history_more", count=remaining),
                height=28,
                font=ui.font(12),
                **ui.ghost_button(self.accent),
                command=self._show_more_history,
            ).pack(pady=(4, 6))

    def _show_more_history(self) -> None:
        self._history_limit += HISTORY_PAGE_SIZE
        self._refresh_history_view()

    def _schedule_history_search(self, _event: object = None) -> None:
        """Filter once typing pauses, not on every key press."""
        if self._history_search_after_id is not None:
            self.after_cancel(self._history_search_after_id)
        self._history_search_after_id = self.after(
            HISTORY_SEARCH_DELAY_MS, self._run_history_search
        )

    def _run_history_search(self) -> None:
        self._history_search_after_id = None
        self._history_limit = HISTORY_PAGE_SIZE
        self._refresh_history_view()

    def _highlight_history(self, url):
        for row, item_url in self._history_rows:
            color = self.accent if url and item_url == url else ui.BG
            if row.cget("border_color") != color:
                row.configure(border_color=color)

    def _load_history_url(self, url: str) -> None:
        self.url_var.set(url)
        self.url_entry.focus()

    def _clear_history(self) -> None:
        self.history_items.clear()
        save_history(self.history_items)
        self._refresh_history_view()

    def _open_file(self, path: str) -> None:
        if not path or not os.path.exists(path):
            self._append_log(f"Dosya bulunamadı: {path}")
            return
        try:
            system = sys_platform.system()
            if system == "Windows":
                os.startfile(path)  # type: ignore[attr-defined]
            elif system == "Darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
        except Exception as exc:
            self._append_log(f"Dosya açılamadı: {exc}")

    def _reveal_in_folder(self, path: str) -> None:
        if not path or not os.path.exists(path):
            self._append_log(f"Dosya bulunamadı: {path}")
            return
        try:
            system = sys_platform.system()
            if system == "Windows":
                subprocess.Popen(["explorer", f"/select,{os.path.normpath(path)}"])
            elif system == "Darwin":
                subprocess.Popen(["open", "-R", path])
            else:
                subprocess.Popen(["xdg-open", os.path.dirname(path)])
        except Exception as exc:
            self._append_log(f"Klasörde gösterilemedi: {exc}")

    def _refresh_settings_button(self) -> None:
        """Flag missing FFmpeg on the settings button, since its badge is hidden."""
        text = self._t("settings_btn")
        if not is_ffmpeg_available():
            text += " ⚠"
        self.settings_btn.configure(text=text)

    def _update_ffmpeg_status(self) -> None:
        self._refresh_settings_button()
        if is_ffmpeg_available():
            self.ffmpeg_badge.configure(
                text=self._t("ffmpeg_ready"),
                **ui.badge("success"),
            )
        else:
            self.ffmpeg_badge.configure(
                text=self._t("ffmpeg_missing"),
                **ui.badge("warn"),
            )
            self._append_log(
                "Uyarı: FFmpeg bulunamadı. 1080p birleştirme ve MP3 dönüştürme için FFmpeg gerekir."
            )

    def _clear_preview_thumbnail(self) -> None:
        self._preview_thumb_image = None
        self.preview_thumb_label.configure(image=self.preview_symbol, width=72, height=72)
        self._fit_compact_height()

    @staticmethod
    def _download_thumbnail_pil(url: str) -> object | None:
        if not url or PILImage is None or not is_valid_http_url(url):
            return None
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "Mozilla/5.0"}
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = resp.read(MAX_THUMBNAIL_BYTES + 1)
            if len(data) > MAX_THUMBNAIL_BYTES:
                return None
            with PILImage.open(io.BytesIO(data)) as image:
                if image.width * image.height > 16_000_000:
                    return None
                image.thumbnail(THUMBNAIL_SIZE)
                return image.convert("RGB")
        except Exception:
            return None

    def _sync_url_hint(self) -> None:
        if self.url_var.get():
            self.url_hint.place_forget()
            self.clear_btn.grid()
        else:
            self.clear_btn.grid_remove()
            if getattr(self.focus_get(), "master", None) is not self.url_entry:
                self.url_hint.place(x=4, rely=0.5, anchor="w")

    def _on_url_change(self, *_args: object) -> None:
        self._sync_url_hint()
        url = self.url_var.get().strip()
        self._highlight_history(url)
        if self._last_previewed_url and url != self._last_previewed_url:
            self._info_request_id += 1
            self._last_previewed_url = ""
            self.info_btn.configure(state="normal")
            if url:
                self._clear_preview_thumbnail()
                self.preview_label.configure(text=self._t("preview_hint"))
        if not url:
            self.platform_label.configure(text=self._t("url_placeholder"))
            self.preview_label.configure(text=self._t("preview_hint"))
            self._clear_preview_thumbnail()
            return
        platform_name = detect_platform(url)
        self.platform_label.configure(text=self._t("platform_label", name=platform_name))
        self._schedule_auto_preview()

    def _schedule_auto_preview(self) -> None:
        """Fetch the preview on its own shortly after a valid link is entered."""
        if self._preview_after_id is not None:
            try:
                self.after_cancel(self._preview_after_id)
            except Exception:
                pass
            self._preview_after_id = None
        url = self.url_var.get().strip()
        # Queue processing also sets the URL; do not compete with a download.
        if self.is_downloading or not is_valid_http_url(url):
            return
        if url == self._last_previewed_url:
            return
        self._preview_after_id = self.after(700, self._run_auto_preview)

    def _run_auto_preview(self) -> None:
        self._preview_after_id = None
        url = self.url_var.get().strip()
        if url and url != self._last_previewed_url and not self.is_downloading:
            self._fetch_preview()

    def _show_preview(self) -> None:
        """Reveal the inspector only for an explicit request, not auto-preview."""
        if self.settings_frame.winfo_manager():
            self._toggle_settings()
        if self.advanced_frame.winfo_manager():
            self._toggle_advanced()
        if not self._panel_expanded:
            self._toggle_panel()
        self._fetch_preview()

    def _fetch_preview(self) -> None:
        url = self.url_var.get().strip()
        if not is_valid_http_url(url):
            self.preview_label.configure(text=self._t("preview_invalid_url"))
            self._clear_preview_thumbnail()
            return

        self._last_previewed_url = url
        self._info_request_id += 1
        req_id = self._info_request_id
        cookies_browser = self._get_cookie_browser()
        self.info_btn.configure(state="disabled")
        self._clear_preview_thumbnail()
        self.preview_label.configure(text=self._t("preview_loading"))

        def worker() -> None:
            try:
                info = fetch_media_info(url, cookies_from_browser=cookies_browser)
                pil_img = self._download_thumbnail_pil(info.thumbnail)
                self._safe_after(self._on_preview_loaded, req_id, info, pil_img)
            except Exception as exc:
                self._safe_after(self._on_preview_error, req_id, str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _on_preview_loaded(
        self, req_id: int, info: MediaInfo, pil_img: object | None = None
    ) -> None:
        self.info_btn.configure(state="normal")
        if req_id != self._info_request_id:
            return
        if pil_img is not None:
            try:
                size = getattr(pil_img, "size", THUMBNAIL_SIZE)
                ctk_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=size)
                self._preview_thumb_image = self._card_image(pil_img)
                self.preview_thumb_label.configure(image=ctk_img, width=size[0], height=size[1])
                self._fit_compact_height()
            except Exception:
                self._clear_preview_thumbnail()
        else:
            self._clear_preview_thumbnail()

        parts = [info.title[:70] + ("…" if len(info.title) > 70 else "")]
        if info.uploader:
            parts.append(info.uploader)
        if info.is_playlist and info.entry_count:
            parts.append(self._t("preview_playlist", count=info.entry_count))
        else:
            dur = _format_duration(info.duration_seconds)
            if dur:
                parts.append(dur)
            if info.max_height:
                parts.append(self._t("preview_max_res", height=info.max_height))
        self.preview_label.configure(text=parts[0])
        self.platform_label.configure(text="  •  ".join(parts[1:]) or detect_platform(self.url_var.get()))

    def _on_preview_error(self, req_id: int, error_msg: str) -> None:
        self.info_btn.configure(state="normal")
        if req_id != self._info_request_id:
            return
        self._clear_preview_thumbnail()
        short_err = (
            error_msg.splitlines()[0][:90] if error_msg else self._t("unknown_error")
        )
        self.preview_label.configure(text=self._t("preview_error", err=short_err))

    def _open_batch_dialog(self) -> None:
        dialog = ctk.CTkToplevel(self)
        dialog.title(self._t("batch_title"))
        dialog.geometry("540x360")
        dialog.transient(self)
        dialog.grab_set()
        dialog.grid_columnconfigure(0, weight=1)
        dialog.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            dialog,
            text=self._t("batch_hint"),
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
        ).grid(row=0, column=0, padx=16, pady=(14, 6), sticky="ew")

        textbox = ctk.CTkTextbox(dialog)
        textbox.grid(row=1, column=0, padx=16, pady=(0, 10), sticky="nsew")

        feedback = ctk.CTkLabel(
            dialog, text="", font=ctk.CTkFont(size=11), text_color=ui.DANGER
        )
        feedback.grid(row=2, column=0, padx=16, pady=(0, 6), sticky="w")

        btn_row = ctk.CTkFrame(dialog, fg_color="transparent")
        btn_row.grid(row=3, column=0, padx=16, pady=(0, 14), sticky="ew")

        def load_txt() -> None:
            path = filedialog.askopenfilename(
                parent=dialog,
                title=self._t("batch_load_file"),
                filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
            )
            if not path:
                return
            try:
                with open(path, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read()
                if content.strip():
                    existing = textbox.get("1.0", "end").strip()
                    prefix = "\n" if existing else ""
                    textbox.insert("end", prefix + content.strip() + "\n")
            except Exception as exc:
                feedback.configure(text=str(exc))

        def submit() -> None:
            raw = textbox.get("1.0", "end")
            urls, skipped = parse_batch_urls(raw)
            if not urls:
                feedback.configure(text=self._t("batch_no_valid"))
                return
            self._enqueue_batch_urls(urls, skipped)
            dialog.destroy()

        ctk.CTkButton(
            btn_row,
            text=self._t("batch_load_file"),
            width=100,
            **ui.secondary_button(),
            command=load_txt,
        ).pack(side="left")

        ctk.CTkButton(
            btn_row,
            text=self._t("batch_add_queue"),
            width=120,
            command=submit,
        ).pack(side="right", padx=(8, 0))

        ctk.CTkButton(
            btn_row,
            text=self._t("batch_cancel"),
            width=84,
            **ui.secondary_button(),
            command=dialog.destroy,
        ).pack(side="right")

        textbox.focus()

    def _enqueue_batch_urls(self, urls: list[str], skipped: int = 0) -> None:
        self._save_current_settings()
        output_dir = self.dir_var.get().strip() or self.default_output_dir
        media_type = self._get_media_type()
        quality = self._get_quality()
        allow_playlist = bool(self.playlist_var.get())
        cookies_browser = self._get_cookie_browser()
        subtitles = bool(self.subtitles_var.get())
        edit_compatible = bool(self.edit_compat_var.get())
        audio_bitrate = self._get_audio_bitrate()
        sponsorblock = bool(self.sponsorblock_var.get())
        concurrent_fragments = self._get_concurrent_fragments()

        for url in urls:
            self.download_queue.append(
                DownloadOptions(
                    url=url,
                    output_dir=output_dir,
                    media_type=media_type,
                    quality=quality,
                    allow_playlist=allow_playlist,
                    cookies_from_browser=cookies_browser,
                    subtitles=subtitles,
                    edit_compatible=edit_compatible,
                    audio_bitrate=audio_bitrate,
                    sponsorblock=sponsorblock,
                    concurrent_fragments=concurrent_fragments,
                )
            )

        msg = self._t("batch_added", count=len(urls))
        if skipped:
            msg += f" ({skipped} skipped)"
        self._append_log(msg)
        self._update_queue_status()
        self._fill_slots()

    def _on_format_change(self, value: str) -> None:
        self._sync_format_controls(value)
        self._save_current_settings()

    def _paste_url(self) -> None:
        try:
            text = self.clipboard_get().strip()
            if text:
                self.url_var.set(text)
        except Exception:
            self._append_log("Panodan metin okunamadı.")

    def _clear_url(self) -> None:
        self.url_var.set("")
        self.url_entry.focus()

    def _choose_folder(self) -> None:
        current = self.dir_var.get().strip() or self.default_output_dir
        initial = current if os.path.isdir(current) else os.path.expanduser("~")
        selected = filedialog.askdirectory(initialdir=initial, title=self._t("choose_folder_title"))
        if selected:
            self.dir_var.set(selected)
            self._save_current_settings()

    def _open_folder(self) -> None:
        folder = self.dir_var.get().strip() or self.default_output_dir
        os.makedirs(folder, exist_ok=True)
        try:
            system = sys_platform.system()
            if system == "Windows":
                os.startfile(folder)  # type: ignore[attr-defined]
            elif system == "Darwin":
                subprocess.Popen(["open", folder])
            else:
                subprocess.Popen(["xdg-open", folder])
        except Exception as exc:
            self._append_log(f"Klasör açılamadı: {exc}")

    def _append_log(self, message: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_box.configure(state="normal")
        self.log_box.insert("end", f"[{timestamp}] {message}\n")
        self._log_line_count += 1
        if self._log_line_count > MAX_LOG_LINES:
            self.log_box.delete("1.0", "2.0")
            self._log_line_count = MAX_LOG_LINES
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _clear_log(self) -> None:
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")
        self._log_line_count = 0

    def _sync_busy_ui(self) -> None:
        self.island.sync()
        busy = self.is_downloading
        self.download_btn.configure(
            image=icons.get("plus" if self._slots_full else "download", 18, ui.ON_ACCENT, 2.4),
            text=self._t("queue_add") if self._slots_full else self._t("download_start"),
            state="normal",
        )
        self.cancel_btn.configure(state="normal" if busy else "disabled")
        if busy:
            self.title_label.grid_remove()
            self.progress_bar.grid()
            self.cancel_btn.grid()
        else:
            self.title_label.grid()
            self.progress_bar.grid_remove()
            self.cancel_btn.grid_remove()
        self._fit_compact_height()
        self._update_queue_status()

    def _set_retry_visible(self, visible: bool) -> None:
        if visible:
            self.retry_btn.configure(state="normal")
            self.retry_btn.grid()
        else:
            self.retry_btn.configure(state="disabled")
            self.retry_btn.grid_remove()

    def _start_download(self) -> None:
        url = self.url_var.get().strip()
        if not url:
            self.status_label.configure(text=self._t("err_empty_url"))
            self._append_log("Hata: Video bağlantısı boş.")
            return
        if not is_valid_http_url(url):
            self.status_label.configure(text=self._t("err_invalid_url"))
            self._append_log(f"Hata: Geçersiz URL ({url}).")
            return

        clip_start = self.clip_start_entry.get().strip()
        clip_end = self.clip_end_entry.get().strip()
        try:
            s_val = parse_timestamp_to_seconds(clip_start)
            e_val = parse_timestamp_to_seconds(clip_end)
            if s_val is not None and e_val is not None and e_val <= s_val:
                raise ValueError(self._t("err_clip_order"))
        except ValueError as exc:
            self.status_label.configure(text=str(exc))
            self._append_log(f"Hata: {exc}")
            return

        self._save_current_settings()
        output_dir = self.dir_var.get().strip() or self.default_output_dir
        media_type = self._get_media_type()
        quality = self._get_quality()
        allow_playlist = self.playlist_var.get()

        options = DownloadOptions(
            url=url,
            output_dir=output_dir,
            media_type=media_type,
            quality=quality,
            allow_playlist=allow_playlist,
            cookies_from_browser=self._get_cookie_browser(),
            subtitles=bool(self.subtitles_var.get()),
            edit_compatible=bool(self.edit_compat_var.get()),
            audio_bitrate=self._get_audio_bitrate(),
            clip_start=clip_start,
            clip_end=clip_end,
            sponsorblock=bool(self.sponsorblock_var.get()),
            concurrent_fragments=self._get_concurrent_fragments(),
        )

        if self._slots_full:
            self.download_queue.append(options)
            queue_len = len(self.download_queue)
            self._append_log(f"Kuyruğa eklendi (#{queue_len}): {url}")
            self._update_queue_status()
            return

        self._begin_download(options)

    def _begin_download(self, options: DownloadOptions) -> None:
        # The limit is read when the download starts, so queued items follow
        # the current setting. Each slot gets an equal share of the total.
        options.rate_limit = per_download_rate_limit(
            self._get_rate_limit_mbps(), self._get_parallel_downloads()
        )
        job = _DownloadJob(job_id=self._next_job_id, options=options)
        self._next_job_id += 1
        job.title = options.page_title or self._t("preparing")
        if options.url == self._last_previewed_url:
            job.art = self._preview_thumb_image
        self._jobs[job.job_id] = job
        if len(self._jobs) == 1:
            self.progress_bar.set(0)
        self._sync_busy_ui()

        platform_name = detect_platform(options.url)
        if len(self._jobs) == 1:
            self.status_label.configure(
                text=self._t("status_preparing", platform=platform_name)
            )
        else:
            self._refresh_aggregate_status()
        clip_info = (
            f" | Kesit {options.clip_start or '0'}-{options.clip_end or self._t('clip_end_default')}"
            if (options.clip_start or options.clip_end)
            else ""
        )
        self._append_log(
            f"Başlatıldı ({platform_name} | {options.media_type.upper()} | {options.quality}{clip_info}): {options.url}"
        )
        if options.rate_limit:
            self._append_log(
                f"Hız sınırı: bu indirme için {options.rate_limit / (1024 * 1024):.1f} MB/s"
                " (parçalar sırayla indirilir)."
            )

        worker = threading.Thread(
            target=self._run_download_worker, args=(job,), daemon=True
        )
        worker.start()

    def _retry_last_failed(self) -> None:
        if self._last_failed_options is None:
            return
        opts = self._last_failed_options
        self._last_failed_options = None
        self._set_retry_visible(False)
        if self._slots_full:
            self.download_queue.append(opts)
            self._append_log(f"Tekrar denemek için kuyruğa eklendi: {opts.url}")
            self._update_queue_status()
            return
        if not self.is_downloading:
            self.url_var.set(opts.url)
        self._begin_download(opts)

    def _cancel_download(self) -> None:
        """Cancel every running download and empty the queue."""
        if not self._jobs:
            return
        cleared = len(self.download_queue)
        self.download_queue.clear()
        for job in self._jobs.values():
            job.cancel_event.set()
        self.status_label.configure(text=self._t("status_cancelling"))
        if cleared:
            self._append_log(
                f"İptal isteği gönderildi (kuyruktaki {cleared} öğe temizlendi)."
            )
        else:
            self._append_log("İptal isteği gönderildi.")
        self._update_queue_status()

    def _cancel_job(self, job_id: int) -> None:
        """Cancel one running download; the queue keeps going."""
        job = self._jobs.get(job_id)
        if job is None or job.cancel_event.is_set():
            return
        job.cancel_event.set()
        self._append_log(f"İptal isteği gönderildi: {job.options.url}")

    def _run_download_worker(self, job: _DownloadJob) -> None:
        job_id = job.job_id

        def on_progress(info: ProgressInfo) -> None:
            self._safe_after(self._handle_progress, job_id, info)

        def on_log(msg: str) -> None:
            self._safe_after(self._append_log, msg)

        try:
            saved_path = download_media(
                options=job.options,
                on_progress=on_progress,
                on_log=on_log,
                cancel_event=job.cancel_event,
            )
            self._safe_after(self._on_download_success, job_id, saved_path)
        except DownloadCancelled:
            self._safe_after(self._on_download_cancelled, job_id)
        except Exception as exc:
            self._safe_after(self._on_download_error, job_id, str(exc))

    def _handle_progress(self, job_id: int, info: ProgressInfo) -> None:
        job = self._jobs.get(job_id)
        if job is None:
            return
        job.percent = info.percent
        job.message = info.message
        job.speed = info.speed
        job.eta = info.eta
        job.phase = info.status
        if info.status == "downloading":
            job.total_bytes = info.total_bytes
            job.downloaded_bytes = info.downloaded_bytes
            job.estimated = info.estimated
            title = info.title or job.options.page_title or info.filename
            if title and title != job.title:
                job.title = title
                if job.row_title is not None:
                    job.row_title.configure(text=title[:48])
            if info.thumbnail and not job.art_url and job.art is None:
                self._request_art(job, info.thumbnail)
        if job.ring is not None:
            job.ring.set(info.percent, self.accent)
        self.island.sync()
        if job.row_label is not None:
            details = self._job_row_text(job)
            if job.row_label.cget("text") != details:
                job.row_label.configure(text=details)
        self._refresh_aggregate_status()

    def _refresh_aggregate_status(self) -> None:
        """Main bar and status line: one download as before, several as an
        average with a count."""
        jobs = list(self._jobs.values())
        if not jobs:
            return
        if len(jobs) == 1:
            job = jobs[0]
            if not job.message:
                return  # keep the "preparing" text until progress arrives
            self.progress_bar.set(job.percent)
            parts = [job.message]
            if job.speed:
                parts.append(self._t("speed_prefix", speed=job.speed))
            if job.eta:
                parts.append(self._t("eta_prefix", eta=job.eta))
        else:
            avg = sum(j.percent for j in jobs) / len(jobs)
            self.progress_bar.set(avg)
            parts = [self._t("status_multi", count=len(jobs), percent=f"{avg * 100:.0f}")]
        if self.download_queue:
            parts.append(self._t("queue_prefix", count=len(self.download_queue)))
        self.status_label.configure(text="  |  ".join(parts))

    def _fill_slots(self) -> None:
        """Start waiting queue items until every parallel slot is busy."""
        while self.download_queue and not self._slots_full:
            next_options = self.download_queue.popleft()
            if not self._jobs:
                # Show the item in the form, as with a single download.
                self.url_var.set(next_options.url)
                fmt_map = self._format_labels()
                fmt_label = fmt_map.get(next_options.media_type, fmt_map["mp4"])
                self.format_seg.set(fmt_label)
                self._sync_format_controls(fmt_label)
                self.quality_menu.set(self._quality_display(next_options.quality))
            self._begin_download(next_options)

    def _after_job_ended(self, idle_status: str, idle_progress: float) -> None:
        self._fill_slots()
        self._sync_busy_ui()
        if self._jobs:
            self._refresh_aggregate_status()
        else:
            self.progress_bar.set(idle_progress)
            self.status_label.configure(text=idle_status)

    def _on_download_success(self, job_id: int, saved_path: str) -> None:
        job = self._jobs.pop(job_id, None)
        name = os.path.basename(saved_path)
        self._append_log(f"İndirme tamamlandı: {saved_path}")
        self._record_history(saved_path, job.options if job else None)
        self._after_job_ended(self._t("status_done", name=name), 1.0)

    def _on_download_cancelled(self, job_id: int) -> None:
        job = self._jobs.pop(job_id, None)
        if job is not None:
            self._append_log(f"İndirme iptal edildi: {job.options.url}")
        else:
            self._append_log("İndirme iptal edildi.")
        self._after_job_ended(self._t("status_cancelled"), 0.0)

    def _on_download_error(self, job_id: int, error_msg: str) -> None:
        job = self._jobs.pop(job_id, None)
        if job is not None:
            self._last_failed_options = job.options
            self._set_retry_visible(True)
        self._append_log(f"İndirme hatası: {error_msg}")
        self._after_job_ended(self._t("status_failed"), 0.0)

    def _minimize_to_tray(self) -> None:
        if not TRAY_AVAILABLE or pystray is None or PILImage is None:
            self._quit_app()
            return
        self.withdraw()
        if self._tray_icon is not None:
            return
        base_dir = os.path.dirname(os.path.abspath(__file__))
        png_path = os.path.join(base_dir, "assets", "icon.png")
        try:
            image = (
                PILImage.open(png_path)
                if os.path.isfile(png_path)
                else PILImage.new("RGB", (64, 64), color=(37, 99, 235))
            )
            menu = pystray.Menu(
                pystray.MenuItem(
                    self._t("tray_show"),
                    lambda _icon, _item: self._safe_after(self._restore_from_tray),
                    default=True,
                ),
                pystray.MenuItem(
                    self._t("tray_exit"),
                    lambda _icon, _item: self._safe_after(self._quit_app),
                ),
            )
            self._tray_icon = pystray.Icon(
                "VideoIndirici", image, self._t("app_title"), menu
            )
            threading.Thread(target=self._tray_icon.run, daemon=True).start()
        except Exception:
            self._restore_from_tray()

    def _restore_from_tray(self) -> None:
        self._stop_tray()
        self.deiconify()
        self.lift()
        self.focus_force()

    def _stop_tray(self) -> None:
        if self._tray_icon is not None:
            try:
                self._tray_icon.stop()
            except Exception:
                pass
            self._tray_icon = None

    def _on_close(self) -> None:
        if TRAY_AVAILABLE and self.minimize_to_tray_var.get():
            self._save_current_settings()
            self._minimize_to_tray()
            return
        self._quit_app()

    def _quit_app(self) -> None:
        self._is_closing = True
        self.island.close()
        self.panel_tween.stop()
        self._save_current_settings()
        self._stop_tray()
        for job in self._jobs.values():
            job.cancel_event.set()
        self.download_queue.clear()
        self.bridge.stop()
        self.destroy()


def main() -> None:
    try:
        app = VideoDownloaderApp()
        app.mainloop()
    except Exception:
        import traceback

        crash_path = os.path.join(os.path.dirname(_get_settings_path()), "crash.log")
        try:
            os.makedirs(os.path.dirname(crash_path), exist_ok=True)
            with open(crash_path, "a", encoding="utf-8") as f:
                f.write(f"\n--- {datetime.now().isoformat()} ---\n")
                traceback.print_exc(file=f)
        except Exception:
            pass
        raise


if __name__ == "__main__":
    main()
