"""Turn a strategy's assignments ("this file goes to that folder") into a Plan.

Both the extension rules and the AI produce assignments; this module is the
single place that builds safe destination paths from them.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from .models import FileInfo, Move, Plan
from .validation import relative_folder_problem


@dataclass(frozen=True)
class Assignment:
    file: FileInfo
    folder: str | None  # folder relative to the root; None = leave the file where it is
    reason: str = ""


def _key(path: Path) -> str:
    """Comparison key for paths (Windows paths are case-insensitive)."""
    return os.path.normcase(str(path))


def unique_destination(destination: Path, taken: set[str]) -> Path:
    """Return ``destination`` or ``name (1).ext``, ``name (2).ext``... if it is taken."""
    candidate = destination
    counter = 1
    while _key(candidate) in taken or candidate.exists():
        candidate = destination.with_name(f"{destination.stem} ({counter}){destination.suffix}")
        counter += 1
    return candidate


def build_plan(root: Path, assignments: list[Assignment], strategy: str) -> Plan:
    root = Path(root)
    plan = Plan(root=root, strategy=strategy)
    taken: set[str] = set()

    for assignment in assignments:
        source = assignment.file.path
        if assignment.folder is None:
            plan.unchanged.append(source)
            continue

        folder = assignment.folder.replace("\\", "/").strip("/")
        if relative_folder_problem(folder):
            plan.unchanged.append(source)
            continue

        target_dir = root.joinpath(*folder.split("/"))
        if _key(target_dir) == _key(source.parent):
            plan.unchanged.append(source)  # already in the right place
            continue

        destination = unique_destination(target_dir / source.name, taken)
        taken.add(_key(destination))
        plan.moves.append(Move(source=source, destination=destination, reason=assignment.reason))

    return plan
