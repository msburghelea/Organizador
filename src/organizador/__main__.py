"""``python -m organizador`` opens the app; with arguments it runs the CLI."""

import sys


def run() -> int:
    if len(sys.argv) > 1:
        from .cli import main
    else:
        from .ui.app import main
    return main()


sys.exit(run())
