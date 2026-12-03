"""Check that a packaged build has everything it needs, without opening a window.

    Organizador.exe --self-test     (exit code 0 = OK)

A windowed .exe has no console, so on failure the details are written to
%TEMP%/organizador-selftest.log.
"""

from __future__ import annotations

import tempfile
import traceback
from importlib import resources
from pathlib import Path

LOG = Path(tempfile.gettempdir()) / "organizador-selftest.log"
REQUIRED_DATA = ["default_rules.json", "icon.png", "check_on.svg", "check_off.svg", "radio_on.svg"]


def main() -> int:
    try:
        import keyring
        from google import genai  # noqa: F401  (the AI mode must be importable)
        from PySide6 import QtWidgets  # noqa: F401

        from .strategies.ai import AIStrategy  # noqa: F401
        from .strategies.by_extension import load_rules
        from .ui.main_window import MainWindow  # noqa: F401

        data = resources.files("organizador.data")
        missing = [name for name in REQUIRED_DATA if not (data / name).is_file()]
        if missing:
            raise FileNotFoundError(f"Faltan archivos de datos: {missing}")
        load_rules()
        keyring.get_keyring()
    except Exception:
        LOG.write_text(traceback.format_exc(), encoding="utf-8")
        return 1
    LOG.write_text("OK\n", encoding="utf-8")
    return 0
