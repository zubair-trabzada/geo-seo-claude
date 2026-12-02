"""
Tests for image format detection in fetch_page.py (issue #100).

Servers that negotiate image formats (e.g. WordPress "Converter for Media")
return AVIF or WebP from the same .png/.jpg URL only when the request's
Accept header lists those formats. Requests without it get the original
PNG/JPEG, so an audit reported "no WebP or AVIF" for sites that serve them.

A local HTTP server on 127.0.0.1 stands in for such a site; no external
network is used.
"""

import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

from fetch_page import (  # noqa: E402
    IMAGE_ACCEPT,
    check_image_format,
    check_page_images,
    detect_image_format,
)


PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 56
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 60
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 48
AVIF = b"\x00\x00\x00\x1cftypavif\x00\x00\x00\x00avifmif1miaf" + b"\x00" * 36

PAGE = b"""<!doctype html><html><body>
<img src="/hero.png" alt="hero">
<img src="/logo.jpg" alt="logo">
<img src="data:image/gif;base64,R0lGODlhAQABAAAAACw=" alt="pixel">
</body></html>"""


class NegotiatingHandler(BaseHTTPRequestHandler):
    """Serves AVIF/WebP from .png/.jpg URLs when the client accepts them."""

    seen_accept = []

    def log_message(self, *args):
        pass

    def do_GET(self):
        accept = self.headers.get("Accept", "")
        if self.path == "/":
            self._send(PAGE, "text/html; charset=utf-8")
            return
        if self.path not in ("/hero.png", "/logo.jpg"):
            self.send_error(404)
            return
        NegotiatingHandler.seen_accept.append(accept)
        if "image/avif" in accept:
            body, ctype = AVIF, "image/avif"
        elif "image/webp" in accept:
            body, ctype = WEBP, "image/webp"
        elif self.path.endswith(".png"):
            body, ctype = PNG, "image/png"
        else:
            body, ctype = JPEG, "image/jpeg"
        self._send(body, ctype, vary="Accept")

    def _send(self, body, ctype, vary=None):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if vary:
            self.send_header("Vary", vary)
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture
def server(monkeypatch):
    # Keep any proxy settings in the environment away from 127.0.0.1.
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    NegotiatingHandler.seen_accept = []
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), NegotiatingHandler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_address[1]}"
    finally:
        httpd.shutdown()
        httpd.server_close()


class TestDetectImageFormat:
    @pytest.mark.parametrize(
        "data,expected",
        [
            (PNG, "png"),
            (JPEG, "jpeg"),
            (WEBP, "webp"),
            (AVIF, "avif"),
            (b"GIF89a" + b"\x00" * 10, "gif"),
            (b'<svg xmlns="http://www.w3.org/2000/svg"></svg>', "svg"),
        ],
    )
    def test_magic_bytes(self, data, expected):
        assert detect_image_format(data) == expected

    def test_bytes_win_over_misleading_content_type(self):
        assert detect_image_format(WEBP, "image/png") == "webp"

    def test_falls_back_to_content_type(self):
        assert detect_image_format(b"", "image/avif; charset=binary") == "avif"
        assert detect_image_format(b"", "application/octet-stream") is None


class TestNegotiatedImageFormats:
    def test_image_request_sends_browser_accept_header(self, server):
        check_image_format(f"{server}/hero.png")
        assert NegotiatingHandler.seen_accept == [IMAGE_ACCEPT]
        assert "image/avif" in IMAGE_ACCEPT and "image/webp" in IMAGE_ACCEPT

    def test_png_url_served_as_avif_is_reported_as_avif(self, server):
        info = check_image_format(f"{server}/hero.png")
        assert info["error"] is None
        assert info["url_extension_format"] == "png"
        assert info["served_format"] == "avif"
        assert info["modern_format"] is True
        assert info["negotiated"] is True
        assert info["vary"] == "Accept"

    def test_page_with_negotiated_images_serves_modern_formats(self, server):
        result = check_page_images(f"{server}/")
        assert result["errors"] == []
        assert result["images_found"] == 2  # data: URI is skipped
        assert result["images_checked"] == 2
        assert result["formats"] == {"avif": 2}
        assert result["serves_modern_formats"] is True
