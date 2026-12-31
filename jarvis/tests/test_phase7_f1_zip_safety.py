"""F1 regression: archive extraction containment."""
from __future__ import annotations

import stat
import zipfile
from pathlib import Path

import pytest

from jarvis.resources.safety import safe_extract_zip


def _make_zip(path: Path, entries):
    with zipfile.ZipFile(path, "w") as zf:
        for name, data, mode in entries:
            info = zipfile.ZipInfo(name)
            info.external_attr = (mode or 0) << 16
            zf.writestr(info, data)


def test_sibling_prefix_traversal_rejected(tmp_path: Path):
    arc = tmp_path / "evil.zip"
    _make_zip(arc, [("../out_evil/file.txt", b"x", stat.S_IFREG | 0o644)])
    with pytest.raises(ValueError):
        safe_extract_zip(arc, tmp_path / "out")
    assert not (tmp_path / "out_evil").exists()


def test_deep_traversal_rejected(tmp_path: Path):
    arc = tmp_path / "evil2.zip"
    _make_zip(arc, [("a/../../escape.txt", b"x", stat.S_IFREG | 0o644)])
    with pytest.raises(ValueError):
        safe_extract_zip(arc, tmp_path / "out")


def test_absolute_entry_rejected(tmp_path: Path):
    arc = tmp_path / "abs.zip"
    _make_zip(arc, [("/etc/passwd", b"x", stat.S_IFREG | 0o644)])
    with pytest.raises(ValueError):
        safe_extract_zip(arc, tmp_path / "out")


def test_symlink_entry_rejected(tmp_path: Path):
    arc = tmp_path / "link.zip"
    _make_zip(arc, [("link", b"/etc/passwd", stat.S_IFLNK | 0o777)])
    with pytest.raises(ValueError):
        safe_extract_zip(arc, tmp_path / "out")


def test_legitimate_archive_extracts(tmp_path: Path):
    arc = tmp_path / "ok.zip"
    _make_zip(
        arc,
        [
            ("a.txt", b"alpha", stat.S_IFREG | 0o644),
            ("sub/b.txt", b"beta", stat.S_IFREG | 0o644),
        ],
    )
    written = safe_extract_zip(arc, tmp_path / "out")
    assert written == ["a.txt", "sub/b.txt"]
    assert (tmp_path / "out" / "a.txt").read_bytes() == b"alpha"
    assert (tmp_path / "out" / "sub" / "b.txt").read_bytes() == b"beta"


def test_existing_symlink_parent_rejected(tmp_path: Path):
    dest = tmp_path / "out"
    dest.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    try:
        (dest / "linkdir").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks not supported")
    arc = tmp_path / "x.zip"
    _make_zip(arc, [("linkdir/file.txt", b"x", stat.S_IFREG | 0o644)])
    with pytest.raises(ValueError):
        safe_extract_zip(arc, dest)
