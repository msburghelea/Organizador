"""Command-line interface, for scripts or quick use from the terminal.

    organizador-cli escritorio            # show the plan (changes nothing)
    organizador-cli "D:\\Descargas" --aplicar
    organizador-cli --deshacer
    organizador-cli escritorio --ia "separa lo de clase por asignatura"
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .core.executor import apply_plan, undo
from .core.history import last_undoable
from .core.models import Plan
from .core.paths import special_folder
from .core.scanner import scan
from .ai.base import AIError
from .ai.gemini import GeminiProvider
from .ai.secrets import get_api_key
from .core.settings import load_settings
from .strategies.ai import AIStrategy
from .strategies.by_extension import ExtensionStrategy, load_rules

_SHORTCUTS = {"escritorio": "desktop", "descargas": "downloads", "documentos": "documents"}


class _Color:
    def __init__(self, enabled: bool) -> None:
        self.enabled = enabled

    def _wrap(self, code: str, text: str) -> str:
        return f"\033[{code}m{text}\033[0m" if self.enabled else text

    def green(self, t: str) -> str: return self._wrap("32", t)
    def red(self, t: str) -> str: return self._wrap("31", t)
    def bold(self, t: str) -> str: return self._wrap("1", t)
    def dim(self, t: str) -> str: return self._wrap("2", t)


def _resolve_folder(value: str) -> Path:
    key = value.lower()
    if key in _SHORTCUTS:
        return special_folder(_SHORTCUTS[key])
    return Path(value).expanduser()


def print_plan(plan: Plan, c: _Color) -> None:
    folders = plan.by_folder()
    print(c.bold(f"\n{plan.root}"))
    print(c.dim(f"{len(plan)} cambios en {len(folders)} carpetas · estrategia: {plan.strategy}\n"))
    for folder, moves in folders.items():
        print(c.bold(f"  {folder.as_posix()}/  ") + c.green(f"+{len(moves)}"))
        for move in moves:
            renamed = move.destination.name != move.source.name
            line = f"    + {move.destination.name}{'/' if move.is_dir else ''}"
            if renamed:
                line += c.dim(f"   (renombrado, ya existía {move.source.name})")
            print(c.green(line) if not renamed else line)
    if plan.unchanged:
        print(c.dim(f"\n  Sin cambios: {len(plan.unchanged)} archivos"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="organizador-cli", description="Organiza una carpeta por tipo de archivo.")
    parser.add_argument("carpeta", nargs="?", help="ruta, o: escritorio, descargas, documentos")
    parser.add_argument("--aplicar", action="store_true", help="aplica los cambios (sin esto solo se muestran)")
    parser.add_argument("--si", action="store_true", help="no pedir confirmación")
    parser.add_argument("--deshacer", action="store_true", help="deshace la última organización")
    parser.add_argument("--reglas", type=Path, help="archivo JSON con reglas propias")
    parser.add_argument("--dejar-otros", action="store_true", help="no mover archivos sin categoría")
    parser.add_argument("--accesos", action="store_true", help="ordenar también los accesos directos (juegos y apps)")
    parser.add_argument("--carpetas", action="store_true", help="mover carpetas enteras según su contenido")
    parser.add_argument("--ia", metavar="INSTRUCCIONES", help="organizar con Gemini siguiendo estas instrucciones")
    args = parser.parse_args(argv)

    if os.name == "nt":
        os.system("")  # enables ANSI colors in the classic Windows console
    c = _Color(sys.stdout.isatty())

    if args.deshacer:
        journal = last_undoable()
        if journal is None:
            print("No hay nada que deshacer.")
            return 0
        result = undo(journal)
        print(c.green(f"Restaurados {result.restored} archivos en {journal.root}"))
        for path, reason in result.failed:
            print(c.red(f"  ✗ {path}: {reason}"))
        return 0 if result.ok else 1

    if not args.carpeta:
        parser.error("indica una carpeta (o usa --deshacer)")

    root = _resolve_folder(args.carpeta)
    scanned = scan(root, include_shortcuts=args.accesos)
    settings = load_settings()
    items = scanned.files + (scanned.folders if args.carpetas else [])
    rules = ExtensionStrategy(
        load_rules(args.reglas), move_unknown=not args.dejar_otros, folder_names=settings.folder_names
    )
    if args.ia is not None:
        try:
            provider = GeminiProvider(get_api_key(), settings.ai_model)
            strategy = AIStrategy(
                provider, args.ia, existing_folders=[f.name for f in scanned.folders], hints=rules,
                progress=lambda message: print(c.dim(message)),
            )
            plan = strategy.plan(root, items)
        except AIError as exc:
            print(c.red(str(exc)))
            return 1
    else:
        plan = rules.plan(root, items)

    if not plan.moves:
        print("Todo está en orden, no hay nada que mover.")
        return 0
    print_plan(plan, c)

    if not args.aplicar:
        print(c.dim("\nVista previa. Añade --aplicar para hacer los cambios."))
        return 0
    if not args.si and input("\n¿Aplicar estos cambios? [s/N] ").strip().lower() not in ("s", "si", "sí"):
        print("Cancelado, no se ha movido nada.")
        return 0

    result = apply_plan(plan)
    print(c.green(f"\n✓ {len(result.done)} archivos organizados.") + c.dim(" Deshacer: organizador-cli --deshacer"))
    for move, reason in result.failed:
        print(c.red(f"  ✗ {move.source.name}: {reason}"))
    return 0 if result.ok else 1
