"""
Tests for how fetch_robots_txt reads robots.txt groups (RFC 9309).

Network access is mocked so the tests are deterministic and offline.
"""

import os
import sys
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

from fetch_page import fetch_robots_txt  # noqa: E402


def _status(text: str) -> dict:
    mock_response = MagicMock(status_code=200, text=text)
    with patch("fetch_page.requests.get", return_value=mock_response):
        return fetch_robots_txt("https://example.com/")["ai_crawler_status"]


class TestGroupedUserAgents:
    def test_stacked_agents_share_rules(self):
        status = _status("User-agent: GPTBot\nUser-agent: ClaudeBot\nDisallow: /\n")
        assert status["GPTBot"] == "BLOCKED"
        assert status["ClaudeBot"] == "BLOCKED"

    def test_blank_and_sitemap_lines_do_not_end_the_agent_list(self):
        status = _status(
            "User-agent: GPTBot\n\nSitemap: https://example.com/s.xml\n"
            "User-agent: ClaudeBot\nDisallow: /\n"
        )
        assert status["GPTBot"] == "BLOCKED"

    def test_rule_line_ends_the_group(self):
        status = _status(
            "User-agent: GPTBot\nDisallow:\nUser-agent: ClaudeBot\nDisallow: /\n"
        )
        assert status["GPTBot"] == "ALLOWED"
        assert status["ClaudeBot"] == "BLOCKED"

    def test_agent_in_several_groups_gets_all_rules(self):
        status = _status(
            "User-agent: GPTBot\nDisallow: /a\n\nUser-agent: GPTBot\nDisallow: /\n"
        )
        assert status["GPTBot"] == "BLOCKED"


class TestMatching:
    def test_comments_are_ignored(self):
        status = _status("User-agent: GPTBot # OpenAI\nDisallow: / # everything\n")
        assert status["GPTBot"] == "BLOCKED"

    def test_agent_names_are_case_insensitive(self):
        status = _status("User-agent: claudebot\nDisallow: /\n")
        assert status["ClaudeBot"] == "BLOCKED"

    def test_allow_root_wins_over_disallow_root(self):
        status = _status(
            "User-agent: GPTBot\nDisallow: /\nAllow: /\n\n"
            "User-agent: *\nAllow: /\nDisallow: /\n"
        )
        assert status["GPTBot"] == "ALLOWED"
        assert status["ClaudeBot"] == "ALLOWED_BY_DEFAULT"
