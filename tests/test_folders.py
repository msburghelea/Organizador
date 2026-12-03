from pathlib import Path

from organizador.core.executor import apply_plan, undo
from organizador.core.history import last_undoable
from organizador.core.planner import change_folder, rename_folder
from organizador.core.scanner import scan
from organizador.core.settings import Settings, load_settings, save_settings
from organizador.strategies.by_extension import ExtensionStrategy


def plan_with_folders(root, **kwargs):
    scanned = scan(root)
    return ExtensionStrategy(**kwargs).plan(root, scanned.files + scanned.folders)


def destinations(plan, root):
    return {m.source.name: m.destination.relative_to(root).as_posix() for m in plan.moves}


def tree(root):
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())


# ------------------------------------------------------------ classification
def test_folders_are_classified_by_their_content(make_files):
    root = make_files(
        "aplicacion1/index.html", "aplicacion1/logo.png",
        "api/package.json", "api/src/server.js",
        "Vacaciones/1.jpg", "Vacaciones/2.jpg", "Vacaciones/3.png", "Vacaciones/notas.txt",
        "Mezcla/a.pdf", "Mezcla/b.mp3", "Mezcla/c.zip",
        "scripts/a.py", "scripts/b.py",
        "projects/AreaRpg/package.json", "projects/webs/index.html", "projects/LEEME.txt",
    )
    (root / "vacia").mkdir()
    plan = plan_with_folders(root)

    assert destinations(plan, root) == {
        "aplicacion1": "Proyectos/aplicacion1",
        "api": "Proyectos/api",
        "Vacaciones": "Imágenes/Vacaciones",
        "scripts": "Proyectos/scripts",
    }
    assert {p.name for p in plan.unchanged} == {"Mezcla", "vacia", "projects"}
    assert plan.unchanged_reasons[root / "projects"] == "ya agrupa 2 proyectos"
    reasons = {m.source.name: m.reason for m in plan.moves}
    assert reasons["api"] == "proyecto (Node.js)"
    assert reasons["Vacaciones"] == "3 de 4 archivos: imágenes"


def test_category_folders_are_never_moved(make_files):
    root = make_files("Imágenes/a.jpg", "Juegos/x.url", "Fotos/b.jpg")
    plan = plan_with_folders(root, folder_names={"Imágenes": "Fotos"})
    assert plan.moves == []


def test_custom_folder_names_are_used(make_files):
    root = make_files("a.jpg", "b.pdf")
    plan = plan_with_folders(root, folder_names={"Imágenes": "Fotos"})
    assert destinations(plan, root) == {"a.jpg": "Fotos/a.jpg", "b.pdf": "Documentos/b.pdf"}


# ------------------------------------------------------- moving whole folders
def test_folder_is_moved_whole_and_undo_restores_it(make_files, history_dir):
    root = make_files("aplicacion1/index.html", "aplicacion1/img/logo.png", "suelto.jpg")
    before = tree(root)
    apply_plan(plan_with_folders(root), history_dir)
    assert tree(root) == [
        "Imágenes/suelto.jpg",
        "Proyectos/aplicacion1/img/logo.png",
        "Proyectos/aplicacion1/index.html",
    ]
    undo(last_undoable(history_dir))
    assert tree(root) == before
    assert not (root / "Proyectos").exists()


def test_folder_name_conflict_gets_a_number_at_the_end(make_files):
    root = make_files("v1.2/index.html", "Proyectos/v1.2/viejo.txt")
    plan = plan_with_folders(root)
    assert destinations(plan, root) == {"v1.2": "Proyectos/v1.2 (1)"}


# ------------------------------------------------------- edits in the review
def test_change_folder_and_rename(make_files):
    root = make_files("a.jpg", "b.jpg", "c.pdf", "web/index.html")
    plan = plan_with_folders(root)
    by_name = {m.source.name: m for m in plan.moves}

    assert change_folder(plan, by_name["c.pdf"], "Clase/Redes") is None
    assert by_name["c.pdf"].destination == root / "Clase" / "Redes" / "c.pdf"

    assert rename_folder(plan, Path("Imágenes"), "Fotos") is None
    assert {m.destination.parent.name for m in plan.moves if m.source.suffix == ".jpg"} == {"Fotos"}


def test_change_folder_rejects_bad_destinations(make_files):
    root = make_files("a.jpg", "web/index.html")
    plan = plan_with_folders(root)
    by_name = {m.source.name: m for m in plan.moves}
    assert change_folder(plan, by_name["a.jpg"], "../fuera") is not None
    assert change_folder(plan, by_name["a.jpg"], "CON") is not None
    assert change_folder(plan, by_name["web"], "web/dentro") is not None  # inside itself


def test_moving_into_an_existing_group_avoids_name_clashes(make_files):
    root = make_files("foto.jpg", "foto.png", "otra/foto.jpg")
    plan = plan_with_folders(root)
    jpg = next(m for m in plan.moves if m.source.name == "foto.jpg")
    png = next(m for m in plan.moves if m.source.name == "foto.png")
    change_folder(plan, png, "Fotos")
    change_folder(plan, jpg, "Fotos")
    assert jpg.destination.name == "foto.jpg" and png.destination.name == "foto.png"


# ------------------------------------------------------------------ settings
def test_settings_round_trip_and_renames(tmp_path):
    path = tmp_path / "ajustes.json"
    settings = Settings()
    settings.remember_rename("Imágenes", "Fotos")
    settings.remember_rename("Fotos", "Mis fotos")  # renaming a custom name again
    save_settings(settings, path)
    assert load_settings(path).folder_names == {"Imágenes": "Mis fotos"}

    settings.remember_rename("Mis fotos", "Imágenes")  # back to the default
    assert settings.folder_names == {}


def test_corrupt_settings_fall_back_to_defaults(tmp_path):
    path = tmp_path / "ajustes.json"
    path.write_text("{esto no es json", encoding="utf-8")
    assert load_settings(path) == Settings()


def test_user_cannot_drop_files_into_a_project(make_files):
    root = make_files("a.js", "api/package.json")
    plan = plan_with_folders(root)
    move = next(m for m in plan.moves if m.source.name == "a.js")
    assert "proyecto «api»" in change_folder(plan, move, "api/src")
