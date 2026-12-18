from __future__ import annotations

import json
import os
import platform as sys_platform
import re
import subprocess
import sys
import threading
from collections import deque
from datetime import datetime
from tkinter import PhotoImage, filedialog

import customtkinter as ctk
import yt_dlp

from bridge import ALLOWED_MEDIA_TYPES, ALLOWED_QUALITIES, DEFAULT_PORT, LocalBridgeServer
from downloader import (
    ALLOWED_COOKIE_BROWSERS,
    DownloadCancelled,
    DownloadOptions,
    MediaInfo,
    ProgressInfo,
    detect_platform,
    download_media,
    fetch_media_info,
    is_ffmpeg_available,
    is_valid_http_url,
)

COOKIE_BROWSER_LABELS = {
    "Yok": "",
    "Chrome": "chrome",
    "Edge": "edge",
    "Brave": "brave",
    "Firefox": "firefox",
}
COOKIE_BROWSER_REVERSE = {v: k for k, v in COOKIE_BROWSER_LABELS.items()}
MAX_LOG_LINES = 500


def _format_duration(seconds: int) -> str:
    if seconds <= 0:
        return ""
    mins, secs = divmod(seconds, 60)
    hours, mins = divmod(mins, 60)
    if hours:
        return f"{hours}:{mins:02d}:{secs:02d}"
    return f"{mins}:{secs:02d}"


def _get_settings_path() -> str:
    if sys_platform.system() == "Windows":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, "VideoIndirici", "settings.json")
    return os.path.join(
        os.path.expanduser("~"), ".config", "video-downloader", "settings.json"
    )


def load_settings(default_output_dir: str) -> dict:
    defaults = {
        "output_dir": default_output_dir,
        "media_type": "mp4",
        "quality": "En İyi",
        "allow_playlist": False,
        "cookies_from_browser": "",
        "subtitles": False,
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

    return {
        "output_dir": output_dir,
        "media_type": media_type,
        "quality": quality,
        "allow_playlist": allow_playlist,
        "cookies_from_browser": cookies_browser,
        "subtitles": subtitles,
    }


def save_settings(data: dict) -> None:
    path = _get_settings_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


class VideoDownloaderApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title("Video İndirici")
        self.geometry("760x680")
        self.minsize(700, 600)
        self._apply_window_icon()

        self.default_output_dir = os.path.join(
            os.path.expanduser("~"), "Downloads", "VideoIndirici"
        )
        self.settings = load_settings(self.default_output_dir)
        self._is_closing = False
        self._log_line_count = 0
        self._info_request_id = 0
        self.cancel_event = threading.Event()
        self.is_downloading = False
        self.download_queue: deque[DownloadOptions] = deque()

        self.bridge = LocalBridgeServer(
            on_download_request=self._on_bridge_request,
            port=DEFAULT_PORT,
        )

        self._build_ui()
        self._update_ffmpeg_status()
        self._start_bridge()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(5, weight=1)

        # Header
        header_frame = ctk.CTkFrame(self, fg_color="transparent")
        header_frame.grid(row=0, column=0, padx=20, pady=(18, 8), sticky="ew")
        header_frame.grid_columnconfigure(0, weight=1)

        title_label = ctk.CTkLabel(
            header_frame,
            text="Video İndirici",
            font=ctk.CTkFont(size=22, weight="bold"),
        )
        title_label.grid(row=0, column=0, sticky="w")

        subtitle_label = ctk.CTkLabel(
            header_frame,
            text="YouTube  •  YouTube Shorts  •  TikTok  •  Instagram",
            font=ctk.CTkFont(size=12),
            text_color=("gray40", "gray70"),
        )
        subtitle_label.grid(row=1, column=0, sticky="w")

        badge_frame = ctk.CTkFrame(header_frame, fg_color="transparent")
        badge_frame.grid(row=0, column=1, rowspan=2, sticky="e")

        self.bridge_badge = ctk.CTkLabel(
            badge_frame,
            text="Köprü: Başlatılıyor...",
            font=ctk.CTkFont(size=11, weight="bold"),
            corner_radius=6,
            padx=9,
            pady=4,
        )
        self.bridge_badge.pack(side="left", padx=(0, 6))

        self.ffmpeg_badge = ctk.CTkLabel(
            badge_frame,
            text="FFmpeg: ...",
            font=ctk.CTkFont(size=11, weight="bold"),
            corner_radius=6,
            padx=9,
            pady=4,
        )
        self.ffmpeg_badge.pack(side="left", padx=(0, 6))

        ytdlp_ver = getattr(yt_dlp.version, "__version__", "?")
        self.update_ytdlp_btn = ctk.CTkButton(
            badge_frame,
            text=f"yt-dlp {ytdlp_ver} ↻",
            width=116,
            height=26,
            font=ctk.CTkFont(size=11),
            fg_color="transparent",
            border_width=1,
            text_color=("gray20", "gray85"),
            command=self._update_ytdlp,
        )
        self.update_ytdlp_btn.pack(side="left")

        # URL input card
        url_frame = ctk.CTkFrame(self)
        url_frame.grid(row=1, column=0, padx=20, pady=8, sticky="ew")
        url_frame.grid_columnconfigure(0, weight=1)

        url_top = ctk.CTkFrame(url_frame, fg_color="transparent")
        url_top.grid(row=0, column=0, columnspan=4, padx=14, pady=(10, 4), sticky="ew")
        url_top.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            url_top, text="Video Bağlantısı (URL)", font=ctk.CTkFont(weight="bold")
        ).grid(row=0, column=0, sticky="w")

        self.platform_label = ctk.CTkLabel(
            url_top,
            text="Platform: —",
            font=ctk.CTkFont(size=12),
            text_color=("gray35", "gray70"),
        )
        self.platform_label.grid(row=0, column=1, sticky="e")

        self.url_var = ctk.StringVar()
        self.url_var.trace_add("write", self._on_url_change)

        self.url_entry = ctk.CTkEntry(
            url_frame,
            textvariable=self.url_var,
            placeholder_text="https://www.youtube.com/watch?v=... veya Instagram / TikTok linki",
            height=38,
        )
        self.url_entry.grid(row=1, column=0, padx=(14, 6), pady=(0, 6), sticky="ew")
        self.url_entry.bind("<Return>", lambda _event: self._start_download())

        self.info_btn = ctk.CTkButton(
            url_frame,
            text="Bilgi",
            width=64,
            height=38,
            fg_color="transparent",
            border_width=1,
            text_color=("gray15", "gray90"),
            command=self._fetch_preview,
        )
        self.info_btn.grid(row=1, column=1, padx=4, pady=(0, 6))

        self.paste_btn = ctk.CTkButton(
            url_frame, text="Yapıştır", width=78, height=38, command=self._paste_url
        )
        self.paste_btn.grid(row=1, column=2, padx=4, pady=(0, 6))

        self.clear_btn = ctk.CTkButton(
            url_frame,
            text="Temizle",
            width=72,
            height=38,
            fg_color="transparent",
            border_width=1,
            text_color=("gray15", "gray90"),
            command=self._clear_url,
        )
        self.clear_btn.grid(row=1, column=3, padx=(4, 14), pady=(0, 6))

        self.preview_label = ctk.CTkLabel(
            url_frame,
            text="Önizleme için 'Bilgi' butonuna tıklayın.",
            font=ctk.CTkFont(size=11),
            text_color=("gray40", "gray65"),
            anchor="w",
        )
        self.preview_label.grid(
            row=2, column=0, columnspan=4, padx=14, pady=(0, 10), sticky="ew"
        )

        # Format, quality & folder options card
        options_frame = ctk.CTkFrame(self)
        options_frame.grid(row=2, column=0, padx=20, pady=8, sticky="ew")
        options_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(options_frame, text="Format:", font=ctk.CTkFont(weight="bold")).grid(
            row=0, column=0, padx=(14, 10), pady=(14, 8), sticky="w"
        )

        self.format_seg = ctk.CTkSegmentedButton(
            options_frame,
            values=["MP4 (Video)", "MP3 (Ses)"],
            command=self._on_format_change,
        )
        initial_format = (
            "MP3 (Ses)" if self.settings["media_type"] == "mp3" else "MP4 (Video)"
        )
        self.format_seg.set(initial_format)
        self.format_seg.grid(row=0, column=1, padx=4, pady=(14, 8), sticky="w")

        ctk.CTkLabel(options_frame, text="Kalite:", font=ctk.CTkFont(weight="bold")).grid(
            row=0, column=2, padx=(14, 8), pady=(14, 8), sticky="e"
        )

        self.quality_menu = ctk.CTkOptionMenu(
            options_frame,
            values=["En İyi", "2160p", "1440p", "1080p", "720p", "480p", "360p"],
            width=120,
            command=lambda _val: self._save_current_settings(),
        )
        self.quality_menu.set(self.settings["quality"])
        if initial_format == "MP3 (Ses)":
            self.quality_menu.configure(state="disabled")
        self.quality_menu.grid(row=0, column=3, padx=(0, 14), pady=(14, 8), sticky="e")

        ctk.CTkLabel(options_frame, text="Klasör:", font=ctk.CTkFont(weight="bold")).grid(
            row=1, column=0, padx=(14, 10), pady=8, sticky="w"
        )

        self.dir_var = ctk.StringVar(value=self.settings["output_dir"])
        self.dir_entry = ctk.CTkEntry(options_frame, textvariable=self.dir_var, height=34)
        self.dir_entry.grid(row=1, column=1, columnspan=2, padx=(4, 6), pady=8, sticky="ew")

        dir_btn_frame = ctk.CTkFrame(options_frame, fg_color="transparent")
        dir_btn_frame.grid(row=1, column=3, padx=(0, 14), pady=8, sticky="e")

        self.browse_btn = ctk.CTkButton(
            dir_btn_frame, text="Seç", width=56, height=34, command=self._choose_folder
        )
        self.browse_btn.pack(side="left", padx=(0, 6))

        self.open_dir_btn = ctk.CTkButton(
            dir_btn_frame,
            text="Aç",
            width=56,
            height=34,
            fg_color="transparent",
            border_width=1,
            text_color=("gray15", "gray90"),
            command=self._open_folder,
        )
        self.open_dir_btn.pack(side="left")

        self.playlist_var = ctk.BooleanVar(value=self.settings["allow_playlist"])
        self.playlist_check = ctk.CTkCheckBox(
            options_frame,
            text="Playlist tamamını indir",
            variable=self.playlist_var,
            command=self._save_current_settings,
        )
        self.playlist_check.grid(
            row=2, column=0, columnspan=2, padx=14, pady=(4, 6), sticky="w"
        )

        self.subtitles_var = ctk.BooleanVar(value=self.settings["subtitles"])
        self.subtitles_check = ctk.CTkCheckBox(
            options_frame,
            text="Altyazı indir (TR/EN)",
            variable=self.subtitles_var,
            command=self._save_current_settings,
        )
        self.subtitles_check.grid(
            row=3, column=0, columnspan=2, padx=14, pady=(0, 12), sticky="w"
        )

        ctk.CTkLabel(options_frame, text="Çerez:", font=ctk.CTkFont(weight="bold")).grid(
            row=2, column=2, rowspan=2, padx=(14, 8), pady=(4, 12), sticky="e"
        )

        self.cookie_menu = ctk.CTkOptionMenu(
            options_frame,
            values=list(COOKIE_BROWSER_LABELS.keys()),
            width=120,
            command=lambda _val: self._save_current_settings(),
        )
        self.cookie_menu.set(
            COOKIE_BROWSER_REVERSE.get(self.settings["cookies_from_browser"], "Yok")
        )
        self.cookie_menu.grid(
            row=2, column=3, rowspan=2, padx=(0, 14), pady=(4, 12), sticky="e"
        )

        # Action buttons
        action_frame = ctk.CTkFrame(self, fg_color="transparent")
        action_frame.grid(row=3, column=0, padx=20, pady=8, sticky="ew")
        action_frame.grid_columnconfigure(0, weight=1)

        self.download_btn = ctk.CTkButton(
            action_frame,
            text="İndirmeyi Başlat",
            height=42,
            font=ctk.CTkFont(size=15, weight="bold"),
            command=self._start_download,
        )
        self.download_btn.grid(row=0, column=0, padx=(0, 8), sticky="ew")

        self.clear_queue_btn = ctk.CTkButton(
            action_frame,
            text="Kuyruğu Temizle",
            width=136,
            height=42,
            fg_color="transparent",
            border_width=1,
            text_color=("gray15", "gray90"),
            state="disabled",
            command=self._clear_queue,
        )
        self.clear_queue_btn.grid(row=0, column=1, padx=(0, 8))

        self.cancel_btn = ctk.CTkButton(
            action_frame,
            text="İptal",
            width=96,
            height=42,
            fg_color="#b91c1c",
            hover_color="#991b1b",
            state="disabled",
            command=self._cancel_download,
        )
        self.cancel_btn.grid(row=0, column=2)

        # Progress bar & status
        progress_frame = ctk.CTkFrame(self, fg_color="transparent")
        progress_frame.grid(row=4, column=0, padx=20, pady=(4, 6), sticky="ew")
        progress_frame.grid_columnconfigure(0, weight=1)

        self.progress_bar = ctk.CTkProgressBar(progress_frame, height=14)
        self.progress_bar.set(0)
        self.progress_bar.grid(row=0, column=0, columnspan=2, sticky="ew")

        self.status_label = ctk.CTkLabel(
            progress_frame,
            text="Hazır.",
            font=ctk.CTkFont(size=12),
            text_color=("gray35", "gray75"),
            anchor="w",
        )
        self.status_label.grid(row=1, column=0, pady=(6, 0), sticky="ew")

        self.clear_log_btn = ctk.CTkButton(
            progress_frame,
            text="Logu Temizle",
            width=94,
            height=24,
            font=ctk.CTkFont(size=11),
            fg_color="transparent",
            border_width=1,
            text_color=("gray30", "gray75"),
            command=self._clear_log,
        )
        self.clear_log_btn.grid(row=1, column=1, pady=(6, 0), padx=(8, 0), sticky="e")

        # Log area
        self.log_box = ctk.CTkTextbox(self, height=140, state="disabled")
        self.log_box.grid(row=5, column=0, padx=20, pady=(4, 18), sticky="nsew")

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
        self.update_ytdlp_btn.configure(state="disabled", text="Güncelleniyor...")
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
        ytdlp_ver = getattr(yt_dlp.version, "__version__", "?")
        self.update_ytdlp_btn.configure(state="normal", text=f"yt-dlp {ytdlp_ver} ↻")
        if ok:
            self._append_log(
                f"yt-dlp güncellendi ({detail}). Yeni sürüm için uygulamayı yeniden başlatın."
            )
            self.status_label.configure(
                text="yt-dlp güncellendi. Uygulamayı yeniden başlatın."
            )
        else:
            self._append_log(f"yt-dlp güncellenemedi: {detail}")

    def _start_bridge(self) -> None:
        if self.bridge.start():
            self.bridge_badge.configure(
                text=f"Eklenti Köprüsü: :{DEFAULT_PORT}",
                fg_color="#1d4ed8",
                text_color="white",
            )
            self._append_log(
                f"Tarayıcı eklenti köprüsü aktif (http://127.0.0.1:{DEFAULT_PORT})."
            )
        else:
            self.bridge_badge.configure(
                text="Eklenti Köprüsü: Kapalı",
                fg_color="#6b7280",
                text_color="white",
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
        return COOKIE_BROWSER_LABELS.get(self.cookie_menu.get(), "")

    def _save_current_settings(self) -> None:
        output_dir = self.dir_var.get().strip() or self.default_output_dir
        media_type = "mp3" if self.format_seg.get() == "MP3 (Ses)" else "mp4"
        quality = self.quality_menu.get()
        allow_playlist = bool(self.playlist_var.get())
        cookies_browser = self._get_cookie_browser()
        subtitles = bool(self.subtitles_var.get())
        self.settings = {
            "output_dir": output_dir,
            "media_type": media_type,
            "quality": quality,
            "allow_playlist": allow_playlist,
            "cookies_from_browser": cookies_browser,
            "subtitles": subtitles,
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
    ) -> None:
        self._safe_after(
            self._handle_bridge_request,
            url,
            media_type,
            quality,
            auto_start,
            referer,
            user_agent,
        )

    def _handle_bridge_request(
        self,
        url: str,
        media_type: str,
        quality: str,
        auto_start: bool,
        referer: str = "",
        user_agent: str = "",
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
            cookies_from_browser=self._get_cookie_browser(),
            subtitles=bool(self.subtitles_var.get()),
        )

        if self.is_downloading:
            if not auto_start:
                self._append_log(
                    f"Aktif indirme sürüyor; sadece link aktarımı kuyruğa eklenmedi: {url}"
                )
                return
            self.download_queue.append(options)
            queue_len = len(self.download_queue)
            self._append_log(
                f"Tarayıcıdan kuyruğa eklendi (#{queue_len}): {url}"
            )
            self._update_queue_status()
            return

        self.url_var.set(url)
        self.format_seg.set("MP3 (Ses)" if media_type == "mp3" else "MP4 (Video)")
        self._on_format_change(self.format_seg.get())
        self.quality_menu.set(quality)

        if auto_start:
            self._append_log(f"Tarayıcı eklentisinden istek alındı: {url}")
            self._begin_download(options)
        else:
            self._append_log(f"Tarayıcı eklentisinden link aktarıldı: {url}")
            self.lift()

    def _update_queue_status(self) -> None:
        count = len(self.download_queue)
        if count > 0:
            self.clear_queue_btn.configure(
                state="normal", text=f"Kuyruğu Temizle ({count})"
            )
            current = self.status_label.cget("text")
            queue_suffix = f"  |  Kuyruk: {count}"
            if "Kuyruk:" in current:
                updated = re.sub(r"\s*\|\s*Kuyruk:\s*\d+", queue_suffix, current)
            else:
                updated = f"{current}{queue_suffix}"
            self.status_label.configure(text=updated)
        else:
            self.clear_queue_btn.configure(
                state="disabled", text="Kuyruğu Temizle"
            )
            current = self.status_label.cget("text")
            if "Kuyruk:" in current:
                cleaned = re.sub(r"\s*\|\s*Kuyruk:\s*\d+", "", current)
                self.status_label.configure(text=cleaned)

    def _clear_queue(self) -> None:
        count = len(self.download_queue)
        if count == 0:
            return
        self.download_queue.clear()
        self._update_queue_status()
        self._append_log(f"Kuyruktaki {count} indirme temizlendi.")

    def _update_ffmpeg_status(self) -> None:
        if is_ffmpeg_available():
            self.ffmpeg_badge.configure(
                text="FFmpeg: Hazır",
                fg_color="#166534",
                text_color="white",
            )
        else:
            self.ffmpeg_badge.configure(
                text="FFmpeg: Eksik",
                fg_color="#9a3412",
                text_color="white",
            )
            self._append_log(
                "Uyarı: FFmpeg bulunamadı. 1080p birleştirme ve MP3 dönüştürme için FFmpeg gerekir."
            )

    def _on_url_change(self, *_args: object) -> None:
        url = self.url_var.get().strip()
        if not url:
            self.platform_label.configure(text="Platform: —")
            self.preview_label.configure(
                text="Önizleme için 'Bilgi' butonuna tıklayın."
            )
            return
        platform_name = detect_platform(url)
        self.platform_label.configure(text=f"Platform: {platform_name}")

    def _fetch_preview(self) -> None:
        url = self.url_var.get().strip()
        if not is_valid_http_url(url):
            self.preview_label.configure(text="Önizleme için geçerli bir http/https URL girin.")
            return

        self._info_request_id += 1
        req_id = self._info_request_id
        cookies_browser = self._get_cookie_browser()
        self.info_btn.configure(state="disabled")
        self.preview_label.configure(text="Video bilgisi alınıyor...")

        def worker() -> None:
            try:
                info = fetch_media_info(url, cookies_from_browser=cookies_browser)
                self._safe_after(self._on_preview_loaded, req_id, info)
            except Exception as exc:
                self._safe_after(self._on_preview_error, req_id, str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _on_preview_loaded(self, req_id: int, info: MediaInfo) -> None:
        self.info_btn.configure(state="normal")
        if req_id != self._info_request_id:
            return
        parts = [info.title[:70] + ("…" if len(info.title) > 70 else "")]
        if info.uploader:
            parts.append(info.uploader)
        if info.is_playlist and info.entry_count:
            parts.append(f"Playlist ({info.entry_count} öğe)")
        else:
            dur = _format_duration(info.duration_seconds)
            if dur:
                parts.append(dur)
            if info.max_height:
                parts.append(f"Maks {info.max_height}p")
        self.preview_label.configure(text="  •  ".join(parts))

    def _on_preview_error(self, req_id: int, error_msg: str) -> None:
        self.info_btn.configure(state="normal")
        if req_id != self._info_request_id:
            return
        short_err = error_msg.splitlines()[0][:90] if error_msg else "Bilinmeyen hata"
        self.preview_label.configure(text=f"Bilgi alınamadı: {short_err}")

    def _on_format_change(self, value: str) -> None:
        if value == "MP3 (Ses)":
            self.quality_menu.configure(state="disabled")
        else:
            self.quality_menu.configure(state="normal")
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
        selected = filedialog.askdirectory(initialdir=initial, title="Kayıt Klasörü Seç")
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

    def _set_busy(self, busy: bool) -> None:
        self.is_downloading = busy
        self.download_btn.configure(
            text="Kuyruğa Ekle" if busy else "İndirmeyi Başlat",
            state="normal",
        )
        self.cancel_btn.configure(state="normal" if busy else "disabled")
        self._update_queue_status()

    def _start_download(self) -> None:
        url = self.url_var.get().strip()
        if not url:
            self.status_label.configure(text="Lütfen önce bir video bağlantısı girin.")
            self._append_log("Hata: Video bağlantısı boş.")
            return
        if not is_valid_http_url(url):
            self.status_label.configure(text="Geçerli bir http/https bağlantısı girin.")
            self._append_log(f"Hata: Geçersiz URL ({url}).")
            return

        self._save_current_settings()
        output_dir = self.dir_var.get().strip() or self.default_output_dir
        media_type = "mp3" if self.format_seg.get() == "MP3 (Ses)" else "mp4"
        quality = self.quality_menu.get()
        allow_playlist = self.playlist_var.get()

        options = DownloadOptions(
            url=url,
            output_dir=output_dir,
            media_type=media_type,
            quality=quality,
            allow_playlist=allow_playlist,
            cookies_from_browser=self._get_cookie_browser(),
            subtitles=bool(self.subtitles_var.get()),
        )

        if self.is_downloading:
            self.download_queue.append(options)
            queue_len = len(self.download_queue)
            self._append_log(f"Kuyruğa eklendi (#{queue_len}): {url}")
            self._update_queue_status()
            return

        self._begin_download(options)

    def _begin_download(self, options: DownloadOptions) -> None:
        self.cancel_event.clear()
        self.progress_bar.set(0)
        self._set_busy(True)

        platform_name = detect_platform(options.url)
        self.status_label.configure(text=f"{platform_name} bağlantısı hazırlanıyor...")
        self._append_log(
            f"Başlatıldı ({platform_name} | {options.media_type.upper()} | {options.quality}): {options.url}"
        )

        worker = threading.Thread(
            target=self._run_download_worker, args=(options,), daemon=True
        )
        worker.start()

    def _cancel_download(self) -> None:
        if self.is_downloading:
            self.cancel_event.set()
            self.status_label.configure(text="İptal ediliyor...")
            self._append_log("İptal isteği gönderildi.")

    def _run_download_worker(self, options: DownloadOptions) -> None:
        def on_progress(info: ProgressInfo) -> None:
            self._safe_after(self._handle_progress, info)

        def on_log(msg: str) -> None:
            self._safe_after(self._append_log, msg)

        try:
            saved_path = download_media(
                options=options,
                on_progress=on_progress,
                on_log=on_log,
                cancel_event=self.cancel_event,
            )
            self._safe_after(self._on_download_success, saved_path)
        except DownloadCancelled:
            self._safe_after(self._on_download_cancelled)
        except Exception as exc:
            self._safe_after(self._on_download_error, str(exc))

    def _handle_progress(self, info: ProgressInfo) -> None:
        self.progress_bar.set(info.percent)
        parts = [info.message]
        if info.speed:
            parts.append(f"Hız: {info.speed}")
        if info.eta:
            parts.append(f"Kalan: {info.eta}")
        if self.download_queue:
            parts.append(f"Kuyruk: {len(self.download_queue)}")
        self.status_label.configure(text="  |  ".join(parts))

    def _process_next_in_queue(self) -> None:
        if self.download_queue:
            next_options = self.download_queue.popleft()
            self.url_var.set(next_options.url)
            self.format_seg.set(
                "MP3 (Ses)" if next_options.media_type == "mp3" else "MP4 (Video)"
            )
            self.quality_menu.set(next_options.quality)
            self._begin_download(next_options)

    def _on_download_success(self, saved_path: str) -> None:
        self.progress_bar.set(1.0)
        self._set_busy(False)
        name = os.path.basename(saved_path)
        self.status_label.configure(text=f"Tamamlandı: {name}")
        self._append_log(f"İndirme tamamlandı: {saved_path}")
        self._process_next_in_queue()

    def _on_download_cancelled(self) -> None:
        self.progress_bar.set(0)
        cleared = len(self.download_queue)
        self.download_queue.clear()
        self._set_busy(False)
        self.status_label.configure(text="İndirme iptal edildi.")
        if cleared:
            self._append_log(
                f"İndirme iptal edildi (kuyruktaki {cleared} öğe temizlendi)."
            )
        else:
            self._append_log("İndirme iptal edildi.")

    def _on_download_error(self, error_msg: str) -> None:
        self.progress_bar.set(0)
        self._set_busy(False)
        self.status_label.configure(text="İndirme başarısız oldu. Ayrıntı logda.")
        self._append_log(f"İndirme hatası: {error_msg}")
        self._process_next_in_queue()

    def _on_close(self) -> None:
        self._is_closing = True
        self._save_current_settings()
        self.cancel_event.set()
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
