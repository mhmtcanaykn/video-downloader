from __future__ import annotations

import os
import re
import shutil
import threading
from dataclasses import dataclass
from typing import Callable, Optional
from urllib.parse import urlparse

import yt_dlp
from yt_dlp.utils import download_range_func

APP_VERSION = "1.2.0"
SPONSORBLOCK_CATEGORIES = ("sponsor", "intro", "outro", "selfpromo")


class DownloadCancelled(Exception):
    """Raised when the user cancels an active download."""


@dataclass
class DownloadOptions:
    url: str
    output_dir: str
    media_type: str = "mp4"  # "mp4", "mp3", or "wav"
    quality: str = "En İyi"  # "En İyi", "2160p", "1440p", "1080p", "720p", "480p", "360p"
    allow_playlist: bool = False
    referer: str = ""
    user_agent: str = ""
    cookies_from_browser: str = ""  # "", "chrome", "edge", "brave", "firefox"
    subtitles: bool = False
    embed_metadata: bool = True
    edit_compatible: bool = False  # Prefer H.264 (avc1) + AAC (mp4a) for NLEs
    audio_bitrate: str = "192"  # "128", "192", "320" (for MP3)
    embed_thumbnail: bool = True  # Embed cover art for MP3 when FFmpeg is available
    clip_start: str = ""  # Optional "MM:SS" or "HH:MM:SS" or seconds
    clip_end: str = ""  # Optional "MM:SS" or "HH:MM:SS" or seconds
    sponsorblock: bool = False  # Remove sponsor/intro/outro/selfpromo segments


@dataclass
class MediaInfo:
    title: str
    uploader: str = ""
    duration_seconds: int = 0
    is_playlist: bool = False
    entry_count: int = 0
    max_height: int = 0
    thumbnail: str = ""


ALLOWED_COOKIE_BROWSERS = {"", "chrome", "edge", "brave", "firefox"}
ALLOWED_AUDIO_BITRATES = {"128", "192", "320"}


@dataclass
class ProgressInfo:
    status: str  # "downloading", "processing", "finished"
    percent: float  # 0.0 - 1.0
    speed: str = ""
    eta: str = ""
    filename: str = ""
    message: str = ""


def is_ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def is_valid_http_url(url: str) -> bool:
    try:
        parsed = urlparse(url.strip())
        return parsed.scheme in ("http", "https") and bool(parsed.netloc)
    except Exception:
        return False


def parse_batch_urls(raw_text: str) -> tuple[list[str], int]:
    """Extract unique valid http/https URLs from multi-line text.

    Returns (valid_urls, skipped_non_empty_lines).
    """
    valid: list[str] = []
    seen: set[str] = set()
    skipped = 0
    for raw_line in (raw_text or "").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if is_valid_http_url(line):
            if line not in seen:
                seen.add(line)
                valid.append(line)
        else:
            skipped += 1
    return valid, skipped


def _host_matches(host: str, domain: str) -> bool:
    return host == domain or host.endswith(f".{domain}")


def detect_platform(url: str) -> str:
    try:
        parsed = urlparse(url.strip())
        host = (parsed.hostname or "").lower()
        path = (parsed.path or "").lower()
    except Exception:
        return "Bilinmeyen"

    if _host_matches(host, "youtube.com") or _host_matches(host, "youtu.be"):
        if "/shorts/" in path:
            return "YouTube Shorts"
        return "YouTube"
    if _host_matches(host, "tiktok.com"):
        return "TikTok"
    if _host_matches(host, "instagram.com") or _host_matches(host, "instagr.am"):
        return "Instagram"
    return "Diğer"


def _strip_ansi(text: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*m", "", text).strip()


def parse_timestamp_to_seconds(value: str) -> Optional[float]:
    """Parse 'SS', 'MM:SS', or 'HH:MM:SS' (optional decimals) into seconds."""
    text = (value or "").strip()
    if not text:
        return None
    parts = text.split(":")
    if len(parts) > 3:
        raise ValueError(f"Geçersiz zaman biçimi: '{value}' (ör: 01:15 veya 00:01:15).")
    try:
        nums = [float(p) for p in parts]
    except ValueError as exc:
        raise ValueError(
            f"Geçersiz zaman biçimi: '{value}' (ör: 01:15 veya 00:01:15)."
        ) from exc
    if any(n < 0 for n in nums):
        raise ValueError("Zaman değeri negatif olamaz.")
    if len(nums) == 1:
        return nums[0]
    if len(nums) == 2:
        if nums[1] >= 60:
            raise ValueError(f"Saniye 60'tan küçük olmalı: '{value}'.")
        return nums[0] * 60 + nums[1]
    if nums[1] >= 60 or nums[2] >= 60:
        raise ValueError(f"Dakika ve saniye 60'tan küçük olmalı: '{value}'.")
    return nums[0] * 3600 + nums[1] * 60 + nums[2]


def _build_format_selector(
    media_type: str,
    quality: str,
    ffmpeg_available: bool = True,
    edit_compatible: bool = False,
) -> str:
    if media_type in ("mp3", "wav"):
        return "bestaudio/best"

    height_map = {
        "2160p": 2160,
        "1440p": 1440,
        "1080p": 1080,
        "720p": 720,
        "480p": 480,
        "360p": 360,
    }
    max_height = height_map.get(quality)

    if not ffmpeg_available:
        if max_height is None:
            return "best[ext=mp4]/best"
        return f"best[height<={max_height}][ext=mp4]/best[height<={max_height}]/best"

    if edit_compatible:
        if max_height is None:
            return (
                "bestvideo[vcodec^=avc1]+bestaudio[acodec^=mp4a]/"
                "bestvideo[ext=mp4]+bestaudio[ext=m4a]/"
                "bestvideo+bestaudio/best"
            )
        return (
            f"bestvideo[height<={max_height}][vcodec^=avc1]+bestaudio[acodec^=mp4a]/"
            f"bestvideo[height<={max_height}][ext=mp4]+bestaudio[ext=m4a]/"
            f"bestvideo[height<={max_height}]+bestaudio/"
            f"best[height<={max_height}]/best"
        )

    if max_height is None:
        return "bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best"

    return (
        f"bestvideo[height<={max_height}][ext=mp4]+bestaudio[ext=m4a]/"
        f"bestvideo[height<={max_height}]+bestaudio/"
        f"best[height<={max_height}]/best"
    )


class _QuietLogger:
    def __init__(self, on_log: Optional[Callable[[str], None]] = None) -> None:
        self._on_log = on_log

    def debug(self, msg: str) -> None:
        pass

    def info(self, msg: str) -> None:
        if self._on_log and msg:
            self._on_log(_strip_ansi(msg))

    def warning(self, msg: str) -> None:
        if self._on_log and msg:
            self._on_log(f"Uyarı: {_strip_ansi(msg)}")

    def error(self, msg: str) -> None:
        if self._on_log and msg:
            self._on_log(f"Hata: {_strip_ansi(msg)}")


def _apply_network_options(
    ydl_opts: dict,
    referer: str = "",
    user_agent: str = "",
    cookies_from_browser: str = "",
) -> None:
    headers: dict[str, str] = {}
    if referer and is_valid_http_url(referer):
        headers["Referer"] = referer.strip()
    if user_agent:
        clean_ua = user_agent.replace("\r", "").replace("\n", "").strip()
        if clean_ua:
            headers["User-Agent"] = clean_ua[:512]
    if headers:
        ydl_opts["http_headers"] = headers

    browser = (cookies_from_browser or "").strip().lower()
    if browser in ALLOWED_COOKIE_BROWSERS and browser:
        ydl_opts["cookiesfrombrowser"] = (browser,)


def fetch_media_info(
    url: str,
    referer: str = "",
    user_agent: str = "",
    cookies_from_browser: str = "",
) -> MediaInfo:
    """Fetch lightweight metadata for a video or playlist without downloading."""
    clean_url = url.strip()
    if not is_valid_http_url(clean_url):
        raise ValueError("Geçerli bir http/https URL girin.")

    ydl_opts: dict = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": "in_playlist",
        "skip_download": True,
        "nocolor": True,
    }
    _apply_network_options(
        ydl_opts,
        referer=referer,
        user_agent=user_agent,
        cookies_from_browser=cookies_from_browser,
    )

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(clean_url, download=False) or {}

    entries = info.get("entries")
    is_playlist = info.get("_type") == "playlist" or entries is not None
    entry_count = len(list(entries)) if isinstance(entries, (list, tuple)) else int(info.get("playlist_count") or 0)

    max_height = 0
    for fmt in info.get("formats") or []:
        h = fmt.get("height")
        if isinstance(h, int) and h > max_height:
            max_height = h

    raw_thumb = str(info.get("thumbnail") or "").strip()
    thumbnail = raw_thumb if is_valid_http_url(raw_thumb) else ""

    return MediaInfo(
        title=str(info.get("title") or "Başlıksız"),
        uploader=str(info.get("uploader") or info.get("channel") or ""),
        duration_seconds=int(info.get("duration") or 0),
        is_playlist=is_playlist,
        entry_count=entry_count,
        max_height=max_height,
        thumbnail=thumbnail,
    )


def download_media(
    options: DownloadOptions,
    on_progress: Optional[Callable[[ProgressInfo], None]] = None,
    on_log: Optional[Callable[[str], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> str:
    """Download video or audio using yt-dlp and return the output directory or file path."""
    url = options.url.strip()
    if not is_valid_http_url(url):
        raise ValueError("Geçerli bir http/https URL girin.")

    ffmpeg_ok = is_ffmpeg_available()
    if options.media_type in ("mp3", "wav") and not ffmpeg_ok:
        raise RuntimeError(
            f"{options.media_type.upper()} dönüştürme için FFmpeg gerekli. FFmpeg kurup uygulamayı yeniden başlatın."
        )

    start_sec = parse_timestamp_to_seconds(options.clip_start)
    end_sec = parse_timestamp_to_seconds(options.clip_end)
    has_clip = start_sec is not None or end_sec is not None
    if has_clip:
        if not ffmpeg_ok:
            raise RuntimeError(
                "Zaman aralığı kesit indirme için FFmpeg gerekli. FFmpeg kurup uygulamayı yeniden başlatın."
            )
        effective_start = start_sec if start_sec is not None else 0.0
        effective_end = end_sec if end_sec is not None else float("inf")
        if effective_end <= effective_start:
            raise ValueError("Bitiş zamanı başlangıç zamanından büyük olmalı.")

    if options.media_type == "mp4" and not ffmpeg_ok and on_log:
        on_log(
            "Uyarı: FFmpeg bulunamadı; tek akışlı (birleştirmesiz) format kullanılıyor."
        )

    os.makedirs(options.output_dir, exist_ok=True)

    last_filepath = ""

    def progress_hook(data: dict) -> None:
        nonlocal last_filepath
        if cancel_event and cancel_event.is_set():
            raise DownloadCancelled("İndirme kullanıcı tarafından iptal edildi.")

        status = data.get("status", "")
        filename = data.get("filename") or ""
        if filename:
            last_filepath = filename

        if status == "downloading":
            total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
            downloaded = data.get("downloaded_bytes") or 0
            percent = (downloaded / total) if total > 0 else 0.0
            percent = max(0.0, min(1.0, percent))

            speed = _strip_ansi(data.get("_speed_str") or "")
            eta = _strip_ansi(data.get("_eta_str") or "")

            info_dict = data.get("info_dict") or {}
            pl_index = info_dict.get("playlist_index")
            pl_total = info_dict.get("n_entries") or info_dict.get("playlist_count")
            prefix = ""
            if pl_index and pl_total and pl_total > 1:
                prefix = f"[{pl_index}/{pl_total}] "

            if on_progress:
                on_progress(
                    ProgressInfo(
                        status="downloading",
                        percent=percent,
                        speed=speed,
                        eta=eta,
                        filename=os.path.basename(filename),
                        message=f"{prefix}İndiriliyor %{percent * 100:.1f}",
                    )
                )
        elif status == "finished":
            if on_progress:
                on_progress(
                    ProgressInfo(
                        status="processing",
                        percent=1.0,
                        filename=os.path.basename(filename),
                        message="Dosya işleniyor / birleştiriliyor...",
                    )
                )

    def postprocessor_hook(data: dict) -> None:
        nonlocal last_filepath
        if cancel_event and cancel_event.is_set():
            raise DownloadCancelled("İndirme kullanıcı tarafından iptal edildi.")

        status = data.get("status", "")
        info = data.get("info_dict") or {}
        filepath = info.get("filepath") or ""
        if filepath:
            last_filepath = filepath

        if status == "finished" and on_progress:
            on_progress(
                ProgressInfo(
                    status="finished",
                    percent=1.0,
                    filename=os.path.basename(last_filepath),
                    message="Tamamlandı.",
                )
            )

    ydl_opts: dict = {
        "format": _build_format_selector(
            options.media_type,
            options.quality,
            ffmpeg_available=ffmpeg_ok,
            edit_compatible=options.edit_compatible,
        ),
        "outtmpl": os.path.join(options.output_dir, "%(title).120B [%(id)s].%(ext)s"),
        "windowsfilenames": True,
        "noplaylist": not options.allow_playlist,
        "ignoreerrors": options.allow_playlist,
        "progress_hooks": [progress_hook],
        "postprocessor_hooks": [postprocessor_hook],
        "logger": _QuietLogger(on_log),
        "quiet": True,
        "no_warnings": False,
        "nocolor": True,
    }
    _apply_network_options(
        ydl_opts,
        referer=options.referer,
        user_agent=options.user_agent,
        cookies_from_browser=options.cookies_from_browser,
    )

    if has_clip:
        ydl_opts["download_ranges"] = download_range_func(
            None, [(effective_start, effective_end)]
        )
        ydl_opts["force_keyframes_at_cuts"] = True

    if options.subtitles:
        ydl_opts["writesubtitles"] = True
        ydl_opts["writeautomaticsub"] = True
        ydl_opts["subtitleslangs"] = ["tr", "en"]

    postprocessors: list[dict] = []
    if options.media_type == "mp3":
        bitrate = (
            options.audio_bitrate
            if options.audio_bitrate in ALLOWED_AUDIO_BITRATES
            else "192"
        )
        postprocessors.append(
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": bitrate,
            }
        )
        if options.embed_thumbnail and ffmpeg_ok:
            ydl_opts["writethumbnail"] = True
            postprocessors.append({"key": "EmbedThumbnail"})
    elif options.media_type == "wav":
        postprocessors.append(
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "wav",
            }
        )
    elif ffmpeg_ok:
        ydl_opts["merge_output_format"] = "mp4"

    if options.embed_metadata and ffmpeg_ok and options.media_type != "wav":
        postprocessors.append({"key": "FFmpegMetadata"})

    if options.sponsorblock:
        if ffmpeg_ok:
            cats = list(SPONSORBLOCK_CATEGORIES)
            postprocessors.append(
                {
                    "key": "SponsorBlock",
                    "categories": cats,
                    "when": "after_filter",
                }
            )
            postprocessors.append(
                {
                    "key": "ModifyChapters",
                    "remove_sponsor_segments": cats,
                }
            )
        elif on_log:
            on_log("Uyarı: SponsorBlock kesimi için FFmpeg gerekir; atlandı.")

    if postprocessors:
        ydl_opts["postprocessors"] = postprocessors

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([url])

    return last_filepath or options.output_dir
