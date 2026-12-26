from __future__ import annotations

import copy
import html as html_lib
import importlib.util
import os
import re
import shutil
import threading
from dataclasses import dataclass, field
from functools import lru_cache
from html.parser import HTMLParser
from typing import Callable, Optional
from urllib.parse import urljoin, urlparse

import importlib


class _LazyModule:
    """Stand-in that imports the real module on first attribute access.

    Importing yt-dlp (and curl_cffi through it) costs ~0.3 s and ~18 MB, so
    it is deferred until a preview or download actually needs it. That keeps
    startup fast and the idle / tray footprint small.
    """

    def __init__(self, name: str) -> None:
        self._name = name

    def __getattr__(self, attr: str):
        return getattr(importlib.import_module(self._name), attr)


yt_dlp = _LazyModule("yt_dlp")


def __getattr__(name: str):
    # Keeps `downloader.DownloadError` working for callers without forcing
    # the yt-dlp import at module load.
    if name == "DownloadError":
        return _download_error()
    raise AttributeError(name)


def _download_error() -> type:
    from yt_dlp.utils import DownloadError

    return DownloadError


APP_VERSION = "1.5.0"
SPONSORBLOCK_CATEGORIES = ("sponsor", "intro", "outro", "selfpromo")
# HLS/DASH fragments fetched at once. yt-dlp's default of 1 leaves most of the
# bandwidth idle because every small segment waits for its own round trip.
DEFAULT_CONCURRENT_FRAGMENTS = 8
MIN_CONCURRENT_FRAGMENTS = 1
MAX_CONCURRENT_FRAGMENTS = 16


def clamp_concurrent_fragments(value: object) -> int:
    """Coerce a user/settings value into the supported 1-16 range."""
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return DEFAULT_CONCURRENT_FRAGMENTS
    return max(MIN_CONCURRENT_FRAGMENTS, min(MAX_CONCURRENT_FRAGMENTS, number))


# Queue items downloaded at the same time.
DEFAULT_PARALLEL_DOWNLOADS = 2
MIN_PARALLEL_DOWNLOADS = 1
MAX_PARALLEL_DOWNLOADS = 4
# Total bandwidth limit choices in MB/s (MiB/s); 0 means unlimited.
RATE_LIMIT_CHOICES_MBPS = (0, 1, 2, 5, 10, 20, 50)


def clamp_parallel_downloads(value: object) -> int:
    """Coerce a user/settings value into the supported 1-4 range."""
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return DEFAULT_PARALLEL_DOWNLOADS
    return max(MIN_PARALLEL_DOWNLOADS, min(MAX_PARALLEL_DOWNLOADS, number))


def clamp_rate_limit_mbps(value: object) -> int:
    """Return a supported MB/s choice, or 0 (unlimited) for anything else."""
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return 0
    return number if number in RATE_LIMIT_CHOICES_MBPS else 0


def per_download_rate_limit(total_mbps: int, parallel_downloads: int) -> int:
    """Bytes/sec for one download so that all parallel slots together stay
    within the total limit. 0 means unlimited."""
    total = clamp_rate_limit_mbps(total_mbps)
    if total <= 0:
        return 0
    slots = clamp_parallel_downloads(parallel_downloads)
    return (total * 1024 * 1024) // slots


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
    concurrent_fragments: int = DEFAULT_CONCURRENT_FRAGMENTS  # Parallel HLS/DASH parts (1-16)
    origin: str = ""  # Origin header some stream hosts require (scheme://host)
    # (stream_url, referer) pairs captured by the browser extension, tried when
    # the page URL itself cannot be extracted. The referer is the document that
    # loaded the stream, often a player iframe rather than the page itself.
    fallback_streams: list[tuple[str, str]] = field(default_factory=list)
    # Browser tab title, used to name files saved from raw stream URLs when the
    # page itself cannot be read (e.g. behind an anti-bot wall).
    page_title: str = ""
    # Speed limit for this download in bytes/sec; 0 means unlimited.
    rate_limit: int = 0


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
    title: str = ""
    thumbnail: str = ""
    total_bytes: int = 0
    downloaded_bytes: int = 0
    estimated: bool = False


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
    return _extractor_name_for(url.strip()) or "Diğer"


@lru_cache(maxsize=256)
def _extractor_name_for(url: str) -> str:
    """Return the name of the dedicated yt-dlp extractor for ``url``, if any.

    The generic extractor matches every URL, so it is skipped: an empty result
    means the page will go through generic extraction and page scanning.
    """
    try:
        from yt_dlp.extractor import gen_extractor_classes

        for ie in gen_extractor_classes():
            key = ie.ie_key()
            if key == "Generic":
                continue
            if ie.suitable(url):
                name = str(getattr(ie, "IE_NAME", "") or key)
                return name.split(":")[0]
    except Exception:
        return ""
    return ""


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


def _normalize_origin(value: str) -> str:
    """Reduce a URL or origin to ``scheme://host[:port]``; empty if invalid."""
    text = (value or "").strip()
    if not is_valid_http_url(text):
        return ""
    parsed = urlparse(text)
    return f"{parsed.scheme}://{parsed.netloc}"


def _apply_network_options(
    ydl_opts: dict,
    referer: str = "",
    user_agent: str = "",
    cookies_from_browser: str = "",
    origin: str = "",
) -> None:
    headers: dict[str, str] = {}
    if referer and is_valid_http_url(referer):
        headers["Referer"] = referer.strip()
    clean_origin = _normalize_origin(origin)
    if clean_origin:
        headers["Origin"] = clean_origin
    if user_agent:
        clean_ua = user_agent.replace("\r", "").replace("\n", "").strip()
        if clean_ua:
            headers["User-Agent"] = clean_ua[:512]
    if headers:
        ydl_opts["http_headers"] = headers

    browser = (cookies_from_browser or "").strip().lower()
    if browser in ALLOWED_COOKIE_BROWSERS and browser:
        ydl_opts["cookiesfrombrowser"] = (browser,)

STREAM_EXTENSIONS = ("m3u8", "mpd", "f4m", "mp4", "webm", "mkv", "m4v", "mov")
_MANIFEST_EXTENSIONS = ("m3u8", "mpd", "f4m")
_MAX_PAGE_BYTES = 5 * 1024 * 1024
_MAX_CANDIDATES = 10
# Third-party frames that never hold the page's main video.
_IGNORED_FRAME_HOSTS = (
    "doubleclick.net",
    "googlesyndication.com",
    "googletagmanager.com",
    "google.com",
    "facebook.com",
    "twitter.com",
    "x.com",
    "disqus.com",
    "recaptcha.net",
    "hcaptcha.com",
    "challenges.cloudflare.com",
)
_ABSOLUTE_MEDIA_RE = re.compile(
    r"https?://[^\s\"'<>\\]+?\.(?:%s)(?:\?[^\s\"'<>\\]*)?(?=[\s\"'<>\\]|$)"
    % "|".join(STREAM_EXTENSIONS),
    re.IGNORECASE,
)
_RELATIVE_MEDIA_RE = re.compile(
    r"""["']?(?:src|file|source|url|contentUrl|hls|dash|stream)["']?\s*[:=]\s*["']"""
    r"""([^"'\s<>]+?\.(?:%s)(?:\?[^"'\s<>]*)?)["']""" % "|".join(STREAM_EXTENSIONS),
    re.IGNORECASE,
)
_RECOVERABLE_ERROR_HINTS = (
    "unsupported url",
    "no video formats",
    "unable to extract",
    "unable to download webpage",
    "http error 403",
    "cloudflare",
    "generic:impersonate",
)


def is_impersonation_available() -> bool:
    """True when curl_cffi is installed, so yt-dlp can impersonate a browser."""
    return importlib.util.find_spec("curl_cffi") is not None


def _stream_ext(url: str) -> str:
    path = urlparse(url).path.lower()
    if path.endswith("/manifest") and (".ism" in path):
        return "ism"
    return path.rsplit(".", 1)[-1] if "." in path.rsplit("/", 1)[-1] else ""


def _candidate_rank(url: str) -> int:
    """Lower is better: adaptive manifests first, then files, then frames."""
    ext = _stream_ext(url)
    if ext in _MANIFEST_EXTENSIONS or ext == "ism":
        return 0
    if ext in STREAM_EXTENSIONS:
        return 1
    return 2


class _PageMediaParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.og_title = ""
        self.media: list[str] = []
        self.frames: list[str] = []
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "title":
            self._in_title = True
        elif tag == "meta":
            prop = (a.get("property") or a.get("name") or a.get("itemprop") or "").lower()
            content = a.get("content", "")
            if prop in ("og:video", "og:video:url", "og:video:secure_url",
                        "twitter:player:stream", "contenturl"):
                self.media.append(content)
            elif prop == "og:title":
                self.og_title = content
        elif tag in ("video", "source", "audio"):
            for key in ("src", "data-src"):
                if a.get(key):
                    self.media.append(a[key])
        elif tag in ("iframe", "embed"):
            for key in ("src", "data-src", "data-lazy-src"):
                if a.get(key):
                    self.frames.append(a[key])
                    break

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title and len(self.title) < 300:
            self.title += data


@dataclass
class PageScanResult:
    title: str = ""
    candidates: list[str] = field(default_factory=list)


def find_media_candidates(page_html: str, base_url: str) -> PageScanResult:
    """Find video stream URLs and player frames in a page's HTML.

    Looks at <video>/<source> tags, og:video meta tags, iframes, and stream
    URLs written into inline scripts (JSON-escaped or not). Results are ranked
    HLS/DASH manifests first, then direct files, then player iframes.
    """
    text = page_html or ""
    parser = _PageMediaParser()
    try:
        parser.feed(text)
        parser.close()
    except Exception:
        pass

    # Undo the escaping that JSON and JS string literals apply to URLs.
    unescaped = (
        text.replace("\\/", "/")
        .replace("\\u002F", "/")
        .replace("\\u002f", "/")
        .replace("\\u0026", "&")
    )
    unescaped = html_lib.unescape(unescaped)

    raw: list[str] = list(parser.media)
    raw.extend(m.group(0) for m in _ABSOLUTE_MEDIA_RE.finditer(unescaped))
    raw.extend(m.group(1) for m in _RELATIVE_MEDIA_RE.finditer(unescaped))

    seen: set[str] = set()
    media: list[str] = []
    for item in raw:
        absolute = urljoin(base_url, html_lib.unescape(item.strip()))
        if is_valid_http_url(absolute) and absolute not in seen:
            seen.add(absolute)
            media.append(absolute)

    frames: list[str] = []
    for item in parser.frames:
        absolute = urljoin(base_url, item.strip())
        host = (urlparse(absolute).hostname or "").lower()
        if not is_valid_http_url(absolute) or absolute in seen:
            continue
        if any(_host_matches(host, d) for d in _IGNORED_FRAME_HOSTS):
            continue
        seen.add(absolute)
        frames.append(absolute)

    ranked = sorted(media, key=_candidate_rank) + frames
    title = (parser.og_title or parser.title or "").strip()
    return PageScanResult(title=html_lib.unescape(title), candidates=ranked[:_MAX_CANDIDATES])


def _fetch_page_html(url: str, ydl_opts: dict) -> str:
    """Download a page through yt-dlp so cookies, headers and impersonation apply."""
    opts = {
        k: v
        for k, v in ydl_opts.items()
        if k in ("http_headers", "cookiesfrombrowser", "impersonate", "quiet", "logger")
    }
    opts["quiet"] = True
    from yt_dlp.networking import Request
    from yt_dlp.networking.exceptions import HTTPError

    with yt_dlp.YoutubeDL(opts) as ydl:
        try:
            with ydl.urlopen(Request(url)) as resp:
                raw = resp.read(_MAX_PAGE_BYTES)
        except HTTPError as exc:
            # Anti-bot walls answer 403/503 to non-browser TLS fingerprints.
            if exc.status not in (403, 503) or not is_impersonation_available():
                raise
            from yt_dlp.networking.impersonate import ImpersonateTarget

            request = Request(url, extensions={"impersonate": ImpersonateTarget()})
            with ydl.urlopen(request) as resp:
                raw = resp.read(_MAX_PAGE_BYTES)
    for encoding in ("utf-8", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return ""


def _is_recoverable_error(message: str) -> bool:
    lower = (message or "").lower()
    return any(hint in lower for hint in _RECOVERABLE_ERROR_HINTS)


def _needs_impersonation(message: str) -> bool:
    lower = (message or "").lower()
    return "cloudflare" in lower or "generic:impersonate" in lower


def _with_impersonation(ydl_opts: dict) -> dict:
    opts = dict(ydl_opts)
    extractor_args = copy.deepcopy(opts.get("extractor_args") or {})
    extractor_args.setdefault("generic", {})["impersonate"] = [""]
    opts["extractor_args"] = extractor_args
    return opts


def _order_fallbacks(
    captured: list[tuple[str, str]], scanned: list[str], page_url: str
) -> list[tuple[str, str]]:
    """Merge extension-captured and page-scanned URLs into one ranked list.

    Returns (url, referer) pairs. Captured streams are what the player really
    loaded, so they win ties; scanned URLs use the page itself as referer.
    """
    merged: list[tuple[int, int, str, str]] = []
    seen = {page_url}
    sources = (
        (0, [(u, r if is_valid_http_url(r) else page_url) for u, r in captured]),
        (1, [(u, page_url) for u in scanned]),
    )
    for source_rank, pairs in sources:
        for url, referer in pairs:
            if url in seen or not is_valid_http_url(url):
                continue
            seen.add(url)
            rank = _candidate_rank(url)
            if source_rank == 0:
                # The extension only captures media responses, so an
                # extension-less captured URL is a stream, not a player page.
                rank = min(rank, 1)
            merged.append((rank, source_rank, url, referer))
    merged.sort(key=lambda item: (item[0], item[1]))
    return [(url, referer) for _, _, url, referer in merged][:_MAX_CANDIDATES]


def _title_outtmpl(output_dir: str, title: str) -> str:
    from yt_dlp.utils import sanitize_filename

    safe = sanitize_filename(title, restricted=False).strip()[:120] or "video"
    safe = safe.replace("%", "%%")
    # Stream ids are often long tokens; a short prefix still avoids collisions.
    return os.path.join(output_dir, f"{safe} [%(id).8s].%(ext)s")


def title_from_url(url: str) -> str:
    """Readable title from a page URL's last path segment, e.g.
    ``/film/the-big-movie/`` -> ``the big movie``. Empty when the segment is
    only an id or number."""
    try:
        segments = [s for s in urlparse(url).path.split("/") if s]
    except Exception:
        return ""
    for segment in reversed(segments):
        stem = re.sub(r"\.(html?|php|aspx?)$", "", segment, flags=re.IGNORECASE)
        words = [w for w in re.split(r"[-_+.]+", stem) if w]
        if len(stem) <= 150 and any(_is_real_word(w) for w in words):
            return " ".join(words)
    return ""


def _is_real_word(word: str) -> bool:
    """A word of mostly letters, not an id like ``8f3a9c2b`` or ``x7Kq2``."""
    letters = sum(ch.isalpha() for ch in word)
    if letters < 3 or letters / len(word) < 0.8:
        return False
    return not re.fullmatch(r"[0-9a-fA-F]{8,}", word)


def _clean_page_title(value: str) -> str:
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", value or "")
    return re.sub(r"\s+", " ", text).strip()[:200]


def _extract_info(url: str, ydl_opts: dict) -> dict:
    """extract_info that retries with browser impersonation on Cloudflare blocks."""
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            return ydl.extract_info(url, download=False) or {}
    except _download_error() as exc:
        if not (_needs_impersonation(str(exc)) and is_impersonation_available()):
            raise
    with yt_dlp.YoutubeDL(_with_impersonation(ydl_opts)) as ydl:
        return ydl.extract_info(url, download=False) or {}


def fetch_media_info(
    url: str,
    referer: str = "",
    user_agent: str = "",
    cookies_from_browser: str = "",
    origin: str = "",
) -> MediaInfo:
    """Fetch lightweight metadata for a video or playlist without downloading.

    Falls back to browser impersonation for Cloudflare-protected pages and to
    scanning the page HTML when no extractor supports the URL.
    """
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
        origin=origin,
    )

    try:
        info = _extract_info(clean_url, ydl_opts)
    except _download_error() as exc:
        if not _is_recoverable_error(str(exc)):
            raise
        try:
            scan = find_media_candidates(_fetch_page_html(clean_url, ydl_opts), clean_url)
        except Exception:
            raise exc from None
        if not scan.candidates:
            raise
        return MediaInfo(
            title=scan.title or "Başlıksız",
            uploader=urlparse(clean_url).hostname or "",
            is_playlist=False,
            entry_count=len(scan.candidates),
        )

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
    download_started = False

    def progress_hook(data: dict) -> None:
        nonlocal last_filepath, download_started
        if cancel_event and cancel_event.is_set():
            raise DownloadCancelled("İndirme kullanıcı tarafından iptal edildi.")

        status = data.get("status", "")
        if status in ("downloading", "finished"):
            download_started = True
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
                        title=str(info_dict.get("title") or ""),
                        thumbnail=str(info_dict.get("thumbnail") or ""),
                        total_bytes=int(total),
                        downloaded_bytes=int(downloaded),
                        estimated=not bool(data.get("total_bytes")),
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
        "concurrent_fragment_downloads": clamp_concurrent_fragments(
            options.concurrent_fragments
        ),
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
        origin=options.origin,
    )

    if options.rate_limit > 0:
        ydl_opts["ratelimit"] = options.rate_limit
        # yt-dlp applies the limit to each fragment thread on its own, so N
        # parallel fragments would reach N times the limit. Fetch them one at
        # a time to keep the total within what the user asked for.
        ydl_opts["concurrent_fragment_downloads"] = 1

    if has_clip:
        from yt_dlp.utils import download_range_func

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

    def run(opts: dict, target: str) -> None:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([target])

    def log(msg: str) -> None:
        if on_log:
            on_log(msg)

    try:
        run(ydl_opts, url)
        return last_filepath or options.output_dir
    except _download_error() as exc:
        first_error = exc
    if download_started or (cancel_event and cancel_event.is_set()):
        raise first_error

    # 1) Cloudflare / anti-bot wall: retry the page as a real browser.
    if _needs_impersonation(str(first_error)):
        if is_impersonation_available():
            log("Bot koruması algılandı; tarayıcı taklidiyle yeniden deneniyor...")
            try:
                run(_with_impersonation(ydl_opts), url)
                return last_filepath or options.output_dir
            except _download_error() as exc:
                first_error = exc
            if download_started:
                raise first_error
        else:
            log("İpucu: bot korumalı siteler için 'pip install curl_cffi' kurun.")

    if not _is_recoverable_error(str(first_error)) and not options.fallback_streams:
        raise first_error

    # 2) No extractor for this page: look for streams in the page and in what
    #    the browser extension captured while the player was running.
    log("Sayfa desteklenmiyor; sayfada video akışı aranıyor...")
    scan = PageScanResult()
    try:
        scan = find_media_candidates(_fetch_page_html(url, ydl_opts), url)
    except Exception as exc:
        log(f"Uyarı: sayfa taranamadı: {_strip_ansi(str(exc))}")

    candidates = _order_fallbacks(list(options.fallback_streams), scan.candidates, url)
    if not candidates:
        raise first_error
    log(f"{len(candidates)} aday akış bulundu.")
    frame_urls = {u for u in scan.candidates if _candidate_rank(u) == 2}
    frame_urls -= {u for u, _ in options.fallback_streams}
    file_title = (
        _clean_page_title(scan.title)
        or _clean_page_title(options.page_title)
        or title_from_url(url)
    )

    for index, (candidate, cand_referer) in enumerate(candidates, start=1):
        if cancel_event and cancel_event.is_set():
            raise DownloadCancelled("İndirme kullanıcı tarafından iptal edildi.")
        log(f"Aday {index}/{len(candidates)} deneniyor: {candidate}")
        cand_opts = dict(ydl_opts)
        cand_opts["noplaylist"] = True
        cand_opts["ignoreerrors"] = False
        _apply_network_options(
            cand_opts,
            referer=cand_referer,
            user_agent=options.user_agent,
            cookies_from_browser=options.cookies_from_browser,
            # Players fetch streams with XHR, which sends the frame's origin.
            origin=cand_referer,
        )
        if file_title and candidate not in frame_urls:
            # Raw stream files are named "master", "index" or a random token.
            cand_opts["outtmpl"] = _title_outtmpl(options.output_dir, file_title)
        try:
            run(cand_opts, candidate)
            return last_filepath or options.output_dir
        except _download_error() as exc:
            if download_started:
                raise
            log(f"Aday başarısız: {_strip_ansi(str(exc))[:200]}")

    raise first_error
