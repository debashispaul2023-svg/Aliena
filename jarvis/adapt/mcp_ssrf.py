"""SSRF checks for Fetch MCP. Delegates to the canonical policy."""
from __future__ import annotations

from urllib.parse import urlparse

from jarvis.resources.safety import check_url

BLOCKED_HOSTS = {"localhost", "metadata.google.internal"}


def is_blocked_url(url: str) -> str | None:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host == "169.254.169.254":
        return "metadata"
    if host.endswith(".local"):
        return "blocked_host"
    reason = check_url(url)
    if reason is None:
        return None
    if reason == "bad_scheme":
        return "bad_scheme"
    if reason == "credentials_in_url":
        return "blocked_host"
    return "blocked_host"
