"""Organize files into category folders based on their extension."""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path

from ..core.folders import PROJECTS_FOLDER, classify_folder
from ..core.models import FileInfo
from ..core.planner import Assignment
from ..core.shortcuts import APPS_FOLDER, GAMES_FOLDER, WEB_FOLDER, classify_shortcut
from ..core.validation import folder_name_problem
from .base import Strategy

OTHERS_FOLDER = "Otros"
SHORTCUT_EXTENSIONS = {"lnk", "url"}


def load_rules(path: Path | None = None) -> dict[str, list[str]]:
    """Load ``{"Imágenes": ["jpg", "png", ...], ...}`` from a JSON file.

    Without a path, the default rules bundled with the app are used.
    """
    if path is None:
        text = resources.files("organizador.data").joinpath("default_rules.json").read_text(encoding="utf-8")
    else:
        text = Path(path).read_text(encoding="utf-8")
    raw = json.loads(text)

    rules: dict[str, list[str]] = {}
    for folder, extensions in raw.items():
        problem = folder_name_problem(folder)
        if problem:
            raise ValueError(f"Regla no válida: {problem}")
        rules[folder] = [ext.lower().lstrip(".") for ext in extensions]
    return rules


class ExtensionStrategy(Strategy):
    """Files go by extension, shortcuts by their target, folders by their content."""

    name = "extension"

    def __init__(
        self,
        rules: dict[str, list[str]] | None = None,
        *,
        move_unknown: bool = True,
        folder_names: dict[str, str] | None = None,
    ) -> None:
        self.rules = rules if rules is not None else load_rules()
        self.move_unknown = move_unknown
        self.folder_names = folder_names or {}  # user's custom names, e.g. {"Imágenes": "Fotos"}
        self._lookup: dict[str, str] = {}
        for folder, extensions in self.rules.items():
            for ext in extensions:
                self._lookup.setdefault(ext, folder)  # first rule wins

    def category_names(self) -> set[str]:
        """Every destination folder this strategy can create (lower-case)."""
        names = {*self.rules, OTHERS_FOLDER, GAMES_FOLDER, APPS_FOLDER, WEB_FOLDER, PROJECTS_FOLDER}
        names |= {self.folder_names.get(n, n) for n in names}
        return {n.lower() for n in names}

    def _file_category(self, path: Path) -> str | None:
        """Category of a file inside a folder (used to judge the whole folder)."""
        ext = path.suffix.lower().lstrip(".")
        if ext in SHORTCUT_EXTENSIONS:
            return classify_shortcut(path)[0]
        return self._lookup.get(ext)

    def classify(self, file: FileInfo) -> tuple[str | None, str]:
        """Return ``(folder, reason)``; folder is None if the item should stay."""
        if file.is_dir:
            if file.name.lower() in self.category_names():
                return None, "carpeta de categoría"
            return classify_folder(file.path, self._file_category)
        if file.extension in SHORTCUT_EXTENSIONS:
            return classify_shortcut(file.path)
        ext = f".{file.extension}" if file.extension else "sin extensión"
        folder = self._lookup.get(file.extension)
        if folder:
            return folder, f"extensión {ext}"
        return (OTHERS_FOLDER if self.move_unknown else None), f"{ext} no tiene categoría"

    def assign(self, files: list[FileInfo]) -> list[Assignment]:
        assignments = []
        for file in files:
            folder, reason = self.classify(file)
            if folder is not None:
                folder = self.folder_names.get(folder, folder)
            assignments.append(Assignment(file=file, folder=folder, reason=reason))
        return assignments
