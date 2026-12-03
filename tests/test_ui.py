"""Smoke tests of the review screen, run without opening a window."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from organizador.core.scanner import scan  # noqa: E402
from organizador.strategies.by_extension import ExtensionStrategy  # noqa: E402
from organizador.ui.format import human_size, plural  # noqa: E402
from organizador.ui.review import ReviewPanel  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def find_group(tree, prefix):
    for i in range(tree.topLevelItemCount()):
        if tree.topLevelItem(i).text(0).startswith(prefix):
            return tree.topLevelItem(i)
    raise AssertionError(prefix)


def test_review_checkboxes_update_the_plan(app, make_files):
    root = make_files("a.jpg", "b.png", "c.pdf")
    plan = ExtensionStrategy().plan(root, scan(root).files)
    panel = ReviewPanel()
    panel.set_plan(plan)
    assert panel.accept_button.text() == "Aceptar 3 cambios"

    images = find_group(panel.tree, "Imágenes")
    images.child(0).setCheckState(0, Qt.Unchecked)
    assert len(plan.selected_moves) == 2
    assert images.checkState(0) == Qt.PartiallyChecked

    images.setCheckState(0, Qt.Unchecked)  # the folder checkbox toggles all its files
    assert [m.source.name for m in plan.selected_moves] == ["c.pdf"]
    assert panel.accept_button.text() == "Aceptar 1 cambio"


def test_accept_disabled_when_nothing_selected(app, make_files):
    root = make_files("a.pdf")
    plan = ExtensionStrategy().plan(root, scan(root).files)
    panel = ReviewPanel()
    panel.set_plan(plan)
    find_group(panel.tree, "Documentos").setCheckState(0, Qt.Unchecked)
    assert not panel.accept_button.isEnabled()


def test_format_helpers():
    assert human_size(500) == "500 B"
    assert human_size(2048) == "2,0 KB"
    assert plural(1, "cambio") == "1 cambio"
    assert plural(3, "carpeta") == "3 carpetas"


def test_user_can_change_destinations(app, make_files):
    root = make_files("a.jpg", "b.pdf", "web/index.html", "mezcla/a.mp3", "mezcla/b.zip")
    scanned = scan(root)
    plan = ExtensionStrategy().plan(root, scanned.files + scanned.folders)
    panel = ReviewPanel()
    panel.set_plan(plan)

    pdf = next(m for m in plan.moves if m.source.name == "b.pdf")
    panel._move_to(pdf, "Clase/Redes")  # "Mover a > Nueva carpeta…"
    assert pdf.destination.parent == root / "Clase" / "Redes" and pdf.reason == "elegido por ti"
    find_group(panel.tree, "Clase/Redes")  # the tree was rebuilt with the new group

    panel._add(root / "mezcla", "Varios")  # an item the plan had left alone
    assert root / "mezcla" not in plan.unchanged
    assert find_group(panel.tree, "Varios").child(0).text(0) == "+ mezcla/"


def test_overview_lists_the_folder_and_sends_instructions(app, make_files):
    from organizador.ui.overview import FolderOverview, read_overview

    root = make_files("apuntes.pdf", "foto.jpg", "web/index.html")
    (root / "Juego.url").write_text("[InternetShortcut]\nURL=steam://rungameid/1\n", encoding="utf-8")
    overview = read_overview(root, ExtensionStrategy(), ["aviso de prueba"])
    kinds = {e.path.name: e.category for e in overview.entries}
    assert kinds == {"apuntes.pdf": "Documentos", "foto.jpg": "Imágenes", "Juego.url": "Juegos", "web": "Carpeta"}

    panel = FolderOverview()
    panel.set_overview(overview)
    assert panel.table.topLevelItemCount() == 4
    assert panel.table.topLevelItem(0).text(0) == "web/"  # folders first
    assert "3 archivos" in panel.summary.text() and "aviso de prueba" in panel.notice.text()

    sent = []
    panel.ai_requested.connect(sent.append)
    panel.instructions.setPlainText("  por asignatura  ")
    panel.ai_button.click()
    assert sent == ["por asignatura"]
