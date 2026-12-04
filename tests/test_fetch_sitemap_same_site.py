"""
Tests that crawl_sitemap() only fetches sitemaps on the audited site.

Child sitemap locations in a sitemap index, and redirect targets, come from
the audited site. They must not make the crawler request localhost, LAN hosts
or cloud metadata endpoints (issue #97).
"""

import sys
import os
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

from fetch_page import crawl_sitemap  # noqa: E402


def _resp(text="", status_code=200, location=None):
    resp = MagicMock()
    resp.status_code = status_code
    resp.text = text
    resp.headers = {"Location": location} if location else {}
    return resp


def _index(*locs):
    entries = "".join(f"<sitemap><loc>{loc}</loc></sitemap>" for loc in locs)
    return f'<?xml version="1.0"?><sitemapindex>{entries}</sitemapindex>'


def _urlset(*locs):
    entries = "".join(f"<url><loc>{loc}</loc></url>" for loc in locs)
    return f'<?xml version="1.0"?><urlset>{entries}</urlset>'


def _crawl(responses: dict, url="https://www.example.com/"):
    requested = []

    def fake_get(u, *args, **kwargs):
        requested.append(u)
        return responses.get(u, _resp(status_code=404))

    with patch("fetch_page.requests.get", side_effect=fake_get):
        pages = crawl_sitemap(url)
    return pages, requested


def test_child_sitemaps_on_other_hosts_are_not_fetched():
    responses = {
        "https://www.example.com/sitemap.xml": _resp(
            _index(
                "http://169.254.169.254/latest/meta-data/",
                "http://127.0.0.1:8080/admin",
                "https://evil.test/sitemap.xml",
                "https://www.example.com/post-sitemap.xml",
            )
        ),
        "https://www.example.com/post-sitemap.xml": _resp(
            _urlset("https://www.example.com/blog/a")
        ),
    }
    pages, requested = _crawl(responses)

    assert pages == ["https://www.example.com/blog/a"]
    assert all("example.com" in u for u in requested), requested


def test_child_sitemaps_on_apex_and_subdomains_are_fetched():
    responses = {
        "https://www.example.com/sitemap.xml": _resp(
            _index(
                "https://example.com/a.xml",
                "https://cdn.example.com/b.xml",
            )
        ),
        "https://example.com/a.xml": _resp(_urlset("https://example.com/a")),
        "https://cdn.example.com/b.xml": _resp(_urlset("https://example.com/b")),
    }
    pages, _ = _crawl(responses)

    assert sorted(pages) == ["https://example.com/a", "https://example.com/b"]


def test_lookalike_host_is_not_same_site():
    responses = {
        "https://www.example.com/sitemap.xml": _resp(
            _index("https://notexample.com/sitemap.xml")
        ),
    }
    pages, requested = _crawl(responses)

    assert pages == []
    assert "https://notexample.com/sitemap.xml" not in requested


def test_redirect_off_site_is_not_followed():
    responses = {
        "https://www.example.com/sitemap.xml": _resp(
            _index("https://www.example.com/child.xml")
        ),
        "https://www.example.com/child.xml": _resp(
            status_code=302, location="http://169.254.169.254/latest/meta-data/"
        ),
    }
    pages, requested = _crawl(responses)

    assert pages == []
    assert "http://169.254.169.254/latest/meta-data/" not in requested


def test_same_site_redirect_is_followed():
    responses = {
        "https://www.example.com/sitemap.xml": _resp(
            status_code=301, location="/sitemap_index.xml"
        ),
        "https://www.example.com/sitemap_index.xml": _resp(
            _urlset("https://www.example.com/page")
        ),
    }
    pages, _ = _crawl(responses)

    assert pages == ["https://www.example.com/page"]
