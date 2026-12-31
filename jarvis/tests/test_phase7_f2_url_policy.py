"""F2 regression: one DNS-aware URL policy."""
from __future__ import annotations

import socket
from pathlib import Path

import pytest

from jarvis.adapt.mcp_ssrf import is_blocked_url
from jarvis.resources.downloader import DownloadError, DownloadManager, validate_url
from jarvis.resources.safety import check_url, validate_download_url


def _fake_dns(mapping):
    def gai(host, port, *args, **kwargs):
        if host not in mapping:
            raise socket.gaierror("unresolvable")
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0))
            for ip in mapping[host]
        ]
    return gai


def test_localhost_blocked(monkeypatch):
    assert check_url("http://localhost/x") == "private_host"


def test_literal_private_ip_blocked():
    assert check_url("http://10.0.0.5/x") == "private_host"


def test_internal_hostname_resolving_private_blocked(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns({"internal.example": ["10.1.1.1"]}))
    assert check_url("http://internal.example/x") == "private_host"


def test_public_hostname_allowed(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns({"public.example": ["93.184.216.34"]}))
    assert check_url("https://public.example/x") is None


def test_unresolvable_fails_closed(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns({}))
    assert check_url("http://does-not-exist.invalid/x") == "private_host"


def test_scheme_and_credentials():
    assert check_url("file:///etc/passwd") == "bad_scheme"
    assert check_url("https://user:pass@example.com/x") == "credentials_in_url"


def test_allow_private_still_blocks_scheme(monkeypatch):
    assert check_url("ftp://127.0.0.1/x", allow_private=True) == "bad_scheme"
    assert check_url("http://127.0.0.1/x", allow_private=True) is None


def test_both_validators_agree(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns({"internal.example": ["192.168.1.2"]}))
    with pytest.raises(ValueError):
        validate_download_url("http://internal.example/x")
    with pytest.raises(DownloadError) as exc:
        validate_url("http://internal.example/x")
    assert exc.value.code == "private_host"


def test_mcp_ssrf_delegates(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns({"internal.example": ["10.2.2.2"]}))
    assert is_blocked_url("http://internal.example/x") == "blocked_host"
    assert is_blocked_url("http://169.254.169.254/latest") == "metadata"


class _FakeHistory:
    def __init__(self, url):
        self.url = url


class _FakeResp:
    def __init__(self):
        self.url = "http://127.0.0.1/final"
        self.history = [_FakeHistory("http://93.184.216.34/start")]
        self.status_code = 200
        self.headers = {"Content-Type": "text/plain", "Content-Length": "1"}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def iter_content(self, chunk_size=1024):
        yield b"x"


class _FakeSession:
    def get(self, *args, **kwargs):
        return _FakeResp()


def test_redirect_to_private_rejected(tmp_path: Path):
    mgr = DownloadManager(tmp_path, session=_FakeSession(), max_retries=0)
    result = mgr.download("http://93.184.216.34/start", filename="x.bin")
    assert result.success is False
    assert result.error_code == "bad_redirect"
