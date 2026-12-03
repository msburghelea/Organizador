"""Organize files into category folders based on their extension."""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path

from ..core.models import FileInfo
from ..core.planner import Assignment
from ..core.shortcuts import classify_shortcut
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
    name = "extension"

    def __init__(self, rules: dict[str, list[str]] | None = None, *, move_unknown: bool = True) -> None:
        self.rules = rules if rules is not None else load_rules()
        self.move_unknown = move_unknown
        self._lookup: dict[str, str] = {}
        for folder, extensions in self.rules.items():
            for ext in extensions:
                self._lookup.setdefault(ext, folder)  # first rule wins

    def classify(self, file: FileInfo) -> tuple[str | None, str]:
        """Return ``(folder, reason)``; folder is None if the file should stay."""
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
            assignments.append(Assignment(file=file, folder=folder, reason=reason))
        return assignments
