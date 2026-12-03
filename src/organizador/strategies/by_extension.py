"""Organize files into category folders based on their extension."""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path

from ..core.models import FileInfo
from ..core.planner import Assignment
from ..core.validation import folder_name_problem
from .base import Strategy

OTHERS_FOLDER = "Otros"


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

    def folder_for(self, file: FileInfo) -> str | None:
        folder = self._lookup.get(file.extension)
        if folder:
            return folder
        return OTHERS_FOLDER if self.move_unknown else None

    def assign(self, files: list[FileInfo]) -> list[Assignment]:
        assignments = []
        for file in files:
            folder = self.folder_for(file)
            ext = f".{file.extension}" if file.extension else "sin extensión"
            reason = f"extensión {ext}" if folder != OTHERS_FOLDER else f"{ext} no tiene categoría"
            assignments.append(Assignment(file=file, folder=folder, reason=reason))
        return assignments
