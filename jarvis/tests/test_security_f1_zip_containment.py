"""F1 regression: ZIP extraction must use path-component containment.

The previous implementation used str(target).startswith(str(root)). A sibling
directory such as dest=".../out" and entry="../out_evil/pwn.txt" resolves to
".../out_evil/pwn.txt", which starts with ".../out" as a string but is outside
the extraction root. These tests lock in the Path.relative_to behaviour.
"""
from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from jarvis.resources.safety import safe_extract_zip


def _write_zip(tmp_path: Path, entries: dict[str, str]) -> Path:
    archive = tmp_path / "archive.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return archive


def test_sibling_prefix_escape_is_rejected(tmp_path: Path) -> None:
    """The old string-prefix check allowed this exact payload."""
    dest = tmp_path / "out"
    archive = _write_zip(tmp_path, {"../out_evil/pwn.txt": "owned"})

    with pytest.raises(ValueError, match="escapes|traversal|absolute"):
        safe_extract_zip(archive, dest)

    assert not (tmp_path / "out_evil" / "pwn.txt").exists()


def test_parent_traversal_is_rejected(tmp_path: Path) -> None:
    dest = tmp_path / "out"
    archive = _write_zip(tmp_path, {"../../outside.txt": "owned"})

    with pytest.raises(ValueError, match="escapes|traversal|absolute"):
        safe_extract_zip(archive, dest)

    assert not (tmp_path / "outside.txt").exists()


def test_absolute_entry_is_rejected(tmp_path: Path) -> None:
    dest = tmp_path / "out"
    archive = _write_zip(tmp_path, {"/tmp/absolute_escape.txt": "owned"})

    with pytest.raises(ValueError, match="escapes|traversal|absolute"):
        safe_extract_zip(archive, dest)


def test_normal_entry_still_extracts(tmp_path: Path) -> None:
    """Backward compatibility: legitimate nested paths must work."""
    dest = tmp_path / "out"
    archive = _write_zip(tmp_path, {"sub/dir/ok.txt": "ok"})

    written = safe_extract_zip(archive, dest)

    assert written == ["sub/dir/ok.txt"]
    assert (dest / "sub" / "dir" / "ok.txt").read_text(encoding="utf-8") == "ok"


def test_directory_entry_still_works(tmp_path: Path) -> None:
    dest = tmp_path / "out"
    archive = _write_zip(tmp_path, {"empty/": ""})

    safe_extract_zip(archive, dest)

    assert (dest / "empty").is_dir()
