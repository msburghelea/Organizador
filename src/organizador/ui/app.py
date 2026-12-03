"""Entry point of the graphical app."""

from __future__ import annotations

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


def main() -> int:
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
