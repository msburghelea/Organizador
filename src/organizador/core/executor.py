"""Apply a reviewed Plan to disk, and undo it later.

Folders are moved whole (a single rename on the same drive). Rules: never
delete, never overwrite, re-check everything right before moving
(the disk may have changed since the plan was made) and keep going if a single
file fails (e.g. it is open in another program).
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path

from .history import Journal, default_history_dir
from .models import Move, Plan
from .planner import unique_destination
from .validation import move_problem


@dataclass
class ExecutionResult:
    done: list[Move] = field(default_factory=list)
    failed: list[tuple[Move, str]] = field(default_factory=list)
    journal: Journal | None = None

    @property
    def ok(self) -> bool:
        return not self.failed


@dataclass
class UndoResult:
    restored: int = 0
    failed: list[tuple[str, str]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.failed


def _make_dirs(directory: Path, created: list[str]) -> None:
    """Like mkdir(parents=True) but remembers which folders it created."""
    missing = []
    current = directory
    while not current.exists():
        missing.append(current)
        current = current.parent
    for folder in reversed(missing):
        folder.mkdir()
        created.append(str(folder))


def apply_plan(plan: Plan, history_dir: Path | None = None) -> ExecutionResult:
    result = ExecutionResult()
    journal = Journal.new(plan.root, plan.strategy, Path(history_dir or default_history_dir()))
    result.journal = journal

    for move in plan.selected_moves:
        problem = move_problem(move, plan.root)
        if problem:
            result.failed.append((move, problem))
            continue
        try:
            _make_dirs(move.destination.parent, journal.created_dirs)
            # A file with the same name may have appeared since the plan was made.
            destination = unique_destination(move.destination, set(), is_dir=move.is_dir)
            shutil.move(str(move.source), str(destination))
        except OSError as exc:
            result.failed.append((move, _describe_error(exc)))
            continue

        move.destination = destination
        result.done.append(move)
        journal.moves.append({"source": str(move.source), "destination": str(destination), "reason": move.reason})
        journal.save()

    if journal.created_dirs and not journal.moves:
        journal.save()  # keep a record so the empty folders can be cleaned up
    return result


def undo(journal: Journal) -> UndoResult:
    """Move every file back to where it was and remove the folders we created."""
    result = UndoResult()
    if journal.undone:
        return result

    for entry in reversed(journal.moves):
        source, destination = Path(entry["source"]), Path(entry["destination"])
        if not destination.exists():
            result.failed.append((entry["destination"], "el archivo ya no está ahí"))
            continue
        if source.exists():
            result.failed.append((entry["source"], "ya existe un archivo en la ubicación original"))
            continue
        try:
            source.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(destination), str(source))
            result.restored += 1
        except OSError as exc:
            result.failed.append((entry["destination"], _describe_error(exc)))

    # Deepest folders first; only remove them if they are empty.
    for folder in sorted(journal.created_dirs, key=lambda p: len(Path(p).parts), reverse=True):
        try:
            Path(folder).rmdir()
        except OSError:
            pass  # not empty (the user put something there) or already gone

    journal.undone = True
    if journal.path is not None:
        journal.save()
    return result


def _describe_error(exc: OSError) -> str:
    if isinstance(exc, PermissionError):
        return "sin permiso o el archivo está abierto en otro programa"
    return exc.strerror or str(exc)
