"""Decide where a whole folder should go by looking at what is inside.

The folder is only *read*. Whatever is decided, it is moved as one unit, so a
website keeps its images and a project keeps its code.
"""

from __future__ import annotations

import os
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

PROJECTS_FOLDER = "Proyectos"

# Any of these at the top of a folder means "this is a project".
_PROJECT_MARKERS = {
    ".git": "repositorio git",
    "package.json": "Node.js",
    "pyproject.toml": "Python",
    "requirements.txt": "Python",
    "setup.py": "Python",
    "pom.xml": "Java (Maven)",
    "build.gradle": "Java (Gradle)",
    "build.gradle.kts": "Kotlin (Gradle)",
    "cargo.toml": "Rust",
    "go.mod": "Go",
    "composer.json": "PHP",
    "cmakelists.txt": "C/C++",
    "project.godot": "Godot",
    "index.html": "web",
}
_PROJECT_EXTENSIONS = {".sln": "Visual Studio", ".csproj": "C#", ".uproject": "Unreal"}
# Never worth reading: they say nothing about the folder and can be huge.
_SKIP_DIRS = {"node_modules", "__pycache__", "venv", ".venv", ".git", "dist", "build", "target", ".gradle"}

MAJORITY = 0.6  # share of files needed to call a folder "of" a category


@dataclass
class FolderSummary:
    marker: str | None = None  # project type, if the folder itself is a project
    categories: Counter = field(default_factory=Counter)
    total: int = 0
    projects: int = 0  # projects found inside (each counted once, never opened)


# Files that also appear loose on desktops: they only count for subfolders.
_WEAK_MARKERS = {"index.html", "requirements.txt"}


def project_marker(path: Path, *, strong_only: bool = False) -> str | None:
    """Project type of ``path`` ("Node.js", "web"...), or None if it is not a project.

    ``strong_only`` ignores files like ``index.html`` that a messy desktop may
    also have lying around: used to decide whether the open folder is a project.
    """
    try:
        with os.scandir(path) as entries:
            for entry in entries:
                name = entry.name.lower()
                if name in _PROJECT_MARKERS and not (strong_only and name in _WEAK_MARKERS):
                    return _PROJECT_MARKERS[name]
                ext = os.path.splitext(name)[1]
                if ext in _PROJECT_EXTENSIONS:
                    return _PROJECT_EXTENSIONS[ext]
                if name == "projectsettings" and (path / "Assets").is_dir():
                    return "Unity"
    except OSError:
        return None
    return None


def summarize(
    path: Path,
    classify_file: Callable[[Path], str | None],
    *,
    max_files: int = 300,
    max_depth: int = 3,
) -> FolderSummary:
    """Count which category the files inside ``path`` belong to (bounded read)."""
    summary = FolderSummary(marker=project_marker(path))
    if summary.marker:
        return summary

    pending = [(path, 0)]
    while pending and summary.total < max_files:
        current, depth = pending.pop()
        try:
            entries = list(os.scandir(current))
        except OSError:
            continue
        for entry in entries:
            if summary.total >= max_files:
                break
            if entry.name.startswith(".") or entry.is_symlink():
                continue
            if entry.is_dir(follow_symlinks=False):
                sub = Path(entry.path)
                if entry.name.lower() in _SKIP_DIRS:
                    continue
                if project_marker(sub):
                    summary.projects += 1
                elif depth + 1 < max_depth:
                    pending.append((sub, depth + 1))
            elif entry.is_file(follow_symlinks=False) and entry.name.lower() != "desktop.ini":
                summary.total += 1
                summary.categories[classify_file(Path(entry.path))] += 1
    return summary


def classify_folder(path: Path, classify_file: Callable[[Path], str | None]) -> tuple[str | None, str]:
    """Return ``(destination folder, reason)``; None means "leave it where it is"."""
    summary = summarize(path, classify_file)
    if summary.marker:
        return PROJECTS_FOLDER, f"proyecto ({summary.marker})"
    if summary.projects >= 2:
        return None, f"ya agrupa {summary.projects} proyectos"
    if summary.projects == 1 and summary.total <= 3:
        return PROJECTS_FOLDER, "contiene un proyecto"
    if summary.total == 0:
        return None, "carpeta vacía"

    category, count = summary.categories.most_common(1)[0]
    if category is None or count / summary.total < MAJORITY:
        return None, "contenido variado"
    if category == "Código":
        return PROJECTS_FOLDER, f"{count} de {summary.total} archivos son código"
    return category, f"{count} de {summary.total} archivos: {category.lower()}"
