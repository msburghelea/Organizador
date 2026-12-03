from pathlib import Path

import pytest


@pytest.fixture
def make_files(tmp_path: Path):
    """Create files inside a temporary folder: make_files("a.jpg", "b.pdf")."""

    def _make(*names: str, root: Path | None = None) -> Path:
        base = root or tmp_path / "escritorio"
        base.mkdir(parents=True, exist_ok=True)
        for name in names:
            path = base / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"contenido de {name}", encoding="utf-8")
        return base

    return _make


@pytest.fixture
def history_dir(tmp_path: Path) -> Path:
    return tmp_path / "historial"
