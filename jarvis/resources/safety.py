"""Feature 6 safety helpers. Downloaded content is never executed."""
from __future__ import annotations

import ipaddress
import re
import socket
import stat
import zipfile
from pathlib import Path
from urllib.parse import urlparse

MAX_ARCHIVE_FILES = 100
MAX_ARCHIVE_BYTES = 5 * 1024 * 1024

_BLOCKED_NAMES = {"localhost", "0.0.0.0", "::1", "metadata.google.internal"}


def _literal_ip(host: str):
    try:
        return ipaddress.ip_address((host or "").strip("[]"))
    except ValueError:
        return None


def _is_restricted_ip(ip) -> bool:
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def is_blocked_host(host: str) -> bool:
    """Backward-compatible literal check (no DNS lookup)."""
    low = (host or "").lower().strip(".")
    if low in _BLOCKED_NAMES:
        return True
    ip = _literal_ip(low)
    return bool(ip and _is_restricted_ip(ip))


def resolve_host_ips(host: str) -> list[str]:
    """Resolve all addresses for a host. Raises OSError on failure."""
    infos = socket.getaddrinfo((host or "").strip("[]"), None)
    ips: list[str] = []
    for info in infos:
        addr = info[4][0]
        if addr not in ips:
            ips.append(addr)
    return ips


def is_private_or_local(host: str) -> bool:
    """DNS-aware restricted-address check. Fails closed on resolution errors."""
    if not host:
        return True
    low = host.lower().strip("[]").rstrip(".")
    if low in _BLOCKED_NAMES:
        return True
    ip = _literal_ip(low)
    if ip is not None:
        return _is_restricted_ip(ip)
    try:
        resolved = resolve_host_ips(low)
    except (socket.gaierror, OSError, UnicodeError):
        return True
    if not resolved:
        return True
    for addr in resolved:
        parsed = _literal_ip(addr)
        if parsed is None or _is_restricted_ip(parsed):
            return True
    return False


def check_url(url: str, *, allow_private: bool = False) -> str | None:
    """Canonical URL policy.

    Returns None when acceptable, otherwise a stable reason code:
    invalid_url | bad_scheme | credentials_in_url | private_host
    """
    if not url or not isinstance(url, str):
        return "invalid_url"
    try:
        parsed = urlparse(url.strip())
    except ValueError:
        return "invalid_url"
    if (parsed.scheme or "").lower() not in {"http", "https"}:
        return "bad_scheme"
    if parsed.username or parsed.password:
        return "credentials_in_url"
    host = parsed.hostname or ""
    if not host:
        return "invalid_url"
    if allow_private:
        return None
    if is_private_or_local(host):
        return "private_host"
    return None


def validate_download_url(url: str) -> str:
    """Backward-compatible wrapper around the canonical DNS-aware policy."""
    reason = check_url(url)
    if reason:
        messages = {
            "bad_scheme": "unsupported scheme",
            "credentials_in_url": "URLs with embedded credentials are not allowed",
            "invalid_url": "invalid URL",
            "private_host": "blocked host (private/local/unresolvable)",
        }
        raise ValueError(messages.get(reason, "blocked URL"))
    return url.strip()


def _safe_member_parts(name: str) -> list[str]:
    if not name or "\x00" in name:
        raise ValueError("empty or NUL archive member")
    normalized = name.replace("\\", "/")
    if normalized.startswith("/") or re.match(r"^[A-Za-z]:", normalized):
        raise ValueError(f"absolute archive path: {name}")
    parts = [p for p in normalized.split("/") if p not in ("", ".")]
    if not parts:
        raise ValueError(f"empty archive path: {name}")
    if any(p == ".." for p in parts):
        raise ValueError(f"archive path traversal: {name}")
    return parts


def _reject_existing_symlinks(root: Path, target: Path) -> None:
    rel = target.relative_to(root)
    cur = root
    for part in rel.parts:
        cur = cur / part
        if cur.is_symlink():
            raise ValueError(f"archive path uses symlink: {cur}")
        if not cur.exists():
            break


def safe_extract_zip(archive: Path, dest: Path) -> list[str]:
    """Extract only regular files/directories that stay inside dest.

    Rejects absolute paths, traversal, symlink entries, special files and
    archives exceeding MAX_ARCHIVE_FILES / MAX_ARCHIVE_BYTES. Never executes.
    """
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    root = dest.resolve()
    written: list[str] = []
    total = 0

    with zipfile.ZipFile(archive) as zf:
        infos = zf.infolist()
        if len(infos) > MAX_ARCHIVE_FILES:
            raise ValueError("archive has too many files")

        for info in infos:
            parts = _safe_member_parts(info.filename)
            mode = info.external_attr >> 16
            kind = stat.S_IFMT(mode)
            if stat.S_ISLNK(mode):
                raise ValueError(f"symlink archive entry rejected: {info.filename}")
            # Many archives set only permission bits (no file-type nibble).
            # Treat those as regular files. Reject devices, sockets, and FIFOs.
            if kind and kind not in {stat.S_IFREG, stat.S_IFDIR}:
                raise ValueError(f"special archive entry rejected: {info.filename}")

            target = (root.joinpath(*parts)).resolve()
            try:
                target.relative_to(root)
            except ValueError as exc:
                raise ValueError(f"archive path escapes: {info.filename}") from exc
            if target == root:
                raise ValueError(f"archive entry resolves to root: {info.filename}")
            _reject_existing_symlinks(root, target)

            if info.is_dir() or info.filename.endswith("/"):
                target.mkdir(parents=True, exist_ok=True)
                continue

            if info.file_size > MAX_ARCHIVE_BYTES:
                raise ValueError("archive expands beyond limit")
            total += info.file_size
            if total > MAX_ARCHIVE_BYTES:
                raise ValueError("archive expands beyond limit")

            if target.exists() and target.is_symlink():
                raise ValueError(f"refusing to overwrite symlink: {info.filename}")
            data = zf.read(info.filename)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            written.append(info.filename)

    return written
