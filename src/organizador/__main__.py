"""``python -m organizador`` opens the app; with arguments it runs the CLI."""

import sys


def run() -> int:
    args = sys.argv[1:]
    if args == ["--self-test"]:  # used by the release workflow to check the .exe
        from .selftest import main
    elif args and sys.stdout is not None:  # the windowed .exe has no console for the CLI
        from .cli import main
    else:
        from .ui.app import main
    return main()


if __name__ == "__main__":
    sys.exit(run())
