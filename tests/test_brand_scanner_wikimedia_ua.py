"""
Tests for the Wikipedia/Wikidata checks in brand_scanner.py.

Wikimedia answers a spoofed browser User-Agent with HTTP 429. The scanner
swallowed that and reported "no Wikipedia page" for every brand.
"""

import sys
import os
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

from brand_scanner import check_wikipedia_presence  # noqa: E402


def test_wikimedia_requests_use_descriptive_user_agent():
    response = MagicMock(status_code=200)
    response.json.return_value = {
        "query": {"search": [{"title": "Acme Corp"}]},
        "search": [{"id": "Q1", "description": "company"}],
    }
    with patch("brand_scanner.requests.get", return_value=response) as get:
        result = check_wikipedia_presence("Acme Corp")

    assert result["has_wikipedia_page"] and result["has_wikidata_entry"]
    assert get.call_count == 2
    for call in get.call_args_list:
        assert not call.kwargs["headers"]["User-Agent"].startswith("Mozilla")
