import pytest

from organizador.core.models import Move
from organizador.core.validation import folder_name_problem, move_problem, relative_folder_problem


@pytest.mark.parametrize("name", ["Fotos", "Clase 2º", "Música y vídeos", "v1.2"])
def test_valid_folder_names(name):
    assert folder_name_problem(name) is None


@pytest.mark.parametrize("name", ["", "  ", "..", "a/b", "que?", "CON", "nul.txt", "COM1", "fin.", "fin "])
def test_invalid_folder_names(name):
    assert folder_name_problem(name) is not None


def test_relative_folder_rules():
    assert relative_folder_problem("Clase/Matemáticas") is None
    assert relative_folder_problem("/absoluta") is not None
    assert relative_folder_problem("a/b/c/d") is not None  # too deep
    assert relative_folder_problem("a/../b") is not None


def test_move_outside_root_is_rejected(make_files, tmp_path):
    root = make_files("a.txt")
    move = Move(source=root / "a.txt", destination=tmp_path / "fuera" / "a.txt")
    assert "fuera" in move_problem(move, root)


def test_missing_source_is_rejected(make_files):
    root = make_files()
    move = Move(source=root / "no-existe.txt", destination=root / "Docs" / "no-existe.txt")
    assert move_problem(move, root) is not None
