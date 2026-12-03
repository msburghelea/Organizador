"""Turn a strategy's assignments ("this file goes to that folder") into a Plan.

Both the extension rules and the AI produce assignments; this module is the
single place that builds safe destination paths from them.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from .models import FileInfo, Move, Plan
from .validation import is_within, project_in_path, relative_folder_problem


@dataclass(frozen=True)
class Assignment:
    file: FileInfo
    folder: str | None  # folder relative to the root; None = leave the file where it is
    reason: str = ""


def _key(path: Path) -> str:
    """Comparison key for paths (Windows paths are case-insensitive)."""
    return os.path.normcase(str(path))


def unique_destination(destination: Path, taken: set[str], *, is_dir: bool = False) -> Path:
    """Return ``destination`` or ``name (1).ext``, ``name (2).ext``... if it is taken.

    Folders get the number at the end (``v1.2 (1)``), as they have no extension.
    """
    candidate = destination
    counter = 1
    while _key(candidate) in taken or candidate.exists():
        if is_dir:
            candidate = destination.with_name(f"{destination.name} ({counter})")
        else:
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
            plan.unchanged_reasons[source] = assignment.reason
            continue

        folder = assignment.folder.replace("\\", "/").strip("/")
        problem = relative_folder_problem(folder)
        if problem:
            plan.unchanged.append(source)
            plan.unchanged_reasons[source] = f"destino no válido: {problem}"
            continue

        target_dir = root.joinpath(*folder.split("/"))
        if _key(target_dir) == _key(source.parent):
            plan.unchanged.append(source)  # already in the right place
            continue
        if assignment.file.is_dir and is_within(target_dir, source):
            plan.unchanged.append(source)
            plan.unchanged_reasons[source] = "una carpeta no puede ir dentro de sí misma"
            continue
        project = project_in_path(root, target_dir)
        if project:
            plan.unchanged.append(source)
            plan.unchanged_reasons[source] = f"no se mete nada dentro del proyecto «{project}»"
            continue

        destination = unique_destination(target_dir / source.name, taken, is_dir=assignment.file.is_dir)
        taken.add(_key(destination))
        plan.moves.append(
            Move(source=source, destination=destination, reason=assignment.reason, is_dir=assignment.file.is_dir)
        )

    return plan


# ------------------------------------------------- edits from the review UI
def _target_dir(root: Path, folder: str) -> Path:
    return root.joinpath(*folder.replace("\\", "/").strip("/").split("/"))


def change_folder(plan: Plan, move: Move, folder: str) -> str | None:
    """Send ``move`` to another folder (relative to the root).

    Returns a problem description, or None if the change was made.
    """
    folder = folder.strip().replace("\\", "/").strip("/")
    problem = relative_folder_problem(folder)
    if problem:
        return problem
    target_dir = _target_dir(plan.root, folder)
    if move.is_dir and is_within(target_dir, move.source):
        return "no se puede meter una carpeta dentro de sí misma"
    if _key(target_dir) == _key(move.source.parent):
        return "el elemento ya está en esa carpeta"
    project = project_in_path(plan.root, target_dir)
    if project:
        return f"no se mete nada dentro del proyecto «{project}»"

    taken = {_key(m.destination) for m in plan.moves if m is not move}
    move.destination = unique_destination(target_dir / move.source.name, taken, is_dir=move.is_dir)
    move.selected = True
    return None


def add_move(plan: Plan, source: Path, folder: str, reason: str = "elegido por ti") -> str | None:
    """Move an item the plan had left alone (the user chose a folder for it)."""
    move = Move(source=source, destination=source, reason=reason, is_dir=source.is_dir())
    plan.moves.append(move)
    problem = change_folder(plan, move, folder)
    if problem:
        plan.moves.remove(move)
        return problem
    plan.unchanged.remove(source)
    plan.unchanged_reasons.pop(source, None)
    return None


def rename_folder(plan: Plan, old: Path, new: str) -> str | None:
    """Rename a destination folder (``old`` is relative to the root): all its moves follow."""
    problem = relative_folder_problem(new.strip().replace("\\", "/").strip("/"))
    if problem:
        return problem
    moves = [m for m in plan.moves if m.folder.relative_to(plan.root) == old]
    for move in moves:
        problem = change_folder(plan, move, new)
        if problem:
            return problem
    return None
