from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable, Optional

from downloader import APP_VERSION, is_valid_http_url

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 47892
ALLOWED_MEDIA_TYPES = {"mp4", "mp3", "wav"}
ALLOWED_QUALITIES = {"En İyi", "2160p", "1440p", "1080p", "720p", "480p", "360p"}
MAX_FALLBACK_STREAMS = 12
MAX_STREAM_URL_LENGTH = 4096
MAX_REQUEST_BYTES = 65536
ALLOWED_ORIGIN_PREFIXES = (
    "chrome-extension://",
    "moz-extension://",
    "safari-web-extension://",
)


def _is_allowed_origin(origin: Optional[str]) -> bool:
    if not origin:
        return True
    lower = origin.strip().lower()
    return any(lower.startswith(prefix) for prefix in ALLOWED_ORIGIN_PREFIXES)


def _is_valid_http_url(url: str) -> bool:
    return is_valid_http_url(url)


def _parse_fallback_streams(raw: object) -> list[tuple[str, str]]:
    """Validate the extension's captured streams: [{"url": ..., "referer": ...}]."""
    if not isinstance(raw, list):
        return []
    streams: list[tuple[str, str]] = []
    for item in raw[:MAX_FALLBACK_STREAMS]:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url", "")).strip()
        if len(url) > MAX_STREAM_URL_LENGTH or not _is_valid_http_url(url):
            continue
        referer = str(item.get("referer", "")).strip()
        if len(referer) > MAX_STREAM_URL_LENGTH or not _is_valid_http_url(referer):
            referer = ""
        streams.append((url, referer))
    return streams


class LocalBridgeServer:
    """Lightweight localhost-only HTTP bridge for the browser extension."""

    def __init__(
        self,
        on_download_request: Callable[
            [str, str, str, bool, str, str, str, list[tuple[str, str]], str], None
        ],
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
    ) -> None:
        self.host = host
        self.port = port
        self._on_download_request = on_download_request
        self._server: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None

    @property
    def is_running(self) -> bool:
        return self._server is not None

    def start(self) -> bool:
        if self._server is not None:
            return True

        callback = self._on_download_request

        class BridgeHandler(BaseHTTPRequestHandler):
            # A client that announces a body and never sends it must not tie
            # up a handler thread for ever.
            timeout = 5
            _body_read = False

            def log_message(self, format: str, *args: object) -> None:
                pass

            def _drain_body(self) -> None:
                """Read and discard an unread request body.

                Closing a socket with unread data makes Windows send RST
                instead of FIN, which can abort the client before it reads our
                error reply (WinError 10053/10054).
                """
                if self._body_read:
                    return
                self._body_read = True
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except (TypeError, ValueError):
                    return
                if 0 < length <= MAX_REQUEST_BYTES:
                    try:
                        self.rfile.read(length)
                    except OSError:
                        pass

            def _send_json(
                self, status_code: int, payload: dict, origin: Optional[str] = None
            ) -> None:
                if status_code >= 400:
                    self._drain_body()
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(status_code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                if origin and _is_allowed_origin(origin):
                    self.send_header("Access-Control-Allow-Origin", origin)
                    self.send_header("Vary", "Origin")
                    self.send_header(
                        "Access-Control-Allow-Methods", "GET, POST, OPTIONS"
                    )
                    self.send_header("Access-Control-Allow-Headers", "Content-Type")
                self.end_headers()
                self.wfile.write(body)

            def _reject_disallowed_origin(self) -> Optional[str]:
                origin = self.headers.get("Origin")
                if not _is_allowed_origin(origin):
                    self._send_json(403, {"error": "Yetkisiz kaynak (Origin)."})
                    return None
                return origin or ""

            def do_OPTIONS(self) -> None:
                origin = self._reject_disallowed_origin()
                if origin is None:
                    return
                self._send_json(200, {"ok": True}, origin=origin or None)

            def do_GET(self) -> None:
                origin = self._reject_disallowed_origin()
                if origin is None:
                    return
                if self.path == "/health":
                    self._send_json(
                        200,
                        {
                            "status": "ok",
                            "app": "video-downloader",
                            "version": APP_VERSION,
                        },
                        origin=origin or None,
                    )
                    return
                self._send_json(404, {"error": "Not found"}, origin=origin or None)

            def do_POST(self) -> None:
                origin = self._reject_disallowed_origin()
                if origin is None:
                    return
                if self.path != "/download":
                    self._send_json(404, {"error": "Not found"}, origin=origin or None)
                    return

                content_type = (self.headers.get("Content-Type") or "").lower()
                if "application/json" not in content_type:
                    self._send_json(
                        415,
                        {"error": "Content-Type application/json olmalı."},
                        origin=origin or None,
                    )
                    return

                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length <= 0 or length > MAX_REQUEST_BYTES:
                        self._send_json(
                            400,
                            {"error": "Geçersiz istek boyutu."},
                            origin=origin or None,
                        )
                        return
                    self._body_read = True
                    raw = self.rfile.read(length)
                    data = json.loads(raw.decode("utf-8"))
                    if not isinstance(data, dict):
                        raise ValueError("JSON object expected")
                except Exception:
                    self._send_json(
                        400, {"error": "Geçersiz JSON verisi."}, origin=origin or None
                    )
                    return

                url = str(data.get("url", "")).strip()
                if not _is_valid_http_url(url):
                    self._send_json(
                        400,
                        {"error": "Geçerli bir http/https URL gerekli."},
                        origin=origin or None,
                    )
                    return

                media_type = str(data.get("media_type", "mp4")).lower().strip()
                if media_type not in ALLOWED_MEDIA_TYPES:
                    media_type = "mp4"

                quality = str(data.get("quality", "En İyi")).strip()
                if quality not in ALLOWED_QUALITIES:
                    quality = "En İyi"

                auto_start = bool(data.get("auto_start", True))

                raw_referer = str(data.get("referer", "")).strip()
                referer = raw_referer if _is_valid_http_url(raw_referer) else ""

                raw_ua = str(data.get("user_agent", ""))
                user_agent = (
                    raw_ua.replace("\r", "").replace("\n", "").strip()[:512]
                )

                raw_stream_origin = str(data.get("origin", "")).strip()
                stream_origin = (
                    raw_stream_origin if _is_valid_http_url(raw_stream_origin) else ""
                )

                fallback_streams = _parse_fallback_streams(data.get("fallback_streams"))

                raw_title = str(data.get("page_title", ""))
                page_title = " ".join(
                    "".join(ch if ch.isprintable() else " " for ch in raw_title).split()
                )[:200]

                try:
                    callback(
                        url,
                        media_type,
                        quality,
                        auto_start,
                        referer,
                        user_agent,
                        stream_origin,
                        fallback_streams,
                        page_title,
                    )
                except Exception as exc:
                    self._send_json(500, {"error": str(exc)}, origin=origin or None)
                    return

                self._send_json(
                    200,
                    {
                        "status": "accepted",
                        "url": url,
                        "media_type": media_type,
                        "quality": quality,
                    },
                    origin=origin or None,
                )

        try:
            self._server = ThreadingHTTPServer((self.host, self.port), BridgeHandler)
        except OSError:
            self._server = None
            return False

        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None
            self._thread = None
