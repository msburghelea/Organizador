"""User preferences saved between sessions (never secrets: the API key goes to
the Windows credential store)."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path


def default_settings_path() -> Path:
    if sys.platform == "win32" and os.environ.get("APPDATA"):
        return Path(os.environ["APPDATA"]) / "Organizador" / "ajustes.json"
    return Path.home() / ".config" / "organizador" / "ajustes.json"


@dataclass
class Settings:
    # Custom names for destination folders, e.g. {"Imágenes": "Fotos"}.
    folder_names: dict[str, str] = field(default_factory=dict)
    # AI mode. The API key is NOT here: it lives in the Windows credential store.
    ai_model: str = "gemini-3.5-flash-lite"
    recent_instructions: list[str] = field(default_factory=list)

    def remember_instructions(self, text: str, keep: int = 6) -> None:
        text = text.strip()
        if text:
            self.recent_instructions = [text] + [t for t in self.recent_instructions if t != text][: keep - 1]

    def remember_rename(self, old: str, new: str) -> None:
        """Remember that the folder shown as ``old`` should be called ``new``.

        If ``old`` is itself a custom name, the original name is updated, so
        renaming twice (Imágenes → Fotos → Mis fotos) keeps a single entry.
        """
        original = next((k for k, v in self.folder_names.items() if v == old), old)
        if original == new:
            self.folder_names.pop(original, None)  # back to the default name
        else:
            self.folder_names[original] = new


def load_settings(path: Path | None = None) -> Settings:
    path = Path(path or default_settings_path())
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return Settings()
    known = {f.name for f in fields(Settings)}
    return Settings(**{k: v for k, v in data.items() if k in known})


def save_settings(settings: Settings, path: Path | None = None) -> None:
    path = Path(path or default_settings_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(asdict(settings), ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
