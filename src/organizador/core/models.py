"""Data models shared by every part of the app.

The central idea: strategies never touch the disk. They produce a ``Plan``
(a list of proposed ``Move`` objects) that the user reviews, like a pull
request, before the executor applies it.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class FileInfo:
    """A file found by the scanner."""

    path: Path
    size: int
    modified: datetime

    @property
    def name(self) -> str:
        return self.path.name

    @property
    def extension(self) -> str:
        """Lower-case extension without the dot ('' if the file has none)."""
        return self.path.suffix.lower().lstrip(".")


@dataclass
class Move:
    """One proposed change: move ``source`` to ``destination``."""

    source: Path
    destination: Path
    reason: str = ""
    selected: bool = True  # the user can untick a change in the review screen

    @property
    def folder(self) -> Path:
        return self.destination.parent


@dataclass
class Plan:
    """The full set of proposed changes for one folder."""

    root: Path
    strategy: str
    moves: list[Move] = field(default_factory=list)
    unchanged: list[Path] = field(default_factory=list)  # files left where they are

    @property
    def selected_moves(self) -> list[Move]:
        return [m for m in self.moves if m.selected]

    def by_folder(self) -> dict[Path, list[Move]]:
        """Group moves by destination folder (relative to the root)."""
        groups: dict[Path, list[Move]] = defaultdict(list)
        for move in self.moves:
            groups[move.folder.relative_to(self.root)].append(move)
        return dict(sorted(groups.items(), key=lambda item: str(item[0]).lower()))

    def __len__(self) -> int:
        return len(self.moves)
