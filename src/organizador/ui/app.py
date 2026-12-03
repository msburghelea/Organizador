"""Entry point of the graphical app."""

from __future__ import annotations

import logging
import sys
from importlib import resources

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from .. import __version__
from .main_window import MainWindow
from .theme import apply_theme


def _windows_taskbar_identity() -> None:
    """Make Windows show our icon in the taskbar instead of Python's."""
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("msburghelea.Organizador")
        except (AttributeError, OSError):
            pass


def _setup_logging() -> None:
    """Keep a small log file: the windowed .exe has no console to show errors."""
    from logging.handlers import RotatingFileHandler

    from ..core.settings import default_settings_path

    try:
        path = default_settings_path().with_name("organizador.log")
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(path, maxBytes=500_000, backupCount=1, encoding="utf-8")
    except OSError:
        return
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler])
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.info("Organizador %s iniciado", __version__)


def main() -> int:
    _setup_logging()
    _windows_taskbar_identity()
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(str(resources.files("organizador.data") / "icon.png")))
    app.setApplicationName("Organizador")
    app.setApplicationVersion(__version__)
    apply_theme(app)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
