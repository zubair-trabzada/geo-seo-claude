"""
Tests for which homepage links generate_llmstxt treats as pages.

Network access is mocked so the tests are deterministic and offline.
"""

import os
import sys
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

from llmstxt_generator import generate_llmstxt  # noqa: E402


def _pages(base: str, *hrefs: str) -> int:
    html = "".join(f'<a href="{href}">Link text</a>' for href in hrefs)
    with patch("llmstxt_generator.requests.get", return_value=MagicMock(text=html)):
        return generate_llmstxt(base)["pages_analyzed"]


class TestAssetLinks:
    def test_extension_in_host_or_middle_of_path_is_a_page(self):
        assert _pages("https://www.jsonlint.com", "/about", "/pricing") == 2
        assert _pages("https://example.com", "/docs/next.js-guide", "/a.css-tricks") == 2

    def test_extension_in_query_or_before_trailing_slash_is_a_page(self):
        assert _pages("https://example.com", "/view?file=a.pdf", "/tags/node.js/") == 2

    def test_asset_paths_are_skipped(self):
        assert _pages(
            "https://example.com",
            "/a.pdf", "/a.jpg", "/a.png", "/a.gif", "/a.css?v=3", "/a.js", "/a.json",
        ) == 0

    def test_upper_case_asset_extensions_are_skipped(self):
        assert _pages("https://example.com", "/Logo.PNG", "/Report.PDF") == 0
