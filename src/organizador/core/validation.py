"""Safety checks applied to every move before it touches the disk.

These checks matter most for the AI mode: a language model can return
anything, so its suggestions are treated as untrusted input.
"""

from __future__ import annotations

from pathlib import Path, PurePath

from .models import Move

MAX_FOLDER_DEPTH = 3

_INVALID_CHARS = set('<>:"/\\|?*') | {chr(i) for i in range(32)}
_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def folder_name_problem(name: str) -> str | None:
    """Return why ``name`` is not a valid Windows folder name, or None if it is."""
    if not name or not name.strip():
        return "nombre de carpeta vacío"
    if name in (".", ".."):
        return f"nombre de carpeta no permitido: {name!r}"
    if any(ch in _INVALID_CHARS for ch in name):
        return f"caracteres no válidos en {name!r}"
    if name.endswith((" ", ".")):
        return f"{name!r} no puede terminar en espacio o punto"
    if name.split(".")[0].upper() in _RESERVED_NAMES:
        return f"{name!r} es un nombre reservado de Windows"
    if len(name) > 100:
        return "nombre de carpeta demasiado largo"
    return None


def relative_folder_problem(relative: str) -> str | None:
    """Validate a folder path like ``'Clase/Matemáticas'`` relative to the root."""
    parts = PurePath(relative.replace("\\", "/")).parts
    if not parts:
        return "carpeta de destino vacía"
    if PurePath(relative).is_absolute() or relative.startswith(("/", "\\")):
        return "la carpeta de destino debe ser relativa"
    if len(parts) > MAX_FOLDER_DEPTH:
        return f"demasiados niveles de carpetas (máximo {MAX_FOLDER_DEPTH})"
    for part in parts:
        problem = folder_name_problem(part)
        if problem:
            return problem
    return None


def is_within(path: Path, root: Path) -> bool:
    """True if ``path`` is inside ``root`` once both are fully resolved."""
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def move_problem(move: Move, root: Path) -> str | None:
    """Return why ``move`` must not be executed, or None if it is safe."""
    if not is_within(move.source, root):
        return "el origen está fuera de la carpeta elegida"
    if not is_within(move.destination, root):
        return "el destino está fuera de la carpeta elegida"
    if move.source.is_symlink():
        return "el origen es un enlace simbólico"
    if move.is_dir:
        if not move.source.is_dir():
            return "la carpeta de origen ya no existe"
        if is_within(move.destination, move.source):
            return "no se puede meter una carpeta dentro de sí misma"
    elif not move.source.is_file():
        return "el archivo de origen ya no existe"
    relative = move.destination.parent.resolve().relative_to(root.resolve())
    if str(relative) != ".":
        problem = relative_folder_problem(relative.as_posix())
        if problem:
            return problem
    return None
