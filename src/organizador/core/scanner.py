"""Find the files that are candidates to be organized."""

from __future__ import annotations

import os
import stat
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .models import FileInfo

# Files that must never be moved.
_SYSTEM_FILES = {"desktop.ini", "thumbs.db", ".ds_store"}
# Shortcuts usually belong on the desktop, so they are skipped by default.
_SHORTCUT_EXTENSIONS = {".lnk", ".url"}
# Downloads in progress or temporary files.
_TEMP_EXTENSIONS = {".tmp", ".crdownload", ".part", ".partial", ".download"}


@dataclass
class ScanResult:
    root: Path
    files: list[FileInfo] = field(default_factory=list)
    skipped: list[tuple[Path, str]] = field(default_factory=list)


def _is_hidden(path: Path, st: os.stat_result) -> bool:
    if path.name.startswith("."):
        return True
    attrs = getattr(st, "st_file_attributes", 0)  # only present on Windows
    return bool(attrs & (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM))


def _skip_reason(path: Path, st: os.stat_result, include_shortcuts: bool) -> str | None:
    name = path.name.lower()
    suffix = path.suffix.lower()
    if name in _SYSTEM_FILES:
        return "archivo de sistema"
    if _is_hidden(path, st):
        return "archivo oculto"
    if name.startswith("~$"):
        return "archivo temporal de Office"
    if suffix in _TEMP_EXTENSIONS:
        return "archivo temporal o descarga en curso"
    if suffix in _SHORTCUT_EXTENSIONS and not include_shortcuts:
        return "acceso directo"
    return None


def scan(root: Path, *, recursive: bool = False, include_shortcuts: bool = False) -> ScanResult:
    """List the files in ``root`` that can be organized.

    By default only the top level is scanned, which is what you want for the
    desktop or the downloads folder. Symlinks are never followed.
    """
    root = Path(root)
    if not root.is_dir():
        raise NotADirectoryError(f"No es una carpeta: {root}")

    result = ScanResult(root=root)
    pending = [root]
    while pending:
        current = pending.pop()
        with os.scandir(current) as entries:
            for entry in entries:
                path = Path(entry.path)
                if entry.is_symlink():
                    result.skipped.append((path, "enlace simbólico"))
                    continue
                if entry.is_dir(follow_symlinks=False):
                    if recursive and not _is_hidden(path, entry.stat(follow_symlinks=False)):
                        pending.append(path)
                    continue
                if not entry.is_file(follow_symlinks=False):
                    continue
                st = entry.stat(follow_symlinks=False)
                reason = _skip_reason(path, st, include_shortcuts)
                if reason:
                    result.skipped.append((path, reason))
                    continue
                result.files.append(
                    FileInfo(
                        path=path,
                        size=st.st_size,
                        modified=datetime.fromtimestamp(st.st_mtime),
                    )
                )

    result.files.sort(key=lambda f: f.name.lower())
    return result
