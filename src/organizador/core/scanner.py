"""Find the files that are candidates to be organized.

Only the loose files of the chosen folder are considered. Subfolders are
treated as units and never opened: their content belongs together (a website
with its images, a project with its code), so mixing it with other files
would break it.
"""

from __future__ import annotations

import os
import stat
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .models import FileInfo

# Files that must never be moved.
_SYSTEM_FILES = {"desktop.ini", "thumbs.db", ".ds_store"}
# Shortcuts usually belong on the desktop, so they are skipped unless asked for.
_SHORTCUT_EXTENSIONS = {".lnk", ".url"}
# Downloads in progress or temporary files.
_TEMP_EXTENSIONS = {".tmp", ".crdownload", ".part", ".partial", ".download"}

DEFAULT_MAX_FILES = 5000


@dataclass
class ScanResult:
    root: Path
    files: list[FileInfo] = field(default_factory=list)
    folders: list[FileInfo] = field(default_factory=list)  # subfolders (only ever moved whole)
    skipped: list[tuple[Path, str]] = field(default_factory=list)
    truncated: bool = False  # stopped early because the safety limit was reached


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


def scan(root: Path, *, include_shortcuts: bool = False, max_files: int = DEFAULT_MAX_FILES) -> ScanResult:
    """List the loose files in ``root`` that can be organized."""
    root = Path(root)
    if not root.is_dir():
        raise NotADirectoryError(f"No es una carpeta: {root}")

    result = ScanResult(root=root)
    with os.scandir(root) as entries:
        for entry in sorted(entries, key=lambda e: e.name.lower()):
            path = Path(entry.path)
            try:
                if entry.is_symlink():
                    result.skipped.append((path, "enlace simbólico"))
                    continue
                st = entry.stat(follow_symlinks=False)
                if entry.is_dir(follow_symlinks=False):
                    if not _is_hidden(path, st):
                        result.folders.append(
                            FileInfo(path=path, size=0, modified=datetime.fromtimestamp(st.st_mtime), is_dir=True)
                        )
                    continue
                if not entry.is_file(follow_symlinks=False):
                    continue
            except OSError as exc:
                result.skipped.append((path, exc.strerror or str(exc)))
                continue

            reason = _skip_reason(path, st, include_shortcuts)
            if reason:
                result.skipped.append((path, reason))
                continue
            if len(result.files) >= max_files:
                result.truncated = True
                break
            result.files.append(FileInfo(path=path, size=st.st_size, modified=datetime.fromtimestamp(st.st_mtime)))

    return result
