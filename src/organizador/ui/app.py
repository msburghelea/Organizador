"""Entry point of the graphical app."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from .. import __version__
from .main_window import MainWindow
from .theme import apply_theme


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Organizador")
    app.setApplicationVersion(__version__)
    apply_theme(app)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
