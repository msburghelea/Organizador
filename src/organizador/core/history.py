"""Journal of applied plans, so every operation can be undone.

Each applied plan is saved as a JSON file. It is rewritten after every single
move, so even if the app crashes halfway the journal reflects what really
happened on disk.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path


def default_history_dir() -> Path:
    if sys.platform == "win32" and os.environ.get("APPDATA"):
        return Path(os.environ["APPDATA"]) / "Organizador" / "historial"
    return Path.home() / ".local" / "share" / "organizador" / "historial"


@dataclass
class Journal:
    id: str
    root: str
    strategy: str
    created: str
    moves: list[dict[str, str]] = field(default_factory=list)  # {"source", "destination", "reason"}
    created_dirs: list[str] = field(default_factory=list)
    undone: bool = False
    path: Path | None = field(default=None, repr=False, compare=False)

    @classmethod
    def new(cls, root: Path, strategy: str, history_dir: Path) -> "Journal":
        now = datetime.now()
        journal_id = now.strftime("%Y%m%d-%H%M%S-%f")
        return cls(
            id=journal_id,
            root=str(root),
            strategy=strategy,
            created=now.isoformat(timespec="seconds"),
            path=Path(history_dir) / f"{journal_id}.json",
        )

    def save(self) -> None:
        assert self.path is not None
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = asdict(self)
        data.pop("path")
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)  # atomic: the journal is never left half-written

    @classmethod
    def load(cls, path: Path) -> "Journal":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(**data, path=Path(path))


def list_journals(history_dir: Path | None = None) -> list[Journal]:
    """All saved journals, newest first."""
    directory = Path(history_dir or default_history_dir())
    if not directory.is_dir():
        return []
    journals = []
    for file in directory.glob("*.json"):
        try:
            journals.append(Journal.load(file))
        except (ValueError, TypeError, OSError):
            continue  # ignore corrupt or foreign files
    return sorted(journals, key=lambda j: j.id, reverse=True)


def last_undoable(history_dir: Path | None = None) -> Journal | None:
    for journal in list_journals(history_dir):
        if not journal.undone and journal.moves:
            return journal
    return None
